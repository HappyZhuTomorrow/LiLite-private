"""Exercise the built-in root-notification handler of LiLite 1.0.52 (77)."""
import argparse
from itertools import product
from pathlib import Path
import plistlib
import struct
from zipfile import ZipFile

from unicorn import Uc, UC_ARCH_ARM64, UC_HOOK_CODE, UC_MODE_ARM
from unicorn.arm64_const import (
    UC_ARM64_REG_PC, UC_ARM64_REG_SP, UC_ARM64_REG_X0, UC_ARM64_REG_X8,
    UC_ARM64_REG_X19, UC_ARM64_REG_X20, UC_ARM64_REG_X22, UC_ARM64_REG_X30,
)

APP = "Payload/PiliNative.app/"
ROUTE = b"pili.routes.returnHome"
BASE = 0x100000000


def check_subscription(host):
    assert host[0x31CFD00:0x31CFD00 + len(ROUTE) + 1] == ROUTE + b"\0"
    # Initialize AppLinkPage.returnHome from that string, then store its bridged notification name.
    assert host[0x3F3CEC:0x3F3D10].hex() == (
        "e86e019008013491088100d1010141b2c00280d20000faf291c29a94e8b2019000e903f9")
    # The WindowGroup subscribes to that name with nil object. Its registered
    # receiver (0xe27060) calls the same root handler as the in-app deep link.
    assert host[0xE07C80:0xE07C9C].hex() == "4862019000e943f9684e41f9083580b92803088b010080d2a9757294"
    assert host[0xE07D58:0xE07D64].hex() == "0901009029810191095500a9"
    assert host[0xE27098:0xE270A0].hex() == "9402098b347dff97"


def exercise_root(host):
    vm = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    vm.mem_map(BASE, (len(host) + 0xFFF) & ~0xFFF)
    vm.mem_write(BASE, host)
    heap = 0x60000000
    vm.mem_map(heap, 0x7000)
    app, layout, tabs, metadata, stack = [heap + i * 0x1000 for i in range(1, 6)]
    active, incoming, revision = app + 0x80, app + 0x90, app + 0xA0
    pending_routes, empty_dictionary = heap + 0x200, heap + 0x400
    vm.mem_write(metadata + 0x54, struct.pack("<3i", active - app, incoming - app, revision - app))
    vm.mem_write(layout, struct.pack("<Q", tabs))
    vm.mem_write(BASE + 0x367C470, struct.pack("<Q", empty_dictionary))
    read, write = vm.reg_read, vm.reg_write

    # Execute the application's real State updates. External SwiftUI storage and
    # Swift runtime calls are fixtures, so a wrong field/order or extra reset fails.
    def runtime(_, pc, size, data):
        if pc == BASE + 0xE0DDC0:
            write(UC_ARM64_REG_X0, metadata)
        elif pc == BASE + 0x7704:
            write(UC_ARM64_REG_X0, 1)
        elif pc == BASE + 0x2AA4028:  # State.wrappedValue.get
            value = {incoming: pending_routes, revision: previous}[read(UC_ARM64_REG_X20)]
            vm.mem_write(read(UC_ARM64_REG_X8), struct.pack("<Q", value))
        elif pc == BASE + 0x2AA4034:  # State.wrappedValue.set
            field = read(UC_ARM64_REG_X20)
            value = int.from_bytes(vm.mem_read(read(UC_ARM64_REG_X0), 1 if field == active else 8), "little")
            changes.append((field, value))
        elif pc == BASE + 0x2AA8534:
            assert read(UC_ARM64_REG_X0) == pending_routes
        else:
            return
        write(UC_ARM64_REG_PC, read(UC_ARM64_REG_X30))

    vm.hook_add(UC_HOOK_CODE, runtime)
    count = 0
    for order, launch, previous in product(
            ((), (0,), (0, 2, 3), (3, 2, 0), (3, 1, 2)), (0, 2, 3), (0, 99, (1 << 64) - 1)):
        vm.mem_write(tabs + 0x10, struct.pack("<Q", len(order)))
        if order:
            vm.mem_write(tabs + 0x20, bytes(order))
        vm.mem_write(layout + 0x10, bytes([launch]))
        write(UC_ARM64_REG_X19, app)
        write(UC_ARM64_REG_X22, layout)
        write(UC_ARM64_REG_SP, stack)
        changes = []
        vm.emu_start(BASE + 0xE06694, BASE + 0xE06788, count=250)
        expected_tab = 0 if 0 in order else launch
        assert changes == [(incoming, empty_dictionary), (active, expected_tab),
                           (revision, (previous + 1) % (1 << 64))], (order, changes)
        count += 1
    return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ipa", type=Path)
    parser.add_argument("--original", action="store_true")
    args = parser.parse_args()
    with ZipFile(args.ipa) as ipa:
        info = plistlib.loads(ipa.read(APP + "Info.plist"))
        assert (info["CFBundleShortVersionString"], info["CFBundleVersion"]) == ("1.0.52", "77")
        host = ipa.read(APP + "PiliNative")
        if not args.original:
            framework = ipa.read(APP + "Frameworks/LiLiteViewers.framework/LiLiteViewers")
            assert ROUTE not in framework, "The player shortcut must not broadcast a global navigation reset"
    check_subscription(host)
    print(f"Native Home notification, pending-route cleanup, tab selection and single reset: {exercise_root(host)} cases passed")
