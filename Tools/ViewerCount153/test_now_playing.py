"""Exercise 1.0.53's media publication and audio route decisions from the IPA.

The app executes both policy functions and their mpv, AVPlayer and current-owner helpers.
Swift ownership, UIKit state, engine protocol properties and user defaults are fixtures.
"""
import argparse
from pathlib import Path
import struct
import sys
from zipfile import is_zipfile, ZipFile

from unicorn import Uc, UC_ARCH_ARM64, UC_HOOK_CODE, UC_MODE_ARM
from unicorn import arm64_const as arm

# Exercise the same behavioral contract against this release's executable.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ViewerCount152.test_now_playing import cases, expected


BASE = 0x100000000
PUBLISH = 0x101321374
ROUTE = 0x1013947B0
OWNER, ENGINE, WITNESS, SESSION, PIP, AUDIO, CANARY, STUB = range(0x50000000, 0x50008000, 0x1000)
STACK = 0x60010000
X = [getattr(arm, f"UC_ARM64_REG_X{i}") for i in range(31)]


class MediaPolicy:
    def __init__(self, binary):
        self.cpu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        self.pages = set()
        for code in (PUBLISH, 0x101321A48, ROUTE, 0x101328A6C, 0x1010FCF9C, 0x1010FD024, 0x1013A94CC):
            page = code & ~4095
            self.map(page)
            self.cpu.mem_write(page, binary[page - BASE:page - BASE + 4096])
        for page in (OWNER, ENGINE, WITNESS, SESSION, PIP, AUDIO, CANARY, STUB, STACK - 4096, STACK):
            self.map(page)
        ready = (1 << 64) - 1
        for address, value in {
            # Lazy class state and stored-property offsets supplied by the Swift runtime.
            0x10380DC88: ready, 0x10380DA08: 0x28, 0x103810A18: ready,
            0x103B0D550: SESSION, 0x1038109C8: 0x18, 0x1038109D0: 0x20,
            0x103811440: ready, 0x103811450: ready,
            0x103811448: STUB + 0x800, 0x103811458: STUB + 0x900,
            0x103B0D388: 0x38, 0x103800458: 0x40,
            0x103800260: 0x5C, 0x103800240: 0x58, 0x103800258: 0x5B,
            0x103728020: CANARY, 0x1037885C0: AUDIO, 0x103788630: STUB + 0x300,
            0x103788440: STUB + 0x400, OWNER + 0x18: WITNESS,
            WITNESS + 0xA8: STUB, WITNESS + 0x10: STUB + 4, WITNESS + 0x48: STUB + 8,
        }.items():
            self.word(address, value)
        self.sinks = {0x101321420: "publish", 0x1013219C0: "clear", 0x101321960: "unchanged",
                      0x10139483C: "route", 0x101394A18: "idle"}
        self.runtime = {
            # ARC, protocol metadata, class data, shared user defaults.
            0x102B3788C, 0x102B376D0, 0x102B37838, 0x102B378BC, 0x102B37B80,
            0x102B36AD0, 0x102B36BC0, 0x102B545C0, 0x102B36B0C, 0x102B36B24,
            # Current owner/engine, audio activity, external state and preferences.
            0x102B37C7C, 0x102B37BEC, 0x1013964E4, 0x102B53D20, 0x1011008A8,
            0x102B375A4, 0x102B375C8, 0x102B45A40, 0x102B3CCA0,
            0x102B49500, 0x102B3B300, 0x102B335E4, 0x102B3B2C0, STUB, STUB + 4, STUB + 8,
        }
        for address in self.runtime:
            self.map(address)
        self.cpu.hook_add(UC_HOOK_CODE, self.dispatch)

    def map(self, address):
        page = address & ~4095
        if page not in self.pages:
            self.cpu.mem_map(page, 4096)
            self.pages.add(page)

    def word(self, address, value):
        self.map(address)
        self.cpu.mem_write(address, struct.pack("<Q", value))

    def dispatch(self, cpu, address, size, user_data):
        case = self.case
        x0 = cpu.reg_read(X[0])
        if address in self.sinks:
            self.result = self.sinks[address]
            if self.result == "route":
                assert x0 == AUDIO, "The audio session receiver must survive the engine lookup"
                self.result = cpu.reg_read(X[19])
            cpu.emu_stop()
            return
        if address not in self.runtime:
            return
        if address == 0x102B37BEC:
            assert x0 == OWNER + 0x10
        if address == 0x1011008A8:
            assert x0 == 0, "First-use MPV metadata requires a complete request"
        if address in (0x102B375A4, 0x102B375C8):
            assert x0 == ENGINE
            cls = STUB + 0x500 if address == 0x102B375A4 else STUB + 0x300
            assert cpu.reg_read(X[1]) == cls
        if address == 0x102B335E4:
            raw = struct.pack("<QQ", x0, cpu.reg_read(X[1]))
            assert raw[:15] == b"play.background"
        if address == STUB + 8:
            cpu.reg_write(arm.UC_ARM64_REG_S0, 0x3F800000 if case.playing else 0)
        values = {
            0x102B37C7C: OWNER if case.current else 0, 0x102B37BEC: ENGINE if case.has_engine else 0,
            0x1013964E4: int(case.activity), 0x102B53D20: AUDIO,
            0x1011008A8: STUB + 0x500, 0x102B375A4: ENGINE if case.engine == "mpv" else 0,
            0x102B375C8: ENGINE if case.engine == "av" else 0, 0x102B45A40: int(case.external),
            0x102B3CCA0: int(case.managed or case.pip > 0),
            0x102B49500: 0 if case.override == 2 else STUB + 0x600,
            0x102B3B300: case.override, 0x102B335E4: STUB + 0x700, 0x102B3B2C0: int(case.preference),
            STUB: int(case.external), STUB + 4: int(case.item),
        }
        if address in values:
            cpu.reg_write(X[0], values[address])
        cpu.reg_write(arm.UC_ARM64_REG_PC, cpu.reg_read(X[30]))

    def run(self, function, case):
        self.case = case
        self.result = None
        self.cpu.reg_write(arm.UC_ARM64_REG_SP, STACK)
        self.cpu.reg_write(X[0], int(case.force) if function == ROUTE else 0xDCBA)
        self.cpu.reg_write(X[20], OWNER if function == PUBLISH else SESSION)
        self.cpu.reg_write(X[25], 0xABCD)
        self.cpu.reg_write(X[26], 0xEF01)
        self.word(SESSION + 0x18, int(case.background))
        self.word(SESSION + 0x20, int(case.pending))
        self.word(OWNER + 0x20, int(case.video))
        self.word(OWNER + 0x28, int(case.controls))
        self.word(ENGINE + 0x38, case.override)
        self.word(ENGINE + 0x40, 0 if case.pip < 0 else PIP)
        for state, offset in enumerate((0x5C, 0x58, 0x5B), 1):
            self.cpu.mem_write(PIP + offset, bytes([case.pip == state]))
        self.cpu.emu_start(function, 0, count=450)
        assert self.result is not None, f"Missing decision at {self.cpu.reg_read(arm.UC_ARM64_REG_PC):#x}"
        return self.result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--original", action="store_true")
    args = parser.parse_args()
    if is_zipfile(args.source):
        with ZipFile(args.source) as ipa:
            binary = ipa.read("Payload/PiliNative.app/PiliNative")
    else:
        binary = args.source.read_bytes()
    policy = MediaPolicy(binary)
    count = 0
    for scenario in cases():
        actual = tuple(policy.run(function, scenario) for function in (PUBLISH, ROUTE))
        assert actual == expected(scenario, not args.original), (scenario, actual, expected(scenario, not args.original))
        count += 1
    print(f"Verified Now Playing and audio routing in {count} scenarios, including background idle handling")
