"""Replay build 80's video page transitions and brightness gestures against one display."""

import argparse
import struct
from pathlib import Path
from zipfile import ZipFile

from unicorn import Uc, UC_ARCH_ARM64, UC_HOOK_CODE, UC_MODE_ARM
from unicorn import arm64_const as arm


BASE = 0x100000000
STACK = 0x200000000
WINDOW, SCREEN = STACK + 0x2000, STACK + 0x3000


def verify(host, original):
    cpu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    cpu.mem_map(BASE, (len(host) + 4095) & ~4095)
    cpu.mem_write(BASE, host)
    cpu.mem_map(STACK, 0x4000)
    cpu.reg_write(arm.UC_ARM64_REG_SP, STACK)
    cpu.reg_write(arm.UC_ARM64_REG_X19, STACK + 0x1000)
    writes = []
    level = 0.25

    def service(vm, address, _size, _context):
        nonlocal level
        offset = address - BASE
        if offset == 0x11AA930:  # WindowMetrics.window
            vm.reg_write(arm.UC_ARM64_REG_X0, WINDOW)
        elif offset == 0x2BA48A0:  # UIWindow.screen
            assert vm.reg_read(arm.UC_ARM64_REG_X0) == WINDOW
            vm.reg_write(arm.UC_ARM64_REG_X0, SCREEN)
        elif offset in (0x2B92060, 0x2BA5E20):  # UIScreen getter and setter
            assert vm.reg_read(arm.UC_ARM64_REG_X0) == SCREEN
            if offset == 0x2B92060:
                vm.reg_write(arm.UC_ARM64_REG_D0, int.from_bytes(struct.pack("<d", level), "little"))
            else:
                bits = vm.reg_read(arm.UC_ARM64_REG_D0)
                level, = struct.unpack("<d", bits.to_bytes(8, "little"))
                writes.append(level)
        elif offset not in (0x2B8D77C, 0x2B8D6D4, 0x2B8D6EC, 0x2B8D704, 0x2B8D734,
                            0x2B89A74):
            return  # Only stub ARC and the SwiftUI state setter beyond these display calls.
        vm.reg_write(arm.UC_ARM64_REG_PC, vm.reg_read(arm.UC_ARM64_REG_LR))

    cpu.hook_add(UC_HOOK_CODE, service)

    def run(start, end):
        cpu.emu_start(BASE + start, BASE + end, count=100)
        assert cpu.reg_read(arm.UC_ARM64_REG_PC) == BASE + end

    # SwiftUI materializes Optional<CGFloat> as eight bytes plus a nil flag.
    def enter():
        cpu.mem_write(STACK + 0x520, struct.pack("<dB", 0, 1))
        run(0x1033700, 0x103375C)
        return bytes(cpu.mem_read(STACK + 0x520, 9))

    def leave(saved, exit_path):
        start, end, slot = exit_path
        cpu.mem_write(slot, saved)
        run(start, end)

    exits = ((0x1017B64, 0x1017BA4, STACK + 0x1500), (0x1033B50, 0x1033B90, STACK))
    for exit_path in exits:
        level = 0.75
        writes.clear()
        first = enter()
        # The display changes while watching A. Open related video B, then go back.
        # Navigation can defer A's departure until after B has appeared.
        level = 0.25
        second = enter()
        leave(first, exit_path)
        playing = level
        leave(second, exit_path)
        expected = (0.75, 0.25) if original else (0.25, 0.25)
        assert (playing, level) == expected, f"brightness on navigation: 0.25 -> {playing} -> {level}"
        assert writes == ([0.75, 0.25] if original else [])

        # Changing Control Center on the last page should survive returning to the feed.
        saved = enter()
        level = 0.625
        leave(saved, exit_path)
        assert level == (0.25 if original else 0.625)

    # Both explicit sliders still reach the same display with the requested level.
    writes.clear()
    cpu.reg_write(arm.UC_ARM64_REG_D8, int.from_bytes(struct.pack("<d", 0.625), "little"))
    run(0xB5A718, 0xB5A748)  # LiveTouchSurface
    cpu.mem_write(STACK + 0x20, struct.pack("<d", 0.375))
    run(0x11D3400, 0x11D3430)  # PlayerGestures
    assert writes == [0.625, 0.375]
    print("Verified brightness on video entry, both exits, and explicit live/video gestures.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ipa", type=Path)
    parser.add_argument("--original", action="store_true")
    args = parser.parse_args()
    with ZipFile(args.ipa) as ipa:
        verify(ipa.read("Payload/PiliNative.app/PiliNative"), args.original)
