"""Test the actual mpv core, with silent synthetic media and a private PulseAudio sink."""
import json
import re
import subprocess
import time
import wave
import zlib
from pathlib import Path

import numpy as np


HERE = Path(__file__).resolve().parent
OUT = Path("results")
OUT.mkdir(exist_ok=True)
reference = np.random.default_rng(4653).integers(-17000, 17000, 48000 * 18, dtype=np.int16)
with wave.open("audio.wav", "wb") as audio:
    audio.setparams((1, 2, 48000, 0, "NONE", "none"))
    audio.writeframes(reference.tobytes())
subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                "testsrc2=size=320x180:rate=24", "-t", "18", "-threads", "2",
                "-c:v", "libx264", "-g", "120", "-keyint_min", "120", "-sc_threshold", "0",
                "-an", "video.mp4"], check=True)


def matching_samples(data):
    # The noise is uniquely identifiable even if PCM conversion dithers the LSB.
    # At normal speed, compare +/- signs for 2ms blocks sampled every 10ms.
    source = (reference > 0).astype(np.uint8).tobytes()
    signs = (data > 0).astype(np.uint8).tobytes()
    previous = None
    changes = []
    matches = 0
    for offset in range(0, len(signs) - 96, 480):
        block = signs[offset:offset + 96]
        if block == bytes(96):
            continue
        if previous is not None:
            predicted = offset + previous
            if predicted >= 0 and source[predicted:predicted + 96] == block:
                matches += 1
                continue
        location = source.find(block)
        if location < 0:
            continue
        difference = location - offset
        if previous is not None:
            changes.append([round(location / 48000, 3), difference - previous])
        previous = difference
        matches += 1
    return matches, changes


def measure(binary, mode, speed):
    name = f"{binary}-{mode}-{speed}"
    result = OUT / (name + ".json")
    log = OUT / (name + ".log")
    capture = Path(name + ".s16")
    with capture.open("wb") as raw:
        recorder = subprocess.Popen(["parec", "--device=lilite.monitor", "--raw", "--format=s16le",
                                     "--channels=1", "--rate=48000", "--latency-msec=20"], stdout=raw)
        try:
            time.sleep(.15)
            subprocess.run([f"./{binary}", "--no-config", "--force-window=no", "--vo=null",
                            "--ao=pulse", "--audio-device=pulse/lilite", "--audio-buffer=0.15",
                            "--audio-format=s16", "--audio-channels=mono", "--audio-file=audio.wav",
                            f"--speed={speed}", f"--script={HERE / 'sample_resume.lua'}",
                            f"--script-opts=bench-mode={mode},bench-output={result}",
                            f"--log-file={log}", "--msg-level=all=debug", "--terminal=no", "video.mp4"],
                           check=True, timeout=18)
        finally:
            recorder.terminate()
            recorder.wait(timeout=5)
    decoded = json.loads(result.read_text())
    t0 = decoded["restore"]
    samples = np.array([r for r in decoded["samples"] if t0 + .01 <= r[0] < t0 + 3.65 and r[3] > -998])
    offsets = samples[:, 3]
    late = samples[np.abs(offsets) > .080]
    lines = log.read_text().splitlines()
    marker = next(i for i, s in enumerate(lines) if "DETAIL-RESTORE" in s)
    clock = lambda s: float(re.match(r"\[\s*([\d.]+)", s).group(1))
    first = next((s for s in lines[marker + 1:] if "first video frame after restart shown" in s), None)
    entry = {
        "case": name,
        "first_video_ms": round(1000 * (clock(first) - clock(lines[marker]))) if first else None,
        "A_minus_V_p95_ms": round(float(np.percentile(np.abs(offsets), 95)) * 1000),
        "last_over_80ms_at_s": round(late[-1, 0] - t0, 2) if len(late) else 0,
        "restarts": sum(1 for t, e in decoded["events"] if t >= t0 and e == "playback-restart"),
    }
    if speed == 1:
        entry["matched_blocks"], entry["PCM_position_changes"] = matching_samples(np.fromfile(capture, dtype="<i2"))
        (OUT / (name + ".s16.z")).write_bytes(zlib.compress(capture.read_bytes()))
    capture.unlink()
    print(json.dumps(entry), flush=True)
    return entry


reports = []
for speed in (1, .5, 2):
    for core, mode in (("stock", "seek"), ("stock", "reselect"), ("aligned", "reselect"), ("stock", "continuous")):
        reports.append(measure(core, mode, speed))
        (OUT / "measurements.json").write_text(json.dumps(reports, indent=2))
