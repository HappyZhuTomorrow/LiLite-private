"""Exercise the Swift selector on timed HTTP ranges from three independently encoded H.264 files."""

import argparse
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
from tempfile import TemporaryDirectory
import threading
import time
from urllib.parse import urlsplit


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
TIERS = [(16, 640, 360, 300_000), (32, 854, 480, 600_000),
         (64, 1280, 720, 1_400_000), (80, 1920, 1080, 3_000_000)]


def fixture(folder, ffmpeg):
    folder.mkdir(parents=True, exist_ok=True)
    variants = []
    movflags = "+empty_moov+frag_keyframe+default_base_moof+global_sidx"
    for q, w, h, rate in TIERS:
        name = f"{q}.mp4"
        subprocess.run([ffmpeg, "-y", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                        "testsrc2=size=426x240:rate=24", "-t", "8", "-vf", f"scale={w}:{h}",
                        "-c:v", "libx264", "-threads", "2", "-preset", "ultrafast", "-profile:v", "baseline",
                        "-b:v", str(rate), "-minrate", str(rate), "-maxrate", str(rate), "-bufsize", str(rate),
                        "-x264-params", "nal-hrd=cbr:scenecut=0", "-g", "24", "-keyint_min", "24",
                        "-movflags", movflags, str(folder / name)], check=True)
        raw = (folder / name).read_bytes()
        pos = 0
        while pos < len(raw):
            size, kind = struct.unpack_from(">I4s", raw, pos)
            assert size >= 8 and pos + size <= len(raw)
            if kind == b"sidx":
                break
            pos += size
        else:
            raise AssertionError("Encoder produced no global SIDX")
        # AVCDecoderConfigurationRecord carries the profile/compatibility/level bytes.
        avcc = raw.index(b"avcC", 0, pos) + 4
        codec = "avc1." + raw[avcc + 1:avcc + 4].hex()
        variants.append(dict(file=name, quality=q, width=w, height=h, bandwidth=rate, codec=codec,
                             initialization=f"0-{pos - 1}", indexRange=f"{pos}-{pos + size - 1}"))
    subprocess.run([ffmpeg, "-y", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                    "sine=frequency=997:sample_rate=48000", "-t", "8", "-c:a", "aac", "-b:a", "96k",
                    "-movflags", movflags, str(folder / "audio.m4a")], check=True)
    (folder / "fixture.json").write_text(json.dumps(variants), encoding="utf-8")


@contextmanager
def serve(folder):
    class FixtureServer(SimpleHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_GET(self):
            path = urlsplit(self.path)
            if not path.query:
                return super().do_GET()
            target = folder / path.path.lstrip("/")
            allowed = {f"{q}.mp4" for q, *_ in TIERS}
            request = re.fullmatch(r"bytes=(\d+)-(\d+)", self.headers.get("Range", ""))
            if target.name not in allowed or target.parent != folder or not request:
                self.send_error(404)
                return
            start, end = map(int, request.groups())
            size = target.stat().st_size
            if not 0 <= start <= end < size:
                self.send_error(416)
                return
            # Throttle the actual body transfer, independent of the algorithm under test.
            bytes_per_second = {"guest-slow": 66_000, "slow": 105_000}.get(path.query, 2_000_000)
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.send_header("Content-Length", str(end - start + 1))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            with target.open("rb") as stream:
                stream.seek(start)
                length = end - start + 1
                sent = 0
                origin = time.monotonic()
                while sent < length:
                    data = stream.read(min(16_384, length - sent))
                    sent += len(data)
                    time.sleep(max(0, origin + sent / bytes_per_second - time.monotonic()))
                    self.wfile.write(data)
                    self.wfile.flush()

    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(FixtureServer, directory=str(folder)))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/"
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


def check_mpv(folder, base, mpv):
    results = []
    for change in (False, True):
        name = "changed" if change else "control"
        pcm, report = folder / (name + ".pcm"), folder / (name + ".jsonl")
        # Pace the ffmpeg audio filter in real time while recording exactly what
        # reaches mpv's AO. The two runs differ only in their two vid changes.
        flags = ["--no-config", "--vo=null", "--ao=pcm", "--audio-channels=mono", "--audio-format=s16",
                 "--audio-samplerate=48000", "--ao-pcm-waveheader=no", "--ao-pcm-file=" + str(pcm),
                 "--af=lavfi=[arealtime]", "--audio-file=" + base + "audio.m4a", "--hls-bitrate=max",
                 "--audio-buffer=0.25", "--script=" + str(HERE / "AdaptiveTrackSwitch.lua"),
                 "--script-opts=adaptive-report=" + report.as_posix() + ",adaptive-change=" + ("yes" if change else "no"),
                 "--terminal=no", "--force-window=no", "--log-file=" + str(folder / (name + ".log"))]
        subprocess.run([mpv, *flags, base + "master.m3u8"], check=True, timeout=40,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        records = [json.loads(row) for row in report.read_text(encoding="utf-8").splitlines()]
        loaded = [row["tracks"] for row in records if "tracks" in row]
        assert len(loaded) == 1 and len([t for t in loaded[0] if t["type"] == "audio"]) == 1
        assert {v["demux-w"] for v in loaded[0] if v["type"] == "video"} == {854, 1280, 1920}
        assert [row["event"] for row in records if "event" in row] == ["restart"]
        assert [row["width"] for row in records if "width" in row] == ([1920, 854, 1920] if change else [1920])
        assert [row["ending"] for row in records if "ending" in row] == ["eof"]
        results.append(pcm.read_bytes())
    # Different FFmpeg builds can trim AAC priming differently. The two runs
    # on the same decoder must cover the clip and agree sample for sample.
    assert len(results[0]) >= 7.9 * 48000 * 2 and results[0] == results[1]
    print(f"mpv decoded 1920 -> 854 -> 1920 without a seek; all {len(results[0])} PCM bytes match fixed quality.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare", type=Path, help="Write the actual encoded fixture for a separate player test")
    parser.add_argument("--mpv", help="Additionally exercise actual mpv video-track switching and compare decoded PCM")
    args = parser.parse_args()
    ffmpeg = os.environ.get("FFMPEG_EXECUTABLE") or shutil.which("ffmpeg")
    if not ffmpeg:
        import imageio_ffmpeg
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    if args.prepare:
        fixture(args.prepare.resolve(), ffmpeg)
        return
    with TemporaryDirectory() as temp:
        folder = Path(temp)
        fixture(folder, ffmpeg)
        binary = folder / "check"
        subprocess.run(["swiftc", "-parse-as-library", REPO / "Sources/PiliNative/Playback/SegmentIndex.swift",
                        HERE.parent / "AdaptiveMedia.swift", HERE / "AdaptiveMediaChecks.swift",
                        "-o", binary], check=True)
        with serve(folder) as base:
            subprocess.run([binary, folder, base], check=True, timeout=100)
            if args.mpv:
                check_mpv(folder, base, args.mpv)


if __name__ == "__main__":
    main()
