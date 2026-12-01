"""Trace the official 1.0.50 card-return path in an unsigned arm64 IPA.

UIKit objects, the original card lookup and the framework entry have fixtures.
The routes, transition instructions, object field reads, Optional checks, ABI
and dyld chained import binding come from the executable in the supplied IPA.
"""

import argparse
from itertools import product
from pathlib import Path
import struct
from zipfile import ZipFile

from unicorn import Uc, UC_ARCH_ARM64, UC_HOOK_CODE, UC_MODE_ARM
from unicorn import arm64_const as arm


BASE = 0x100000000
BEGIN_COVER_SYMBOL = b"_LiLite150BeginCardCover"
FRAMEWORK = "Payload/PiliNative.app/Frameworks/LiLiteViewers.framework/LiLiteViewers"
X = [getattr(arm, f"UC_ARM64_REG_X{i}") for i in range(31)]

HEAP = 0x600000000
TRANSITION, ORIGIN, SCENE, VIDEO, LIST, STAGE, GROUND, SHADOW, CLOSURE, BRIDGE, IMAGE, MARKER, DIM = (
    HEAP + i * 0x1000 for i in range(1, 14))
STACK = HEAP + 0x12000
FRAME = struct.pack("<4d", 14, 377, 169, 153)
COVER = struct.pack("<4d", 14, 377, 169, 100)
HERO = struct.pack("<4d", 0, 62, 390, 224)


def u32(buf, offset):
    return struct.unpack_from("<I", buf, offset)[0]


def check_dyld_bind(image, framework, cover_got):
    # Require the chained bind actually used by the arm64 stub to point
    # to the packaged framework and to the expected exported symbol.
    pos = 32
    libraries = []
    for _ in range(u32(image, 16)):
        command, size = struct.unpack_from("<II", image, pos)
        if command in (0xC, 0x80000018, 0x8000001F, 0x80000023, 0x20):
            start = pos + u32(image, pos + 8)
            libraries.append(image[start:image.index(b"\0", start)])
        elif command == 0x80000034:
            fixups = u32(image, pos + 8)
        pos += size
    version, _, imports, names, count, fmt, compressed = struct.unpack_from("<7I", image, fixups)
    assert (version, fmt, compressed) == (0, 1, 0)
    bound = struct.unpack_from("<Q", image, cover_got - BASE)[0]
    assert bound >> 63 == 1, "closing has no bound cover renderer in this IPA"
    number = bound & 0xFFFFFF
    assert number < count
    entry = u32(image, fixups + imports + 4 * number)
    symbol = fixups + names + (entry >> 9)
    assert image[symbol:image.index(b"\0", symbol)] == BEGIN_COVER_SYMBOL
    assert libraries[(entry & 255) - 1].endswith(b"/LiLiteViewers.framework/LiLiteViewers")
    # Verify the Mach-O exports trie, not the presence of a symbol-name string.
    pos = 32
    for _ in range(u32(framework, 16)):
        command, size = struct.unpack_from("<II", framework, pos)
        if command == 0x80000033:
            offset, length = struct.unpack_from("<II", framework, pos + 8)
            assert exports(framework[offset:offset + length], BEGIN_COVER_SYMBOL)
            return
        pos += size
    raise AssertionError("framework has no exports trie")


def exports(trie, symbol):
    def uleb(pos):
        value = shift = 0
        while pos < len(trie):
            byte = trie[pos]
            pos += 1
            value |= (byte & 0x7F) << shift
            if byte < 128:
                return value, pos
            shift += 7
        raise AssertionError("invalid exports trie")

    pos = 0
    while True:
        terminal_size, pos = uleb(pos)
        if not symbol:
            return bool(terminal_size)
        pos += terminal_size
        children = trie[pos]
        pos += 1
        for _ in range(children):
            end = trie.index(0, pos)
            edge = trie[pos:end]
            child, pos = uleb(end + 1)
            if symbol.startswith(edge):
                symbol = symbol[len(edge):]
                pos = child
                break
        else:
            return False


class Trace:
    # Host-specific entry points, class fields and UIKit calls for the 1.0.50 build.
    stage_closing = 0x1012E16E8
    stage_hook = 0x1012E1A84
    source_lookup = 0x1012D9588
    origin_offset = 0x1035A2448
    marker_offset = 0x1035A21D8
    cover_got = 0x1034CCD30
    layout_if_needed = 0x10297D100
    weak_load = 0x10296DFBC
    release = 0x10296CED0
    set_alpha = 0x102984600
    end_fade_range = (0x1012E9AE8, 0x1012E9B10)
    system_zoom_range = (0x10138D274, 0x10138D32C)
    disabled_range = (0x1012E7D08, 0x1012E7DA0)
    motion_choice = 0x1012E7D40
    reduced_ctor = 0x1012E6848
    custom_ctor = 0x1012E649C
    opening_offset = 0x1035A2450
    animate_transition = 0x1012DEBEC
    opening_entry = 0x1012DECEC
    interactive_call = 0x1012E2860
    end_gesture = 0x1012E38DC
    cancel_gesture = 0x1012E3908
    commit_gesture = 0x1012E38E0
    gesture_close_call = 0x1012E38FC
    button_close_call = 0x1012DECBC
    close = 0x1012E1C54

    def __init__(self, image, slide):
        self.slide = slide
        self.vm = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        self.vm.mem_map(BASE + slide, (len(image) + 0xFFF) & ~0xFFF)
        self.vm.mem_write(BASE + slide, image)
        self.vm.mem_map(HEAP, 0x14000)
        self.events = []
        self.vm.hook_add(UC_HOOK_CODE, self.external)
        self.write64(self.origin_offset + slide, 0x88)
        self.write64(self.marker_offset + slide, 0x38)
        self.write64(TRANSITION + 0x88, ORIGIN)
        self.write64(self.cover_got + slide, BRIDGE)
        for member, view in [(0x10, VIDEO), (0x18, LIST), (0x20, STAGE),
                             (0x28, GROUND), (0x38, DIM), (0x40, SHADOW)]:
            self.write64(SCENE + member, view)
        self.vm.mem_write(SCENE + 0x120, HERO)
        self.write64(CLOSURE + 0x10, SCENE)

    def write64(self, address, value):
        self.vm.mem_write(address, struct.pack("<Q", value))

    def run(self, start, end):
        self.vm.emu_start(start + self.slide, end + self.slide, count=1000)
        assert self.vm.reg_read(arm.UC_ARM64_REG_PC) == end + self.slide, hex(start)

    def external(self, vm, address, _size, _data):
        read = vm.reg_read
        result = None
        if address == self.layout_if_needed + self.slide:
            assert read(X[0]) == LIST
            self.laid_out = True
        elif address == self.source_lookup + self.slide:
            assert self.laid_out, "card lookup ran before the underlying list had laid out"
            assert read(X[20]) == ORIGIN and read(X[0]) == GROUND and read(X[1]) == 1
            # 1 is no card, 0 a card without UIImage, any other value is +1 UIImage.
            if self.picture == IMAGE:
                self.owned.append(IMAGE)
            data = FRAME + COVER + struct.pack("<dQ", 10, self.picture)
            vm.mem_write(read(X[8]), data)
        elif address == self.weak_load + self.slide:  # Swift weak load: cover marker
            assert self.picture == 0 and read(X[0]) == ORIGIN + 0x38
            result = self.marker
            if result:
                self.owned.append(result)
        elif address == self.release + self.slide:  # objc_release
            self.owned.remove(read(X[0]))
        elif address == BRIDGE:
            assert [read(r) for r in X[:3]] == [VIDEO, LIST, self.stage]
            assert [bytes(vm.mem_read(read(r), 32)) for r in X[3:6]] == [COVER, HERO, FRAME]
            assert [read(r) for r in X[6:8]] == ([IMAGE, 0] if self.picture == IMAGE else [0, MARKER])
            assert self.owned == [IMAGE if self.picture == IMAGE else MARKER]
            assert struct.unpack("<Q", vm.mem_read(read(arm.UC_ARM64_REG_SP), 8))[0] == DIM
            self.events.append("cover")
        elif address == self.set_alpha + self.slide:  # UIKit setAlpha:
            assert vm.reg_read(arm.UC_ARM64_REG_D0) == 0
            self.events.append(read(X[0]))
        else:
            return
        assert read(arm.UC_ARM64_REG_SP) % 16 == 0
        for register in X[:18]:
            vm.reg_write(register, 0xA1234567)
        if result is not None:
            vm.reg_write(X[0], result)
        vm.reg_write(arm.UC_ARM64_REG_PC, read(X[30]))

    def routes(self):
        # System zoom's registered page makes the navigation delegate return
        # nil. Reduced Motion constructs CardZoomFade instead of CardZoomTransition.
        self.vm.reg_write(X[0], 1)  # systemPages.contains(from)
        self.run(*self.system_zoom_range)
        assert self.vm.reg_read(X[0]) == 0
        self.vm.reg_write(X[22], 0)  # card zoom preference disabled
        self.run(*self.disabled_range)
        assert self.vm.reg_read(X[0]) == 0
        for reduced, constructor in [(True, self.reduced_ctor), (False, self.custom_ctor)]:
            self.vm.reg_write(X[0], int(reduced))
            self.run(self.motion_choice, constructor)
        # The push and pop share animateTransition. Execute its real branch
        # for each opening value up to either the push or stageClosing entry.
        self.write64(self.opening_offset + self.slide, 0x98)
        for opening, dest in [(True, self.opening_entry), (False, self.stage_closing)]:
            self.vm.mem_write(TRANSITION + 0x98, bytes([opening]))
            self.vm.reg_write(X[20], TRANSITION)
            self.vm.reg_write(arm.UC_ARM64_REG_SP, STACK)
            self.run(self.animate_transition, dest)
        self.run(self.interactive_call, self.stage_closing)  # startInteractiveTransition
        for finish, dest in [(False, self.cancel_gesture), (True, self.commit_gesture)]:
            self.vm.reg_write(X[21], int(finish))
            self.run(self.end_gesture, dest)  # end(finish:velocity:), cancel or commit
        self.run(self.gesture_close_call, self.close)
        self.run(self.button_close_call, self.close)

    def stage_return(self, has_hero, picture, marker, stage):
        self.picture, self.marker, self.stage = picture, marker, stage
        self.laid_out = False
        self.owned = []
        vm = self.vm
        self.events.clear()
        vm.mem_write(SCENE + 0x140, bytes([not has_hero]))
        self.write64(SCENE + 0x20, stage)
        for index, register in enumerate(X):
            vm.reg_write(register, 0xCA0000 + index)
        for index, value in [(0, SCENE), (22, TRANSITION), (23, VIDEO), (24, LIST), (25, GROUND)]:
            vm.reg_write(X[index], value)
        vm.reg_write(arm.UC_ARM64_REG_SP, STACK)
        preserved = [vm.reg_read(r) for r in X[18:30]]
        preserved[2] = SCENE  # replaced mov x20, x0
        self.run(self.stage_hook, self.stage_hook + 4)
        assert [vm.reg_read(r) for r in X[18:30]] == preserved
        assert vm.reg_read(X[0]) == SCENE and vm.reg_read(arm.UC_ARM64_REG_SP) == STACK
        assert not self.owned, "leaked the source UIImage or its fallback cover marker"
        return list(self.events)

    def end_fade(self):
        self.events.clear()
        self.write64(SCENE + 0x20, STAGE)
        self.vm.reg_write(X[20], CLOSURE)
        self.vm.reg_write(arm.UC_ARM64_REG_SP, STACK)
        self.run(*self.end_fade_range)
        assert self.events == [STAGE, SHADOW]


def main(trace_type=Trace):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ipa", type=Path)
    parser.add_argument("--original", action="store_true")
    args = parser.parse_args()
    with ZipFile(args.ipa) as archive:
        image = archive.read("Payload/PiliNative.app/PiliNative")
        framework = archive.read(FRAMEWORK) if not args.original else None
    for slide in (0, 0x3450000):
        trace = trace_type(image, slide)
        trace.routes()
        trace.end_fade()
        for hero, picture, marker, stage in product(
                (True, False), (IMAGE, 0, 1), (MARKER, 0), (STAGE, VIDEO)):
            eligible = hero and (picture == IMAGE or picture == 0 and marker)
            expect = ["cover"] if eligible and not args.original else []
            events = trace.stage_return(hero, picture, marker, stage)
            assert events == expect, f"expected {expect} during shrink, got {events}"
    if framework is not None:
        check_dyld_bind(image, framework, trace_type.cover_got)
    print("Custom/system/reduced-motion routes, stage completion fade and 48 card cover ABI cases passed")


if __name__ == "__main__":
    main()
