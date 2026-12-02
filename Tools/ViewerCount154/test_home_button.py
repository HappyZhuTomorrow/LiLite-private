"""Check the actual build-79 player header and its SwiftUI body contract in an IPA."""

import argparse
import hashlib
from itertools import product
from pathlib import Path
import struct
import sys
from zipfile import ZipFile

from unicorn import Uc, UC_ARCH_ARM64, UC_HOOK_CODE, UC_MODE_ARM
from unicorn import arm64_const as arm

from home_button import ANY_VIEW_TYPE, HOME_BUTTON, HOME_ENTRY, HOME_SYMBOLS, NATIVE_BODY_TYPE
sys.path.append(str(Path(__file__).resolve().parents[1] / "ViewerCount150"))
from test_card_cover import exports

BASE = 0x100000000
SYMBOL = b"_LiLite152WriteHomeHeader"
X = [getattr(arm, f"UC_ARM64_REG_X{i}") for i in range(31)]
HEAP = 0x801000000
SELF, CHROME, META, TABLE, OUTPUT, SWIFT, END = [HEAP + n * 0x1000 for n in range(1, 8)]
STACK = HEAP + 0x14000
BACK = 0xABCD1234
ERASED = 0x92344234
RESULT = 0x67898765
WITNESS = 0x44557788


def u32(buf, at):
    return struct.unpack_from("<I", buf, at)[0]


def relative(buf, at):
    return at + struct.unpack_from("<i", buf, at)[0]


def commands(image):
    pos = 32
    for _ in range(u32(image, 16)):
        yield u32(image, pos), pos
        pos += u32(image, pos + 4)


def check_binding(image, framework):
    libs = []
    for cmd, p in commands(image):
        if cmd in (0xC, 0x80000018, 0x8000001F, 0x80000023, 0x20):
            o = p + u32(image, p + 8)
            libs.append(image[o:image.index(b"\0", o)])
        if cmd == 0x80000034:
            fixups = u32(image, p + 8)
    _, _, imports, names, count, fmt, compressed = struct.unpack_from("<7I", image, fixups)
    assert (fmt, compressed) == (1, 0)
    bound, = struct.unpack_from("<Q", image, HOME_SYMBOLS["LiLite152HeaderGOT"] - BASE)
    assert bound >> 63 == 1 and (bound & 0xFFFFFF) < count
    record = u32(image, fixups + imports + 4 * (bound & 0xFFFFFF))
    name = fixups + names + (record >> 9)
    assert image[name:image.index(b"\0", name)] == SYMBOL
    assert libs[(record & 255) - 1].endswith(b"/LiLiteViewers.framework/LiLiteViewers")
    if framework is not None:
        trie, size = next(struct.unpack_from("<II", framework, p + 8) for cmd, p in commands(framework)
                          if cmd == 0x80000033)
        assert exports(framework[trie:trie + size], SYMBOL)


def metadata(image, original):
    # The native header's original opaque body and single-level back action remain alive.
    assert hashlib.sha256(image[0x117c728:0x117CC20]).hexdigest() == (
        "2dfae60de19507a51c1ab21f022dc02930286f9988fcbb99ba908ea1f7f66340")
    assert relative(image, 0x2C24C10) == NATIVE_BODY_TYPE
    # View.Body's tagged type, its opaque underlying type and the Swift reflection record.
    expected = NATIVE_BODY_TYPE if original else ANY_VIEW_TYPE
    assert relative(image, 0x2C24A08) == expected + 1
    assert relative(image, 0x2E047A8) == relative(image, 0x33E0AB0) == expected
    assert image[ANY_VIEW_TYPE] == 2 and relative(image, ANY_VIEW_TYPE + 1) == 0x375CDC8
    assert image[ANY_VIEW_TYPE + 5] == 0
    # The specialized VWT/witness used to move and erase the old concrete type is distinct.
    record = relative(image, 0x2E047AC)
    assert image[record:record + 2] == b"\xff\x09"
    assert relative(image, record + 2) == (0x118C7E8 if original else HOME_ENTRY - BASE + 0xC0)
    for offset, old, new in HOME_BUTTON:
        assert image[offset:offset + 4] == bytes.fromhex(old if original else new)


class HeaderTrace:
    def __init__(self, image, slide):
        self.slide = slide
        self.vm = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        self.vm.mem_map(BASE + slide, (len(image) + 4095) & -4096)
        self.vm.mem_write(BASE + slide, image)
        self.vm.mem_map(HEAP, 0x18000)
        self.vm.hook_add(UC_HOOK_CODE, self.framework_call)
        self.write(SELF, CHROME)
        self.write(META - 8, TABLE)
        self.write(HOME_SYMBOLS["LiLite152HeaderGOT"] + slide, SWIFT)
        self.write(HOME_SYMBOLS["LiLite152AnyViewWitnessGOT"] + slide, WITNESS)

    def write(self, at, value):
        self.vm.mem_write(at, struct.pack("<Q", value))

    def read(self, at):
        return struct.unpack("<Q", self.vm.mem_read(at, 8))[0]

    def framework_call(self, vm, pc, _size, _data):
        reg = lambda i: vm.reg_read(X[i])
        result = None
        if pc == 0x100007084 + self.slide:
            assert reg(0) == HOME_SYMBOLS["LiLite152NativeHeaderCache"] + self.slide
            assert reg(1) == HOME_SYMBOLS["LiLite152NativeHeaderRef"] + self.slide
            result = META
        elif pc == HOME_SYMBOLS["LiLite152NativeBackBody"] + self.slide:
            self.scratch = reg(8)
            assert reg(20) == SELF and reg(8) == vm.reg_read(arm.UC_ARM64_REG_SP)
            assert self.scratch + self.size <= STACK - 64 and self.scratch % 16 == 0
            self.write(self.scratch, BACK)
        elif pc == HOME_SYMBOLS["LiLite152NativeBackWitness"] + self.slide:
            result = WITNESS + 24
        elif pc == HOME_SYMBOLS["LiLite152EraseView"] + self.slide:
            assert (reg(0), reg(1), reg(2)) == (self.scratch, META, WITNESS + 24)
            assert self.read(reg(0)) == BACK
            self.write(reg(0), 0)
            result = ERASED
        elif pc == SWIFT:
            assert self.read(reg(0)) == ERASED
            assert reg(1) == self.shown and reg(2) == OUTPUT
            assert vm.reg_read(arm.UC_ARM64_REG_D0) == self.read(SELF + 8)
            self.write(reg(0), 0)
            self.write(reg(2), RESULT)
        else:
            return
        self.calls.append(pc)
        assert vm.reg_read(arm.UC_ARM64_REG_SP) % 16 == 0
        for i in range(18):
            vm.reg_write(X[i], 0xBADC0DE)
        if result is not None:
            vm.reg_write(X[0], result)
        vm.reg_write(arm.UC_ARM64_REG_PC, reg(30))

    def run(self, shown, inset, size):
        self.shown, self.size = shown, size
        self.calls = []
        self.vm.mem_write(CHROME + 16, bytes([shown]))
        self.vm.mem_write(SELF + 8, struct.pack("<d", inset))
        self.write(TABLE + 64, size)
        self.write(OUTPUT, 0)
        for i in range(19, 30):
            self.vm.reg_write(X[i], 0xABBA00 + i)
        self.vm.reg_write(X[20], SELF)
        saved = [self.vm.reg_read(r) for r in X[19:30]]
        self.vm.reg_write(X[8], OUTPUT)
        self.vm.reg_write(X[30], END)
        self.vm.reg_write(arm.UC_ARM64_REG_SP, STACK)
        self.vm.emu_start(BASE + 0x117CCE8 + self.slide, END, count=100)
        assert self.read(OUTPUT) == RESULT and len(self.calls) == 5
        assert self.vm.reg_read(arm.UC_ARM64_REG_PC) == END
        assert self.vm.reg_read(arm.UC_ARM64_REG_SP) == STACK
        assert [self.vm.reg_read(r) for r in X[19:30]] == saved
        self.vm.emu_start(HOME_ENTRY + 0xC0 + self.slide, END, count=6)
        assert self.vm.reg_read(X[0]) == WITNESS and self.vm.reg_read(arm.UC_ARM64_REG_PC) == END


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ipa", type=Path)
    parser.add_argument("--original", action="store_true")
    parser.add_argument("--host-only", action="store_true", help="Skip the framework export for local host fixtures")
    args = parser.parse_args()
    with ZipFile(args.ipa) as archive:
        app = "Payload/PiliNative.app/"
        host = archive.read(app + "PiliNative")
        metadata(host, args.original)
        if not args.original:
            framework = None if args.host_only else archive.read(app + "Frameworks/LiLiteViewers.framework/LiLiteViewers")
            check_binding(host, framework)
            for slide in (0, 0x20A0000):
                trace = HeaderTrace(host, slide)
                for shown, inset, size in product((False, True), (0.0, 24.0, 57.5), (81, 512)):
                    trace.run(shown, inset, size)
    print("Verified the native Back, player header metadata and associated View witness"
          + ("" if args.original else ", including 24 visibility/inset/ownership cases"))
