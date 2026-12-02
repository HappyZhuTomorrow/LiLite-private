"""Exercise build 80's custom card return and the stock root dock opacity tail."""

import argparse
import hashlib
import struct
from pathlib import Path
from zipfile import ZipFile

from unicorn import Uc, UC_ARCH_ARM64, UC_HOOK_CODE, UC_MODE_ARM
from unicorn import arm64_const as arm

BASE = 0x100000000
HEAP = 0x600000000
SCENE, TRANSITION, STAGE, DIM, CONTEXT, HOLD, BAR, BEGIN, END, STACK = (
    HEAP + i * 0x1000 for i in range(10))
X = [getattr(arm, f"UC_ARM64_REG_X{i}") for i in range(31)]


def run(image, slide, original):
    vm = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    vm.mem_map(BASE + slide, (len(image) + 0xFFF) & -0x1000)
    vm.mem_write(BASE + slide, image)
    vm.mem_map(HEAP, 0xC000)
    def qword(address, value):
        vm.mem_write(address, struct.pack("<Q", value))
    qword(0x103889E68 + slide, 0x48)
    qword(0x1037a2738 + slide, BEGIN)
    qword(0x1037a2740 + slide, END)
    qword(SCENE + 0x20, STAGE)
    qword(SCENE + 0x10, STAGE + 0x100)
    qword(SCENE + 0x38, DIM)
    events = []
    def external(_vm, addr, _size, _data):
        if addr == 0x102B8D6F8 + slide:
            assert vm.reg_read(X[23]) == 0x12345
            events.append("release")
        elif addr == BEGIN:
            assert [vm.reg_read(r) for r in X[:4]] == [STAGE, DIM, CONTEXT, HOLD]
            assert vm.reg_read(X[4]) == STAGE + 0x100
            events.append("begin")
        elif addr == 0x102B8C7BC + slide:
            vm.reg_write(X[0], reduced)
        elif addr == END:
            assert vm.reg_read(X[0]) == BAR
            vm.reg_write(X[0], revealed)
            events.append("query")
        else:
            return
        assert vm.reg_read(arm.UC_ARM64_REG_SP) % 16 == 0
        vm.reg_write(arm.UC_ARM64_REG_PC, vm.reg_read(X[30]))
    vm.hook_add(UC_HOOK_CODE, external)
    # iOS 17/18 builds the collapsed dock with FloatingTabStrip and StripMorph.
    # Keep both SwiftUI bodies and exercise StripMorph's native animation progress
    # get/set witnesses, which are independent of the card's UITabBar hold.
    assert hashlib.sha256(image[0x14D126C:0x14D3070]).hexdigest() == (
        "589678859bf9f5f34f99341badd69c0ffaaf4f5e664e503e2bc0910772794687")
    for progress in (0.0, 0.35, 1.0):
        vm.mem_write(STAGE, struct.pack("<d", progress))
        vm.reg_write(X[20], SCENE)
        vm.reg_write(X[0], STAGE)
        vm.reg_write(X[8], DIM)
        for record, native in [(0x2C74C10, 0x14D4D64), (0x2C74C08, 0x14D4D58)]:
            assert record + struct.unpack_from("<i", image, record)[0] == native
            vm.emu_start(BASE + native + slide, BASE + native + slide + 8, count=2)
        assert struct.unpack("<d", vm.mem_read(DIM, 8))[0] == progress
    # The custom close stage is entered by both button-back and interactive pop.
    # ZoomTabBarHold is nil when returning to a pushed page.
    for at_root in (False, True):
        qword(TRANSITION + 0x48, HOLD if at_root else 0)
        for n, v in [(20, SCENE), (21, CONTEXT), (22, TRANSITION), (23, 0x12345)]:
            vm.reg_write(X[n], v)
        vm.reg_write(arm.UC_ARM64_REG_SP, STACK)
        events.clear()
        vm.emu_start(0x10147226C + slide, 0x101472270 + slide, count=50)
        assert events == (["begin", "release"] if at_root and not original else ["release"]), events
        assert vm.reg_read(arm.UC_ARM64_REG_SP) == STACK
    for reduced in (False, True):
        for revealed in (False, True):
            events.clear()
            vm.reg_write(X[19], BAR)
            expected = 0x10146EF10 if (reduced or (revealed and not original)) else 0x10146ef84
            vm.emu_start(0x10146ef08 + slide, expected + slide, count=50)
            assert vm.reg_read(X[0]) == (reduced or (revealed and not original))
            assert events == ([] if reduced or original else ["query"])
            # Execute the actual decision. The later block adds a -1 to 0
            # opacity ramp. A bar already revealed must take the removal block.
            assert vm.reg_read(arm.UC_ARM64_REG_PC) == expected + slide


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ipa", type=Path)
    parser.add_argument("--original", action="store_true")
    args = parser.parse_args()
    with ZipFile(args.ipa) as archive:
        host = archive.read("Payload/PiliNative.app/PiliNative")
    for slide in (0, 0x4000000):
        run(host, slide, args.original)
    print("Legacy strip progress, home dock staging, nested-page exclusion and post-pop fade selection passed")
