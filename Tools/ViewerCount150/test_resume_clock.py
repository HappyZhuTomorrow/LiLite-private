"""Execute the 1.0.50 mpv READY transition and check its next frame deadline.

Usage: python test_resume_clock.py path/to/main-executable-or-ipa
Requires the same Unicorn installation as test_foreground_audio.py.
"""

import argparse
from dataclasses import dataclass
from itertools import product
from math import isclose
from pathlib import Path
import struct

from test_foreground_audio import CONTEXT, HANDLE, HEAP, Playback, Trace, X, image_bytes


# Compiled struct fields from the official 1.0.50 image (arm64, mpv 0.41).
OTHER_CONTEXT, OTHER_HANDLE = HEAP + 0x11000, HEAP + 0x12000
AUDIO_CHAIN, OPTIONS, NEXT_FRAME = HEAP + 0x13000, HEAP + 0x14000, HEAP + 0x15000
READY, PLAYING = 1, 2
PENDING = 0x500
DELAY = 0x300
ORIGINAL_DELAY = -0.03125
QUEUE_SECONDS = 0.35
PLAYING_PTS = 30.0


@dataclass(frozen=True)
class VideoReady:
    displayed_pts: float = PLAYING_PTS
    next_pts: float | None = None
    speed: float = 1
    user_delay: float = 0
    audio_status: int = PLAYING
    restarted: bool = True
    hrseek: bool = False
    paused: bool = False
    queued_seek: int = 0
    audio_chain: int = AUDIO_CHAIN
    queued_without_frame: bool = False


class ClockTrace(Trace):
    video_ready = (0x102831C2C, 0x102831C40)
    schedule_frame = (0x102836D98, 0x102836DAC)
    reset_timeline = (0x102830720, 0x102830734)

    def flag(self, context):
        return self.vm.mem_read(context + PENDING, 1)[0]

    def setup_ready(self, case, written, context=CONTEXT):
        # Keep the marker set by the real foreground path in restore().
        self.vm.mem_write(context, bytes(PENDING))
        self.write64(context + 0x18, OPTIONS)
        self.write64(context + 0x210, case.audio_chain)
        self.vm.mem_write(context + 0x290, struct.pack("<II?", READY, case.audio_status, case.restarted))
        self.vm.mem_write(context + 0x2D4, bytes([case.hrseek]))
        self.vm.mem_write(context + 0x3B5, bytes([case.paused]))
        self.vm.mem_write(context + 0x398, struct.pack("<I", case.queued_seek))
        self.vm.mem_write(context + 0x2B8, struct.pack("<d", case.speed))
        self.vm.mem_write(context + 0x320, struct.pack("<d", case.displayed_pts))
        self.vm.mem_write(context + DELAY, struct.pack("<d", ORIGINAL_DELAY))
        self.vm.mem_write(OPTIONS + 0x198, struct.pack("<f", case.user_delay))
        self.vm.mem_write(AUDIO_CHAIN + 0x50, struct.pack("<d", written))
        if case.next_pts is not None or case.queued_without_frame:
            self.vm.mem_write(context + 0x280, struct.pack("<I", 1))
        if case.next_pts is not None:
            self.write64(context + 0x228, NEXT_FRAME)
            self.vm.mem_write(NEXT_FRAME + 0x190, struct.pack("<d", case.next_pts))

    def ready(self, context=CONTEXT):
        before = self.vm.mem_read(context, PENDING + 8)
        self.vm.reg_write(X[19], context)
        self.run(*self.video_ready)
        after = self.vm.mem_read(context, len(before))
        assert self.flag(context) == 0, "a consumed resume must not affect a subsequent READY event"
        assert struct.unpack_from("<I", after, 0x290)[0] == PLAYING
        # Only the official status, one-shot marker and timing delta may change.
        for offset, size in [(PENDING, 1), (DELAY, 8), (0x290, 4)]:
            after[offset:offset + size] = before[offset:offset + size]
        assert after == before
        return struct.unpack("<d", self.vm.mem_read(context + DELAY, 8))[0]

    def schedule(self, context=CONTEXT):
        # Run mpv's actual audio-master frame scheduling arithmetic with a
        # known AO queue. It writes time_frame in seconds of wall time.
        self.vm.reg_write(X[20], context)
        self.set_double(8, QUEUE_SECONDS)
        self.run(*self.schedule_frame)
        return struct.unpack("<d", self.vm.mem_read(context + 0x308, 8))[0]


def check_deadlines(trace):
    count = 0
    for rate, queued, offset in product((0.5, 1.0, 2.0), (False, True), (-0.125, 0, 0.125)):
        # One frame of lookahead at 25fps. A displayed-frame-only anchor would
        # miss the deadline by 80/40/20 ms at half/normal/double playback speed.
        next_pts = PLAYING_PTS + 0.04 if queued else None
        case = VideoReady(speed=rate, next_pts=next_pts, user_delay=offset)
        trace.restore(Playback(speed=rate))
        trace.setup_ready(case, written=PLAYING_PTS + QUEUE_SECONDS * rate)
        trace.ready()
        expected = ((next_pts if queued else PLAYING_PTS) - PLAYING_PTS - offset) / rate
        actual = trace.schedule()
        assert isclose(actual, expected, abs_tol=1e-8), (case, actual, expected)
        count += 1
    return count


def check_guards(trace):
    bad = [VideoReady(audio_status=status) for status in (READY, 3, 4)]
    bad += [VideoReady(restarted=False), VideoReady(hrseek=True), VideoReady(paused=True),
            VideoReady(queued_seek=1), VideoReady(audio_chain=0)]
    for invalid in (-1.0, float("inf"), float("nan")):
        bad += [VideoReady(displayed_pts=invalid), VideoReady(next_pts=invalid)]
    bad += [VideoReady(user_delay=float("nan")), VideoReady(user_delay=float("inf"))]
    for case in bad:
        trace.restore(Playback())
        trace.setup_ready(case, written=30.35)
        assert trace.ready() == ORIGINAL_DELAY, case
    for invalid in (-1.0, float("inf"), float("nan")):
        trace.restore(Playback())
        trace.setup_ready(VideoReady(), written=invalid)
        assert trace.ready() == ORIGINAL_DELAY
    # A missing queue entry uses the displayed PTS; test independently of the
    # previous frame pointer value in the fixture.
    trace.restore(Playback())
    trace.setup_ready(VideoReady(queued_without_frame=True), written=30.35)
    assert isclose(trace.ready(), 0.35, abs_tol=1e-8)
    return len(bad) + 4


def check_ownership(trace):
    # Two mpv instances get independent pending state. Cancellation, consuming
    # READY and a second READY on the same instance cannot affect the other one.
    trace.write64(OTHER_HANDLE + 0x48, OTHER_CONTEXT)
    trace.restore(Playback(), HANDLE)
    assert trace.flag(CONTEXT) == 1 and trace.flag(OTHER_CONTEXT) == 0
    for invalid in (Playback(paused=True), Playback(listen=True), Playback(pip=True), Playback(audio_pts=None)):
        trace.restore(Playback(), OTHER_HANDLE)
        assert trace.flag(OTHER_CONTEXT) == 1
        trace.restore(invalid, OTHER_HANDLE)
        assert trace.flag(OTHER_CONTEXT) == 0 and trace.flag(CONTEXT) == 1
    trace.restore(Playback(), OTHER_HANDLE)
    trace.setup_ready(VideoReady(), 30.35, OTHER_CONTEXT)
    assert isclose(trace.ready(OTHER_CONTEXT), 0.35, abs_tol=1e-8)
    assert trace.flag(CONTEXT) == 1
    trace.setup_ready(VideoReady(), 30.35, OTHER_CONTEXT)
    assert trace.ready(OTHER_CONTEXT) == ORIGINAL_DELAY
    trace.setup_ready(VideoReady(), 30.35)
    assert isclose(trace.ready(), 0.35, abs_tol=1e-8)


def check_interrupted_restore(trace):
    trace.restore(Playback(auto_failures=1))
    assert trace.flag(CONTEXT) == 1 and trace.retry_releases == 1
    trace.restore(Playback(auto_failures=2))
    assert trace.flag(CONTEXT) == 0 and trace.retry_releases == 1
    trace.setup_ready(VideoReady(), 30.35)
    assert trace.ready() == ORIGINAL_DELAY

    # The app's seek/new-file reset preserves x8, which the following
    # instructions store in logged_async_diff as the MP_NOPTS_VALUE sentinel.
    trace.restore(Playback())
    trace.setup_ready(VideoReady(), 30.35)
    trace.vm.reg_write(X[19], CONTEXT)
    no_pts = 0xC3E0000000000000
    trace.vm.reg_write(X[8], no_pts)
    trace.run(*trace.reset_timeline)
    assert trace.flag(CONTEXT) == 0 and trace.vm.mem_read(CONTEXT + 0x298, 1) == b"\x00"
    assert trace.read64(CONTEXT + 0x3E0) == no_pts
    trace.setup_ready(VideoReady(), 30.35)
    assert trace.ready() == ORIGINAL_DELAY


def check_clock(fixture):
    deadlines = check_deadlines(fixture)
    guards = check_guards(fixture)
    check_ownership(fixture)
    check_interrupted_restore(fixture)
    print(f"{deadlines} frame deadlines, {guards} guard cases and per-player, reset and retry checks passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    args = parser.parse_args()
    check_clock(ClockTrace(image_bytes(args.image)))
