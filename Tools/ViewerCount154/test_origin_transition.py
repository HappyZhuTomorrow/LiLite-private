"""Run the origin-selection and card-registration paths in build 79, with two ASLR slides."""

import argparse
import struct
from pathlib import Path
from zipfile import ZipFile

from unicorn import Uc, UC_ARCH_ARM64, UC_HOOK_CODE, UC_MODE_ARM
from unicorn import arm64_const as arm

BASE = 0x100000000
HEAP = 0x600000000
NAV, CURRENT, FIRST, SOURCE, OTHER, BRIDGE, STACK = (HEAP + i * 0x1000 for i in range(1, 8))
X = [getattr(arm, f"UC_ARM64_REG_X{i}") for i in range(31)]


def run(image, slide, original):
    vm = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    vm.mem_map(BASE + slide, (len(image) + 0xfff) & -0x1000)
    vm.mem_write(BASE + slide, image)
    vm.mem_map(HEAP, 0x9000)

    def put(address, value):
        vm.mem_write(address, struct.pack("<Q", value))

    def at(entry, stop):
        vm.emu_start(entry + slide, stop + slide, count=100)
        assert vm.reg_read(arm.UC_ARM64_REG_PC) == stop + slide

    calls = []

    def bridge(_vm, _address, _size, _data):
        arguments = tuple(vm.reg_read(reg) for reg in X[:3])
        calls.append(arguments)
        result = FIRST if arguments == (NAV, CURRENT, SOURCE) else arguments[1]
        assert vm.reg_read(arm.UC_ARM64_REG_SP) % 16 == 0
        # A C callback may clobber its volatile registers.
        for reg in X[:18]:
            vm.reg_write(reg, 0xfed)
        vm.reg_write(X[0], result)
        vm.reg_write(arm.UC_ARM64_REG_PC, vm.reg_read(X[30]))

    vm.hook_add(UC_HOOK_CODE, bridge, begin=BRIDGE, end=BRIDGE)
    put(0x103760680 + slide, BRIDGE)
    for operation, nav, current, source in (
        (1, NAV, CURRENT, SOURCE), (2, NAV, CURRENT, SOURCE),
        (2, OTHER, CURRENT, SOURCE), (2, NAV, OTHER, SOURCE), (2, NAV, CURRENT, OTHER),
    ):
        vm.reg_write(arm.UC_ARM64_REG_SP, STACK)
        frame = STACK + 0xd0
        vm.reg_write(X[29], frame)
        for reg, value in zip(X[:4], (nav, operation, current, source)):
            vm.reg_write(reg, value)
        # Build 79 maps the delegate's actual nav/op/from/to arguments into
        # these callee-saved registers before querying gesture state.
        at(0x1015041d0, 0x1015041e0)
        calls.clear()
        at(0x1015042dc, 0x1015042e0)
        entered = operation == 2 and not original
        assert calls == ([(nav, current, source)] if entered else [])
        selected = FIRST if entered and (nav, current, source) == (NAV, CURRENT, SOURCE) else current
        assert struct.unpack("<Q", vm.mem_read(frame - 0xa0, 8))[0] == selected
        assert vm.reg_read(arm.UC_ARM64_REG_SP) == STACK
        assert [vm.reg_read(X[r]) for r in (19, 21, 28, 29)] == [operation, nav, source, frame]

        # First selection is the host's per-page navigation style. Restore
        # the spill exactly as MotionRouting does, even after clobbering x25.
        vm.reg_write(X[25], 0)
        at(0x10150458c, 0x1010ab8c4)
        assert [vm.reg_read(r) for r in X[:3]] == [nav, operation, selected]
        if operation != 2:
            continue
        # The system-page registry and preferredTransition inspection consult
        # the same selected page. Ordinary custom pops continue into CardZoom.
        at(0x101504684, 0x101504690)
        at(0x1015046a8, 0x102b60660)
        assert vm.reg_read(X[2]) == selected
        at(0x1015046d0, 0x102b6e420)
        assert vm.reg_read(X[0]) == selected
        at(0x1015046f8, 0x10144aad4)
        at(0x10144ab44, 0x102b6cf20)
        assert vm.reg_read(X[2]) == selected  # CardZoom.origins.object(forKey:)

    # UIKit's interactive-pop branch bypasses the added selection and tells
    # CardZoom not to enter the ordinary button-close animator.
    calls.clear()
    vm.reg_write(X[19], 2)
    vm.reg_write(X[25], CURRENT)
    at(0x1015042d0, 0x101504690)
    assert vm.reg_read(X[20]) == CURRENT
    at(0x1015046f8, 0x101504710)
    assert not calls


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ipa", type=Path)
    parser.add_argument("--original", action="store_true")
    args = parser.parse_args()
    with ZipFile(args.ipa) as archive:
        image = archive.read("Payload/PiliNative.app/PiliNative")
    for slide in (0, 0x4000000):
        run(image, slide, args.original)
    print("Button pop, first-card lookup, system zoom, push and interactive routing passed")
