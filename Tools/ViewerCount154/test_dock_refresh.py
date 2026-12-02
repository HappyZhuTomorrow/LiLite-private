"""Replay build 79's refresh hold on the compiled host with a UIKit tab-controller fixture."""

import argparse
from pathlib import Path
import struct
from zipfile import ZipFile, is_zipfile

from unicorn import Uc, UC_ARCH_ARM64, UC_HOOK_CODE, UC_MODE_ARM
from unicorn import arm64_const as arm


BASE = 0x100000000
HEAP = 0x200000000
CONTROL, TABS, HOLD_A, HOLD_B, TASK, BRIDGE, BOX, CALLBACK, ENDED, STOP, STACK = (
    HEAP + 0x1000 * n for n in range(11)
)
X = [getattr(arm, f"UC_ARM64_REG_X{n}") for n in range(31)]
NEVER, ON_SCROLL_DOWN = 1, 2


class RefreshTrace:
    def __init__(self, image):
        self.cpu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        self.cpu.mem_map(BASE, (max(len(image), 0x3B40990) + 4095) & ~4095)
        self.cpu.mem_write(BASE, image)
        self.cpu.mem_map(HEAP, 0xC000)
        self.write(BASE + 0x3B40988, 0x28)  # SystemRefreshBridge.ended
        self.write(BRIDGE + 0x28, ENDED)
        self.write(TASK + 0x78, BRIDGE)
        self.cpu.hook_add(UC_HOOK_CODE, self.service)
        self.writes = []
        self.events = []

    def write(self, address, value):
        self.cpu.mem_write(address, struct.pack("<Q", value))

    def read(self, address):
        return struct.unpack("<Q", self.cpu.mem_read(address, 8))[0]

    def service(self, cpu, address, _, __):
        offset = address - BASE
        get = lambda n: cpu.reg_read(X[n])
        result = None
        if offset == 0x2AC2B68:  # __isPlatformVersionAtLeast
            assert [get(i) for i in range(4)] == [2, 26, 0, 0]
            result = int(self.os >= 26)
        elif offset in (0x2B5B574, 0x2B5B544):  # weakInit / weakAssign
            self.write(get(0), get(1))
        elif offset == 0x2B5B580:  # weakLoadStrong
            result = self.read(get(0))
        elif offset == 0x2B5B568:
            self.write(get(0), 0)
        elif offset in (0x2B5A5A8, 0x2B5A5D8, 0x2B5A5C0):
            result = get({0x2B5A5A8: 22, 0x2B5A5D8: 26, 0x2B5A5C0: 24}[offset])
        elif offset == 0x2B6C9E0:  # nextResponder
            result = 0
        elif offset == 0x2B79240:  # tabBarController
            result = TABS
        elif offset == 0x2B792A0:  # tabBarMinimizeBehavior
            assert get(0) == TABS
            result = self.mode
        elif offset == 0x2B76A80:  # setTabBarMinimizeBehavior:
            assert get(0) == TABS
            self.mode = get(2)
            self.writes.append(self.mode)
        elif offset in (0x2B54AC4, 0x2B54AD0):  # SwiftUI onScrollDown / never
            self.mode = ON_SCROLL_DOWN if offset == 0x2B54AC4 else NEVER
        elif offset == 0x2B630C0:  # UIRefreshControl.endRefreshing()
            assert get(0) == CONTROL
            self.events.append("ended")
        elif address == ENDED:
            self.events.append("completion")
        elif offset == 0x9477E0:
            # The actual delayed closure captures the original enum and a weak controller.
            self.pending = (get(19), get(23))
            cpu.emu_stop()
            return
        elif offset not in {
            0x2B5A458, 0x2B5AF50, 0x2B5A548, 0x2B5A4E8, 0x2B5A4D0, 0x2B5A4DC,
            0x2B5A4C4, 0x2B5A4B8, 0x2B5AEF0, 0x2B5AE30, 0x2B5A4A0, 0x2B5B340, 0x2B5B22C,
        }:
            return
        if result is not None:
            cpu.reg_write(X[0], result)
        cpu.reg_write(arm.UC_ARM64_REG_PC, get(30))

    def run(self, start, end):
        self.cpu.reg_write(arm.UC_ARM64_REG_SP, STACK)
        self.cpu.reg_write(X[30], STOP)
        self.cpu.emu_start(BASE + start, end, count=300)
        actual = self.cpu.reg_read(arm.UC_ARM64_REG_PC)
        assert actual in (end, BASE + 0x9477E0), hex(actual)

    def shell_policy(self, mode):
        # Execute the host's SwiftUI mode selection with its resolved input.
        # Accessibility and the layout settings are external to the refresh bridge.
        self.cpu.reg_write(X[24], int(mode == ON_SCROLL_DOWN))
        self.run(0x1542920, BASE + 0x1542930)
        assert self.mode == mode

    def begin(self, allocation):
        self.cpu.reg_write(X[0], CONTROL)
        self.cpu.reg_write(X[20], allocation)
        self.run(0x947654, STOP)
        return self.cpu.reg_read(X[0])

    def end(self, hold):
        self.write(TASK + 0x68, hold)
        self.cpu.reg_write(X[0], CONTROL)
        self.cpu.reg_write(X[22], TASK)
        self.events.clear()
        self.pending = None
        self.run(0x946F78, BASE + 0x946FB8)
        assert self.events == ["ended", "completion"]
        return self.pending

    def fire(self, capture):
        if capture is None:
            return
        mode, tabs = capture
        self.write(BOX + 0x10, tabs)
        self.write(CALLBACK + 0x10, mode)
        self.write(CALLBACK + 0x18, BOX)
        self.cpu.reg_write(X[20], CALLBACK)
        self.run(0x947DAC, STOP)


def verify(image, original):
    trace = RefreshTrace(image)
    assert struct.unpack_from("<d", image, 0x2C86368)[0] == 0.8
    for version in (17, 18, 26, 27):
        trace.os = version
        saves = original and version >= 26
        for initial in (ON_SCROLL_DOWN, NEVER):
            trace.mode = initial
            # A completed refresh can be pulled again before its delayed callback fires.
            for reversed_order in (False, True):
                first = trace.end(trace.begin(HOLD_A))
                second = trace.end(trace.begin(HOLD_B))
                for callback in ((second, first) if reversed_order else (first, second)):
                    trace.fire(callback)
                latest = NEVER if saves and not reversed_order else initial
                assert trace.mode == latest, ("repeated refresh left a stale policy", version,
                                              initial, reversed_order, trace.mode, latest)
                trace.mode = initial

            trace.writes.clear()
            hold = trace.begin(HOLD_A)
            after_first = trace.end(hold)
            trace.fire(after_first)
            assert trace.mode == initial
            assert bool(hold) == (after_first is not None) == saves
            assert trace.writes == ([NEVER, initial] if saves else [])

            # A new policy from the shell during the pending window wins. Classic
            # bars use the pre-26 path and receive no UIKit minimize-policy writes.
            pending = trace.end(trace.begin(HOLD_A))
            newest = NEVER if initial == ON_SCROLL_DOWN else ON_SCROLL_DOWN
            if version >= 26:
                trace.shell_policy(newest)
            else:
                trace.mode = newest
            trace.fire(pending)
            assert trace.mode == (initial if saves else newest)
    print("Verified refresh completion, repeated pulls in both restore orders, and intervening "
          "tab-policy changes for iOS 17/18/26/27 fixtures.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--original", action="store_true")
    args = parser.parse_args()
    if is_zipfile(args.image):
        with ZipFile(args.image) as ipa:
            binary = ipa.read("Payload/PiliNative.app/PiliNative")
    else:
        binary = args.image.read_bytes()
    verify(binary, args.original)
