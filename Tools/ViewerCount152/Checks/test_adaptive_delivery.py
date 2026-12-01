"""Run the shipping CDN range proxy with three encoded renditions and native AVFoundation."""
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import os
import ssl
import subprocess
import threading
from tempfile import TemporaryDirectory

from test_adaptive_media import fixture, HERE, REPO


@contextmanager
def origin(directory, tls=None):
    class Handler(SimpleHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def send_head(self):
            field = self.headers.get("Range")
            if not field:
                return super().send_head()
            path = Path(self.translate_path(self.path))
            if not path.is_file() or not field.startswith("bytes="):
                self.send_error(404)
                return None
            size = path.stat().st_size
            start, end = field[6:].split("-")
            start, end = int(start), min(size - 1, int(end or size - 1))
            if start > end:
                self.send_error(416)
                return None
            part = path.open("rb")
            part.seek(start)
            self.length = end - start + 1
            self.send_response(206)
            self.send_header("Content-Type", "video/mp4")
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.send_header("Content-Length", str(self.length))
            self.end_headers()
            return part

        def copyfile(self, source, destination):
            if hasattr(self, "length"):
                destination.write(source.read(self.length))
            else:
                super().copyfile(source, destination)

        extensions_map = {**SimpleHTTPRequestHandler.extensions_map,
                          ".m3u8": "application/vnd.apple.mpegurl", ".m4s": "audio/mp4"}

    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, directory=directory))
    if tls:
        server.socket = tls.wrap_socket(server.socket, server_side=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"{'https' if tls else 'http'}://127.0.0.1:{server.server_port}/"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def main():
    import imageio_ffmpeg
    ffmpeg = os.environ.get("FFMPEG_EXECUTABLE") or imageio_ffmpeg.get_ffmpeg_exe()
    with TemporaryDirectory() as temp:
        folder = Path(temp)
        fixture(folder, ffmpeg)
        (folder / "a").mkdir()
        subprocess.run([ffmpeg, "-nostdin", "-v", "error", "-i", str(folder / "audio.m4a"),
                        "-c:a", "copy", "-f", "hls", "-hls_segment_type", "fmp4", "-hls_time", "2",
                        "-hls_list_size", "0", "index.m3u8"], cwd=folder / "a", check=True)
        (folder / "master.m3u8").write_text(
            '#EXTM3U\n#EXT-X-VERSION:7\n#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="audio",NAME="Original",'
            'DEFAULT=YES,AUTOSELECT=YES,URI="a/index.m3u8"\n'
            '#EXT-X-STREAM-INF:BANDWIDTH=2500000,CODECS="avc1.42c028,mp4a.40.2",AUDIO="audio"\nv/index.m3u8\n',
            encoding="utf-8")
        cert, key = folder / "cert.pem", folder / "key.pem"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                        "-subj", "/CN=localhost", "-keyout", key, "-out", cert], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(cert, key)
        binary = folder / "delivery-check"
        playback = REPO / "Sources/PiliNative/Playback"
        modules = [HERE.parent / (name + ".swift") for name in
                   ("AdaptiveMedia", "AdaptiveSession", "AdaptiveCatalog", "AdaptiveLoopback",
                    "AdaptiveDelivery", "AdaptivePreference", "AdaptiveAV")]
        sources = [playback / (name + ".swift") for name in ("SegmentIndex", "RangeTransport", "RelayRange", "MediaRange")]
        sources.append(REPO / "Sources/PiliNative/Network/ServerCertificatePolicy.swift")
        sdk = subprocess.check_output(["xcrun", "--sdk", "macosx", "--show-sdk-path"], text=True).strip()
        arch = os.uname().machine
        subprocess.run(["xcrun", "swiftc", "-parse-as-library", "-sdk", sdk, "-target", f"{arch}-apple-macos15.0",
                        *sources, *modules, HERE / "AdaptiveDeliveryChecks.swift", "-o", binary], check=True)
        with origin(folder, tls) as cdn, origin(folder) as native:
            subprocess.run([binary, folder, cdn, native + "master.m3u8"], timeout=80, check=True)


if __name__ == "__main__":
    main()
