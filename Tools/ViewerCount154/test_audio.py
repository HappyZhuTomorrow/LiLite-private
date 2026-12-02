"""Exercise the compiled foreground rebind and video-frame scheduling in 1.0.54 (79)."""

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


class AudioTrace154(ClockTrace):
    # Same fixture layout, supplied at this release's Swift runtime locations.
    ivars = {
        0x103831AB8: 0x20, 0x103831AC0: 0x21, 0x103B40C10: 0x22,  # inactive, kept video, listen-only
        0x103831AA8: 0x28,  # picture
        0x103831850: 0x10, 0x103831830: 0x11, 0x103831848: 0x12,  # PiP
        0x103830CE0: 0x30, 0x103830CD8: 0x50,  # core stopped, snapshot
    }
    guard_pointer = 0x103755CC8
    noop_services = (0x102B5AE30, 0x102B5A458, 0x102B6E7C0, 0x102B5A548,
                     0x102B5A4C4, 0x102B5B250, 0x102B5B1C0)
    release_retry_string = 0x102B5B214
    load_core = 0x102B5B610
    snapshot_metadata = 0x101102D28
    read_uptime = 0x102B791C0
    bridge_string = 0x102B57044
    get_property = 0x1029FDC4C
    set_property = 0x1029FDC24
    format_timestamp = 0x102B5AAE8
    mpv_command = 0x1029FD580
    playback_rate = (0x10110CF70, 0x10110CFC4)
    restore_flags = (0x10110D4FC, 0x10110D594)
    seek_decision = (0x10110D6C8, 0x10110D6D4)
    rebind_worker = 0x1010FD578
    scrub_command = 0x1010FF6F8
    scrub_submit = 0x1010FE394
    video_ready = (0x102A1EB90, 0x102A1EBA4)
    schedule_frame = (0x102A23CFC, 0x102A23D10)
    reset_timeline = (0x102A1D684, 0x102A1D698)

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

        # Build 79 carries the PiP/kept-video decision in w26 between the two
        # foreground blocks. Feed the stock snapshot and player into their live registers.
        self.vm.reg_write(arm.UC_ARM64_REG_SP, STACK - 0x200)
        self.vm.reg_write(X[29], STACK)
        for register, value in [(0, METADATA), (27, METADATA), (19, SNAPSHOT), (28, PLAYER)]:
            self.vm.reg_write(X[register], value)
        self.run(*self.playback_rate)
        self.run(*self.restore_flags)
        self.run(*self.seek_decision)
        seek = self.vm.reg_read(X[26]) & 1
        rate = self.get_double(10)

        # The serial closure still receives enabled-video and seek as separate flags.
        for index, value in enumerate([WEAK, seek, 0, 0, int(not case.listen)]):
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
    allocator = 0x102A72570 if original else 0x102A72634
    trace.vm.reg_write(arm.UC_ARM64_REG_SP, STACK)
    trace.run(0x102A19C30, allocator)
    assert trace.vm.reg_read(X[0]) == 0
    assert trace.vm.reg_read(X[1]) == (0x500 if original else 0x508)
    trace.run(allocator, 0x102B5A260 if original else 0x102B599CC)
    if original:
        assert trace.vm.reg_read(X[0]) == 0x550
    else:
        assert (trace.vm.reg_read(X[0]), trace.vm.reg_read(X[1])) == (1, 0x558)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--original", action="store_true")
    args = parser.parse_args()
    trace = AudioTrace154(image_bytes(args.image))
    check_context_allocation(trace, args.original)
    check_foreground(trace, args.original)
    if not args.original:
        check_clock(trace)