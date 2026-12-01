"""Exercise the compiled foreground rebind and video-frame scheduling in 1.0.52 (77)."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ViewerCount150"))
from test_foreground_audio import STACK, X, arm, check_foreground, image_bytes
from test_resume_clock import ClockTrace, check_clock


class AudioTrace152(ClockTrace):
    # Same fixture layout, supplied at this release's Swift runtime locations.
    ivars = {
        0x1037480F8: 0x20, 0x103748100: 0x21, 0x103A4FB00: 0x22,  # inactive, kept video, listen-only
        0x1037480E8: 0x28,  # picture
        0x103747EF0: 0x10, 0x103747ED0: 0x11, 0x103747EE8: 0x12,  # PiP
        0x1037473E8: 0x30, 0x1037473E0: 0x50,  # core stopped, snapshot
    }
    guard_pointer = 0x103673680
    noop_services = (0x102AA8528, 0x102AA7B50, 0x102ABBB40, 0x102AA7C40,
                     0x102AA7BBC, 0x102AA8930, 0x102AA88A0)
    release_retry_string = 0x102AA88F4
    load_core = 0x102AA8CE4
    snapshot_metadata = 0x10109B448
    read_uptime = 0x102AC6140
    bridge_string = 0x102AA4838
    get_property = 0x10294B820
    set_property = 0x10294B7F8
    format_timestamp = 0x102AA81E0
    mpv_command = 0x10294B1B0
    playback_rate = (0x1010A555C, 0x1010A55B0)
    restore_flags = (0x1010A5AF8, 0x1010A5B98)
    seek_decision = (0x1010A5CB8, 0x1010A5CC8)
    rebind_worker = 0x101095E8C
    scrub_command = 0x101097E98
    scrub_submit = 0x101096B84
    video_ready = (0x10296C4EC, 0x10296C500)
    schedule_frame = (0x102971658, 0x10297166C)
    reset_timeline = (0x10296AFE0, 0x10296AFF4)


def check_context_allocation(trace, original):
    # Exercise the real MPContext creation up to malloc/calloc. The marker
    # must be inside this player's own allocation and initially zero.
    allocator = 0x1029BFECC if original else 0x1029BFF90
    trace.vm.reg_write(arm.UC_ARM64_REG_SP, STACK)
    trace.run(0x10296758C, allocator)
    assert trace.vm.reg_read(X[0]) == 0
    assert trace.vm.reg_read(X[1]) == (0x500 if original else 0x508)
    trace.run(allocator, 0x102AA7958 if original else 0x102AA70C4)
    if original:
        assert trace.vm.reg_read(X[0]) == 0x550
    else:
        assert (trace.vm.reg_read(X[0]), trace.vm.reg_read(X[1])) == (1, 0x558)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--original", action="store_true")
    args = parser.parse_args()
    trace = AudioTrace152(image_bytes(args.image))
    check_context_allocation(trace, args.original)
    check_foreground(trace, args.original)
    if not args.original:
        check_clock(trace)