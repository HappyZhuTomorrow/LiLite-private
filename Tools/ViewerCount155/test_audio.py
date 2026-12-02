"""Exercise the compiled foreground rebind and video-frame scheduling in 1.0.55 (80)."""

import argparse
from pathlib import Path
import sys
import struct

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ViewerCount150"))
from test_foreground_audio import (
    CORE, HANDLE, HOST_TIME, METADATA, PICTURE, PLAYER, RETURN, SNAPSHOT, STACK, START_PTS, WEAK,
    X, arm, check_foreground, image_bytes,
)
from test_resume_clock import ClockTrace, check_clock


class AudioTrace155(ClockTrace):
    # Same fixture layout, supplied at this release's Swift runtime locations.
    ivars = {
        0x103872AF8: 0x20, 0x103872B00: 0x21, 0x103B824E8: 0x22,  # inactive, kept video, listen-only
        0x103872AE8: 0x28,  # picture
        0x103872850: 0x10, 0x103872830: 0x11, 0x103872848: 0x12,  # PiP
        0x103871C38: 0x30, 0x103871C30: 0x50,  # core stopped, snapshot
    }
    guard_pointer = 0x103797D48
    noop_services = (0x102B8E070, 0x102B8D68C, 0x102BA1AC0, 0x102B8D77C,
                     0x102B8D6F8, 0x102B8E490, 0x102B8E400)
    release_retry_string = 0x102B8E454
    load_core = 0x102B8E850
    snapshot_metadata = 0x101122858
    read_uptime = 0x102BAC540
    bridge_string = 0x102B8A260
    get_property = 0x102A30E5C
    set_property = 0x102A30E34
    format_timestamp = 0x102B8DD28
    mpv_command = 0x102A30790
    playback_rate = (0x10113459C, 0x1011345F0)
    restore_flags = (0x1011348EC, 0x101134C2C)
    seek_decision = (0x101135088, 0x1011350C8)
    rebind_worker = 0x10111C930
    scrub_command = 0x10111F238
    scrub_submit = 0x10111D84C
    video_ready = (0x102A51DA0, 0x102A51DB4)
    schedule_frame = (0x102A56F0C, 0x102A56F20)
    reset_timeline = (0x102A50894, 0x102A508A8)

    def restore(self, case, handle=HANDLE):
        self.events.clear()
        self.retry_releases = 0
        self.queries = []
        self.case = case
        self.handle = handle
        self.write64(CORE + 0x18, handle)
        self.write64(PLAYER + 0x28, PICTURE)
        self.vm.mem_write(PLAYER + 0x20, bytes([1, case.was_kept, case.listen]))
        self.vm.mem_write(PICTURE + 0x10, bytes([case.pip, 0, 0]))
        self.vm.mem_write(SNAPSHOT + 0x10, struct.pack("<d", case.speed))
        self.vm.mem_write(SNAPSHOT + 0x20, bytes([case.paused, case.buffering, case.loaded, case.ended]))

        # Build 80 carries the PiP/kept-video decision in a frame slot between the two
        # foreground blocks. Feed the stock snapshot and player into their live registers.
        self.vm.reg_write(arm.UC_ARM64_REG_SP, STACK - 0x200)
        self.vm.reg_write(X[29], STACK)
        for register, value in [(0, METADATA), (27, METADATA), (24, SNAPSHOT), (28, PLAYER)]:
            self.vm.reg_write(X[register], value)
        self.run(*self.playback_rate)
        self.run(*self.restore_flags)
        # The new seek block reads the optional live-mode flag and snapshot readiness.
        self.vm.reg_write(X[23], PLAYER)
        self.vm.reg_write(X[25], 0x24)
        self.vm.mem_write(PLAYER + 0x24, bytes([0]))
        self.vm.mem_write(METADATA + 0x38, struct.pack("<i", 0x22))
        self.run(*self.seek_decision)
        seek = self.vm.reg_read(X[25]) & 1
        rate = self.get_double(11)

        # The serial closure still receives enabled-video and seek as separate flags.
        for index, value in enumerate([WEAK, seek, 0, 0, self.vm.reg_read(X[26]) & 1]):
            self.vm.reg_write(X[index], value)
        self.set_double(0, START_PTS)
        self.set_double(1, HOST_TIME)
        self.set_double(2, rate)
        self.vm.reg_write(X[30], RETURN)
        self.run(self.rebind_worker, RETURN)
        return self.events.copy(), rate


def check_context_allocation(trace, original):
    # Exercise the real MPContext creation up to malloc/calloc. The marker
    # must be inside this player's own allocation and initially zero.
    allocator = 0x102AA5780 if original else 0x102AA5844
    trace.vm.reg_write(arm.UC_ARM64_REG_SP, STACK)
    trace.run(0x102A4CE40, allocator)
    assert trace.vm.reg_read(X[0]) == 0
    assert trace.vm.reg_read(X[1]) == (0x500 if original else 0x508)
    trace.run(allocator, 0x102B8D494 if original else 0x102B8CBF4)
    if original:
        assert trace.vm.reg_read(X[0]) == 0x550
    else:
        assert (trace.vm.reg_read(X[0]), trace.vm.reg_read(X[1])) == (1, 0x558)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--original", action="store_true")
    args = parser.parse_args()
    trace = AudioTrace155(image_bytes(args.image))
    check_context_allocation(trace, args.original)
    check_foreground(trace, args.original)
    if not args.original:
        check_clock(trace)