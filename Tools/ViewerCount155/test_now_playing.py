"""Exercise 1.0.55's media publication and audio route decisions from the IPA.

The app executes both policy functions and their mpv, AVPlayer and current-owner helpers.
Swift ownership, UIKit state, engine protocol properties and user defaults are fixtures.
"""
import argparse
from dataclasses import replace
from itertools import chain
from pathlib import Path
import struct
import sys
from zipfile import is_zipfile, ZipFile

from unicorn import Uc, UC_ARCH_ARM64, UC_HOOK_CODE, UC_MODE_ARM
from unicorn import arm64_const as arm

# Exercise the same behavioral contract against this release's executable.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ViewerCount152.test_now_playing import Case, cases, expected as previous_expected
from now_playing import MEDIA_ENTRY


BASE = 0x100000000
PUBLISH = 0x10135eaf8
ROUTE = 0x1013D1C04
OWNER, ENGINE, WITNESS, SESSION, PIP, AUDIO, CANARY, STUB = range(0x50000000, 0x50008000, 0x1000)
STACK = 0x60010000
X = [getattr(arm, f"UC_ARM64_REG_X{i}") for i in range(31)]


class MediaPolicy:
    def __init__(self, binary):
        self.cpu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        self.pages = set()
        for code in (PUBLISH, PUBLISH + 0x600, MEDIA_ENTRY, 0x1013D2634, ROUTE, 0x1013662DC, 0x1011314B8, 0x1013E7000):
            page = code & ~4095
            self.map(page)
            self.cpu.mem_write(page, binary[page - BASE:page - BASE + 4096])
        for page in (OWNER, ENGINE, WITNESS, SESSION, PIP, AUDIO, CANARY, STUB, STACK - 4096, STACK):
            self.map(page)
        ready = (1 << 64) - 1
        for address, value in {
            # Lazy class state and stored-property offsets supplied by the Swift runtime.
            0x103880230: 0x30, OWNER + 0x30: STUB + 0x100,  # Last published metadata dictionary
            0x10379A8D8: STUB + 0x200, 0x10379A8E0: STUB + 0x280,  # Audio categories
            0x1038804D8: ready, 0x103880258: 0x28, 0x1038831c0: ready,
            0x103B826C8: SESSION, 0x103883170: 0x18, 0x103883178: 0x20,
            0x103883BE8: ready, 0x103883BF8: ready,
            0x103883BF0: STUB + 0x800, 0x103883C00: STUB + 0x900,
            0x103B824E0: 0x38, 0x103872AE8: 0x40,
            0x103872850: 0x5C, 0x103872830: 0x58, 0x103872848: 0x5B,
            0x103797D48: CANARY, 0x1037F9680: AUDIO, 0x1037F96F0: STUB + 0x300,
            0x1037F9500: STUB + 0x400, OWNER + 0x18: WITNESS,
            WITNESS + 0xA8: STUB, WITNESS + 0x10: STUB + 4, WITNESS + 0x48: STUB + 8,
        }.items():
            self.word(address, value)
        self.sinks = {0x10135EBD0: "publish", 0x10135f1b4: "clear", 0x10135f190: "unchanged",
                      0x1013D1D88: "route", 0x1013D1F64: "idle"}
        self.runtime = {
            # ARC, protocol metadata, class data, shared user defaults.
            0x102B8E478, 0x102B8E46C, 0x102B8E070, 0x102B8D848, 0x102B8D758,
            0x102B8E454, 0x102B8E298, 0x102B8E400, 0x102B8E484, 0x102B8E754,
            0x102B8D68C, 0x102B8D77C, 0x102BAB3E0, 0x102B8D6C8, 0x102B8D6E0,
            # Current owner/engine, audio activity, external state and preferences.
            0x102B8E850, 0x102B8E7C0, 0x1013D4064, 0x102BAAB20, 0x101135E7C,
            0x102B8E16C, 0x102B8E190, 0x102B9C700, 0x102B938E0,
            0x102BA0220, 0x102B91F20, 0x102B8A170, 0x102B91EE0, STUB, STUB + 4, STUB + 8,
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
                self.result = cpu.reg_read(X[20])
            cpu.emu_stop()
            return
        if address not in self.runtime:
            return
        if address == 0x102B8E7C0:
            assert x0 == OWNER + 0x10
        if address == 0x101135E7C:
            assert x0 == 0, "First-use MPV metadata requires a complete request"
        if address in (0x102B8E16C, 0x102B8E190):
            assert x0 == ENGINE
            cls = STUB + 0x500 if address == 0x102B8E16C else STUB + 0x300
            assert cpu.reg_read(X[1]) == cls
        if address == 0x102B8A170:
            raw = struct.pack("<QQ", x0, cpu.reg_read(X[1]))
            assert raw[:15] == b"play.background"
        if address == STUB + 8:
            cpu.reg_write(arm.UC_ARM64_REG_S0, 0x3F800000 if case.playing else 0)
        values = {
            0x102B8E850: OWNER if case.current else 0, 0x102B8E7C0: ENGINE if case.has_engine else 0,
            0x1013D4064: int(case.activity), 0x102BAAB20: AUDIO,
            0x101135E7C: STUB + 0x500, 0x102B8E16C: ENGINE if case.engine == "mpv" else 0,
            0x102B8E190: ENGINE if case.engine == "av" else 0, 0x102B9C700: int(case.external),
            0x102B938E0: int(case.managed or case.pip > 0),
            0x102BA0220: 0 if case.override == 2 else STUB + 0x600,
            0x102B91F20: case.override, 0x102B8A170: STUB + 0x700, 0x102B91EE0: int(case.preference),
            STUB: int(case.external), STUB + 4: int(case.item),
        }
        if address in values:
            cpu.reg_write(X[0], values[address])
        cpu.reg_write(arm.UC_ARM64_REG_PC, cpu.reg_read(X[30]))

    def run(self, function, case, cached=False):
        self.case = case
        self.word(STUB + 0x110, int(cached))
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
    scenarios = ((case, False) for case in cases())
    cached_cases = ((replace(Case(engine=kind, background=background), playing=False), True)
                    for kind in ("mpv", "av") for background in (False, True))
    for scenario, cached in chain(scenarios, cached_cases):
        actual = tuple(policy.run(function, scenario, cached) for function in (PUBLISH, ROUTE))
        publish, route = previous_expected(scenario, not args.original)
        # Build 80 retains eligible paused metadata only when it has something to publish.
        if (publish == "publish" and scenario.video and not scenario.external
                and not scenario.playing and not cached):
            publish = "clear"
        # Upstream has a separate audio-only session category for a non-video owner.
        if (route != "idle" and not scenario.video and scenario.current and scenario.controls
                and scenario.has_engine and scenario.item):
            route = 1
        assert actual == (publish, route), (scenario, cached, actual, (publish, route))
        count += 1
    print(f"Verified Now Playing and audio routing in {count} scenarios, including background idle handling")
