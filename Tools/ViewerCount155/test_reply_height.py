"""Replay the default reply-sheet detent with the build-80 player's live scroll state."""

import argparse
import struct
from pathlib import Path
from zipfile import ZipFile

from unicorn import Uc, UC_ARCH_ARM64, UC_HOOK_CODE, UC_MODE_ARM
from unicorn import arm64_const as arm


BASE = 0x100000000
PAGE, METADATA, LAYOUT, SHEET, ITEMS, FOLD, STACK = (
    0x200000000 + 0x1000 * i for i in range(7)
)


def bits(value):
    return struct.unpack("<Q", struct.pack("<d", value))[0]


def verify(image, original):
    cpu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    cpu.mem_map(BASE, (len(image) + 4095) & ~4095)
    cpu.mem_write(BASE, image)
    cpu.mem_map(PAGE, 0x8000)
    setreg, reg = cpu.reg_write, cpu.reg_read
    cpu.mem_write(METADATA + 0xB8, struct.pack("<i", 0x100))  # PlaybackPanels.__fold
    cpu.mem_write(PAGE + 0x100, struct.pack("<Q", FOLD))
    cpu.mem_write(SHEET + 16, struct.pack("<Q", ITEMS))  # Binding<[ReplyPanelItem]>
    fold_reads = []
    scale = 1.0

    def service(vm, address, _size, _context):
        pc = address - BASE
        if pc == 0x2B89690:  # Binding.wrappedValue
            vm.mem_write(reg(arm.UC_ARM64_REG_X8), bytes(vm.mem_read(reg(arm.UC_ARM64_REG_X20) + 16, 8)))
        elif pc == 0x2B89A68:  # LazyState<PanelFold>.wrappedValue
            assert reg(arm.UC_ARM64_REG_X20) == PAGE + 0x100
            vm.mem_write(reg(arm.UC_ARM64_REG_X8), struct.pack("<Q", FOLD))
            fold_reads.append(FOLD)
        elif pc == 0xE8C47C:  # interface scaling enabled
            setreg(arm.UC_ARM64_REG_X0, int(scale != 1))
        elif pc == 0x2B863B4:  # AppStorage<Double>.wrappedValue
            vm.mem_write(reg(arm.UC_ARM64_REG_X8), struct.pack("<d", scale))
        elif pc not in (0x7084, 0xA6CC, 0x2B8E268, 0x2B85A78, 0x2B8E07C,
                        0x2B8E46C, 0x2B8E478, 0x2B8E484):
            return
        setreg(arm.UC_ARM64_REG_PC, reg(arm.UC_ARM64_REG_LR))

    cpu.hook_add(UC_HOOK_CODE, service)

    def run(start, end):
        cpu.emu_start(BASE + start, BASE + end, count=1200)
        assert reg(arm.UC_ARM64_REG_PC) == BASE + end

    page, expanded, span, limit = 810.0, 540.0, 300.0, 196.0
    for offset, following, mode, count, scale in (
        (150, False, 0, 1, 1.0), (0, False, 0, 1, 1.0), (300, False, 0, 2, 1.0),
        (150, True, 0, 1, 1.25), (380, True, 0, 1, 1.0), (900, True, 0, 1, 1.0),
        (380, False, 0, 1, 1.0), (150, False, 0, 0, 1.0), (80, False, 0, 1, 1.0),
        (-15, False, 0, 1, 1.0), (0, False, 0, 1, 0.75), (300, True, 1, 1, 1.0),
        (300, True, 2, 1, 1.0), (300, True, 3, 1, 1.0),
    ):
        cpu.mem_write(LAYOUT + 0x250, struct.pack("<I", mode))
        cpu.mem_write(ITEMS + 16, struct.pack("<Q", count))
        cpu.mem_write(FOLD + 0x30, struct.pack("<d", offset))
        cpu.mem_write(FOLD + 0x41, b"\x01")  # folding enabled
        cpu.mem_write(FOLD + 0x48, struct.pack("<ddB", span, limit, following))
        for register, value in ((19, LAYOUT), (20, PAGE), (21, SHEET), (24, PAGE), (26, METADATA)):
            setreg(getattr(arm, f"UC_ARM64_REG_X{register}"), value)
        setreg(arm.UC_ARM64_REG_SP, STACK)
        # The page has already accounted for scaling, hinge clearance and bottom insets.
        base_height = (page - expanded) * scale
        setreg(arm.UC_ARM64_REG_D8, bits(base_height))
        fold_reads.clear()
        run(0x1199E00, 0x1199E04)  # ReplyPanelSheet.height store in PlaybackPanels
        assert reg(arm.UC_ARM64_REG_D8) == bits(base_height)  # also used for the playlist
        assert reg(arm.UC_ARM64_REG_SP) == STACK
        setreg(arm.UC_ARM64_REG_X20, SHEET)
        run(0x12E4434, 0x12E4448)  # stock minimum and PresentationDetent.height argument
        reading = mode == 0 and count > 0 and not original
        visible_lift = min(max(0, offset), span + (limit if following else 0)) if reading else 0
        expected = max(260.0, base_height + visible_lift * scale)
        actual = reg(arm.UC_ARM64_REG_D0)
        assert actual == bits(expected), (offset, expected, struct.unpack("<d", struct.pack("<Q", actual))[0])
        assert bool(fold_reads) == reading
    print("Verified default reply height after scrolling, closing, reopening, scaling and layout changes.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ipa", type=Path)
    parser.add_argument("--original", action="store_true")
    args = parser.parse_args()
    with ZipFile(args.ipa) as ipa:
        verify(ipa.read("Payload/PiliNative.app/PiliNative"), args.original)
