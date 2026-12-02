"""Exercise the build-79 Marker install and touch paths against a changing navigation hierarchy."""
import argparse
import struct
from pathlib import Path
from zipfile import ZipFile

from unicorn import Uc, UC_ARCH_ARM64, UC_HOOK_CODE, UC_MODE_ARM
from unicorn import arm64_const as arm


BASE = 0x100000000
HEAP = 0x600000000
(MARKER, WINDOW, ROOT, PAGE, ROOT_VIEW, NAV, LIST, REPLACEMENT, GESTURE,
 ARRAY, VIEW_CONTROLLER_CLASS, SCROLL_CLASS, END, STACK) = (
    HEAP + 0x1000 * i for i in range(1, 15))
X = [getattr(arm, f"UC_ARM64_REG_X{i}") for i in range(31)]
D = [getattr(arm, f"UC_ARM64_REG_D{i}") for i in range(4)]
INSTALL, BEGIN = 0x14EE974, 0x14EE2B0


class Navigation:
    def __init__(self, image, slide, major):
        self.base, self.major = BASE + slide, major
        self.vm = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        self.vm.mem_map(self.base, (len(image) + 4095) & -4096)
        self.vm.mem_write(self.base, image)
        self.vm.mem_map(HEAP, 0x10000)
        for slot, value in [(0x384D2B0, 0x20), (0x384D2C0, 0x40), (0x384D2C8, 0x60),
                            (0x384D2D0, 0x68), (0x384D2D8, 0x70), (0x384D2E0, 0x78),
                            (0x384D2E8, 0x80), (0x37B8F88, VIEW_CONTROLLER_CLASS),
                            (0x37B8DD0, SCROLL_CLASS)]:
            self.put(self.base + slot, value)
        self.put(ARRAY + 0x10, 1)
        self.put(ARRAY + 0x20, ROOT)
        self.put(MARKER + 0x60, GESTURE)
        self.attached = False
        self.top = ROOT
        self.in_root = True
        self.width = 390
        self.edge = 0
        self.registrations = []
        self.gesture_hosts = []
        self.vm.hook_add(UC_HOOK_CODE, self.runtime)

    def put(self, address, value):
        self.vm.mem_write(address, struct.pack("<Q", value))

    def get(self, address):
        return int.from_bytes(self.vm.mem_read(address, 8), "little")

    def execute(self, entry, arg=0):
        vm = self.vm
        vm.reg_write(X[0], arg)
        vm.reg_write(X[20], MARKER)
        vm.reg_write(X[30], END)
        vm.reg_write(arm.UC_ARM64_REG_SP, STACK)
        vm.emu_start(self.base + entry, END, count=2000)
        assert vm.reg_read(arm.UC_ARM64_REG_PC) == END
        assert vm.reg_read(arm.UC_ARM64_REG_SP) == STACK

    def runtime(self, vm, address, size, data):
        at = address - self.base
        r = lambda i: vm.reg_read(X[i])
        def floats(*values):
            for reg, v in zip(D, values):
                vm.reg_write(reg, int.from_bytes(struct.pack("<d", v), "little"))
        result = None
        if at == 0x2B7B980:  # window
            result = WINDOW
        elif at == 0x2B6C9E0:  # nextResponder
            result = ROOT if self.attached and r(0) == MARKER else 0
        elif at == 0x2B5AF50:  # dynamicCastObjCClass
            matches = {VIEW_CONTROLLER_CLASS: (ROOT, PAGE), SCROLL_CLASS: (LIST, REPLACEMENT)}
            result = r(0) if r(0) in matches[r(1)] else 0
        elif at == 0x2B6C660:
            result = NAV if r(0) == ROOT else 0
        elif at == 0x2B79C00:
            result = self.top
        elif at in (0x2B7B620, 0x2B57374, 0x730C):
            result = ARRAY
        elif at == 0x2B7B660:
            result = ROOT_VIEW if r(0) == ROOT else 0
        elif at == 0x2B690C0:
            result = int(r(2) == ROOT_VIEW and
                         (r(0) == MARKER or self.in_root and r(0) in (LIST, REPLACEMENT)))
        elif at == 0x2B5B580:  # Swift weak loadStrong
            result = self.get(r(0))
        elif at == 0x2B5B544:  # Swift weak assign
            self.put(r(0), r(1))
        elif at == 0x2B69EC0:  # isScrollEnabled
            result = 1
        elif at == 0x2B60800:  # contentSize
            floats(self.width, 2500)
        elif at == 0x2B5D0E0:  # adjustedContentInset
            floats(0, 0, 0, 0)
        elif at == 0x2B5EDA0:  # bounds
            floats(0, 0, self.width if r(0) in (LIST, REPLACEMENT) else 390, 780)
        elif at in (0x2B58F28, 0x2B58ED4):  # CGRectGetWidth/Height
            vm.reg_write(D[0], vm.reg_read(D[2 if at == 0x2B58F28 else 3]))
        elif at == 0x2B5CB20:  # addGestureRecognizer:
            self.gesture_hosts.append(r(0))
        elif at == 0x2B6D940:
            result = GESTURE
        elif at == 0x2B607E0:  # contentScrollViewForEdge:
            assert r(0) == ROOT and r(2) == 4
            result = self.edge
        elif at == 0x2B73160:  # setContentScrollView:forEdge:
            assert r(0) == ROOT and r(3) == 4
            self.edge = r(2)
            self.registrations.append(self.edge)
        elif at == 0x2AC2B68:
            assert [r(i) for i in range(4)] == [2, 26, 0, 0]
            result = int(self.major >= 26)
        elif 0x2B5A56C <= at <= 0x2B5A608 and (at - 0x2B5A56C) % 12 == 0:
            # The linker emits retain_x1, retain_x19.. and so on in name order.
            registers = {0x2B5A578: 19, 0x2B5A590: 20, 0x2B5A5A8: 22,
                         0x2B5A5C0: 24, 0x2B5A5CC: 25, 0x2B5A608: 8}
            result = r(registers[at])
        elif at in (0x2B5A524, 0x2B5A548, 0x2B5A458, 0x2B5AE3C,
                    0x2B6FEE0, 0x2B5CF40, 0x2B70320):
            pass
        elif 0x2B5A470 <= at <= 0x2B5A518 and (at - 0x2B5A470) % 12 == 0:
            pass  # objc_release and its register-specific stubs
        else:
            return
        if result is not None:
            vm.reg_write(X[0], result)
        vm.reg_write(arm.UC_ARM64_REG_PC, r(30))


def exercise(image, slide, major, original):
    nav = Navigation(image, slide, major)
    nav.execute(INSTALL)
    assert nav.get(MARKER + 0x68) == WINDOW and nav.get(MARKER + 0x78) == 0
    nav.execute(BEGIN, LIST)  # Still in the temporary window.
    nav.execute(BEGIN, LIST)
    assert nav.registrations == [] and nav.gesture_hosts == [WINDOW]
    nav.attached = True
    nav.top = PAGE  # A video is still in front of the originating tab.
    nav.execute(BEGIN, LIST)
    assert nav.registrations == [] and nav.get(MARKER + 0x78) == 0
    nav.top = ROOT
    nav.in_root = False  # Window probe received a scroll from another tab.
    nav.execute(BEGIN, LIST)
    assert nav.registrations == [] and nav.get(MARKER + 0x78) == 0
    nav.in_root = True
    nav.execute(BEGIN, LIST)
    expected = [LIST] if major >= 26 and not original else []
    assert nav.registrations == expected, (
        "The first full-width scroll after the root reappeared did not bind its bottom edge",
        nav.registrations, expected)
    nav.execute(INSTALL)  # A normal install resolves the current root on all OS versions.
    nav.execute(BEGIN, LIST)
    nav.execute(BEGIN, LIST)
    assert nav.registrations == [LIST]
    nav.width = 100  # A side column cannot take the page-wide bottom edge.
    nav.execute(BEGIN, REPLACEMENT)
    assert nav.registrations == [LIST]
    nav.width = 390
    nav.execute(BEGIN, REPLACEMENT)
    assert nav.registrations == [LIST, REPLACEMENT] and nav.gesture_hosts == [WINDOW, ROOT_VIEW]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ipa", type=Path)
    parser.add_argument("--original", action="store_true")
    args = parser.parse_args()
    with ZipFile(args.ipa) as ipa:
        host = ipa.read("Payload/PiliNative.app/PiliNative")
    for slide in (0, 0x2110000):
        for major in (17, 18, 26, 27):
            exercise(host, slide, major, args.original)
    print("Native marker install, scroll identity and root recovery passed")
