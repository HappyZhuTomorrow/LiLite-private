"""Exercise the compiled foreground rebind and video-frame scheduling in 1.0.53 (78)."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ViewerCount150"))
from test_foreground_audio import STACK, X, arm, check_foreground, image_bytes
from test_resume_clock import ClockTrace, check_clock


class AudioTrace153(ClockTrace):
    # Same fixture layout, supplied at this release's Swift runtime locations.
    ivars = {
        0x103800468: 0x20, 0x103800470: 0x21, 0x103B0D390: 0x22,  # inactive, kept video, listen-only
        0x103800458: 0x28,  # picture
        0x103800260: 0x10, 0x103800240: 0x11, 0x103800258: 0x12,  # PiP
        0x1037FF6F0: 0x30, 0x1037FF6E8: 0x50,  # core stopped, snapshot
    }
    guard_pointer = 0x103728020
    noop_services = (0x102B374A8, 0x102B36AD0, 0x102B4ADA0, 0x102B36BC0,
                     0x102B36B3C, 0x102B378C8, 0x102B37838)
    release_retry_string = 0x102B3788C
    load_core = 0x102B37C7C
    snapshot_metadata = 0x1010F542C
    read_uptime = 0x102B55720
    bridge_string = 0x102B336D4
    get_property = 0x1029DA2DC
    set_property = 0x1029DA2B4
    format_timestamp = 0x102B37160
    mpv_command = 0x1029D9C10
    playback_rate = (0x1010FF634, 0x1010FF688)
    restore_flags = (0x1010FFBD0, 0x1010FFC70)
    seek_decision = (0x1010FFD90, 0x1010FFDA0)
    rebind_worker = 0x1010EFC7C
    scrub_command = 0x1010F1DFC
    scrub_submit = 0x1010F0A98
    video_ready = (0x1029FB220, 0x1029FB234)
    schedule_frame = (0x102A0038C, 0x102A003A0)
    reset_timeline = (0x1029F9D14, 0x1029F9D28)


def check_context_allocation(trace, original):
    # Exercise the real MPContext creation up to malloc/calloc. The marker
    # must be inside this player's own allocation and initially zero.
    allocator = 0x102A4EC00 if original else 0x102A4ECC4
    trace.vm.reg_write(arm.UC_ARM64_REG_SP, STACK)
    trace.run(0x1029F62C0, allocator)
    assert trace.vm.reg_read(X[0]) == 0
    assert trace.vm.reg_read(X[1]) == (0x500 if original else 0x508)
    trace.run(allocator, 0x102B368D8 if original else 0x102B36044)
    if original:
        assert trace.vm.reg_read(X[0]) == 0x550
    else:
        assert (trace.vm.reg_read(X[0]), trace.vm.reg_read(X[1])) == (1, 0x558)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--original", action="store_true")
    args = parser.parse_args()
    trace = AudioTrace153(image_bytes(args.image))
    check_context_allocation(trace, args.original)
    check_foreground(trace, args.original)
    if not args.original:
        check_clock(trace)