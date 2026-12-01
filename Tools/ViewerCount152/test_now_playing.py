"""Exercise 1.0.52's media publication and audio route decisions from the IPA.

The app executes both policy functions and their mpv, AVPlayer and current-owner helpers.
Swift ownership, UIKit state, engine protocol properties and user defaults are fixtures.
"""
import argparse
from dataclasses import dataclass, replace
from itertools import product
from pathlib import Path
import struct
from zipfile import is_zipfile, ZipFile

from unicorn import Uc, UC_ARCH_ARM64, UC_HOOK_CODE, UC_MODE_ARM
from unicorn import arm64_const as arm


BASE = 0x100000000
PUBLISH = 0x1012C1734
ROUTE = 0x101333584
OWNER, ENGINE, WITNESS, SESSION, PIP, AUDIO, CANARY, STUB = range(0x50000000, 0x50008000, 0x1000)
STACK = 0x60010000
X = [getattr(arm, f"UC_ARM64_REG_X{i}") for i in range(31)]


@dataclass(frozen=True)
class Case:
    engine: str = "mpv"
    background: bool = False
    preference: bool = True
    override: int = 2  # nil, read play.background
    pip: int = 0
    controls: bool = True
    current: bool = True
    has_engine: bool = True
    video: bool = True
    item: bool = True
    playing: bool = True
    external: bool = False
    managed: bool = False
    pending: bool = False
    activity: bool = True
    force: bool = False


def expected(case, private):
    enabled = case.preference if case.override == 2 else bool(case.override)
    allowed = enabled and case.pip <= 0 and (
        case.engine == "mpv" or (case.engine == "av" and not case.external and not case.managed)
    )
    foreground_mpv = private and not case.background and case.engine == "mpv"
    owner = case.controls and case.current and case.has_engine
    eligible = allowed and (case.background or foreground_mpv)
    if not owner:
        publish = "unchanged"
    elif not case.video or case.external or (eligible and (not case.pending or foreground_mpv)):
        publish = "publish"
    else:
        publish = "clear"
    if case.background and not case.force and not case.activity:
        route = "idle"
    elif owner and case.video and case.item and case.playing and not case.pending and eligible:
        route = 1
    else:
        route = 3
    return publish, route


class MediaPolicy:
    def __init__(self, binary):
        self.cpu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        self.pages = set()
        for code in (PUBLISH, 0x1012C1E08, ROUTE, 0x1012C8E2C, 0x1010A2EC4, 0x10134828C):
            page = code & ~4095
            self.map(page)
            self.cpu.mem_write(page, binary[page - BASE:page - BASE + 4096])
        for page in (OWNER, ENGINE, WITNESS, SESSION, PIP, AUDIO, CANARY, STUB, STACK - 4096, STACK):
            self.map(page)
        ready = (1 << 64) - 1
        for address, value in {
            # Lazy class state and stored-property offsets supplied by the Swift runtime.
            0x103755660: ready, 0x1037553E0: 0x28, 0x103758350: ready,
            0x103A4FCC0: SESSION, 0x103758300: 0x18, 0x103758308: 0x20,
            0x103758D78: ready, 0x103758D88: ready,
            0x103758D80: STUB + 0x800, 0x103758D90: STUB + 0x900,
            0x103A4FAF8: 0x38, 0x1037480E8: 0x40,
            0x103747EF0: 0x5C, 0x103747ED0: 0x58, 0x103747EE8: 0x5B,
            0x103673680: CANARY, 0x1036D2F60: AUDIO, 0x1036D2FD8: STUB + 0x300,
            0x1036D2DD0: STUB + 0x400, OWNER + 0x18: WITNESS,
            WITNESS + 0xA8: STUB, WITNESS + 0x10: STUB + 4, WITNESS + 0x48: STUB + 8,
        }.items():
            self.word(address, value)
        self.sinks = {0x1012C17E0: "publish", 0x1012C1D80: "clear", 0x1012C1D20: "unchanged",
                      0x101333610: "route", 0x1013337EC: "idle"}
        self.runtime = {
            # ARC, protocol metadata, class data, shared user defaults.
            0x102AA88F4, 0x102AA8738, 0x102AA88A0, 0x102AA8924, 0x102AA8BE8,
            0x102AA7B50, 0x102AA7C40, 0x102AC5000, 0x102AA7B8C, 0x102AA7BA4,
            # Current owner/engine, audio activity, external state and preferences.
            0x102AA8CE4, 0x102AA8C54, 0x1013352B8, 0x102AC47A0, 0x1010A67D0,
            0x102AA8624, 0x102AA863C, 0x102AB68C0, 0x102AADC00,
            0x102ABA300, 0x102AAC2C0, 0x102AA4748, 0x102AAC280, STUB, STUB + 4, STUB + 8,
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
        if address == 0x102AA8C54:
            assert x0 == OWNER + 0x10
        if address == 0x1010A67D0:
            assert x0 == 0, "First-use MPV metadata requires a complete request"
        if address in (0x102AA8624, 0x102AA863C):
            assert x0 == ENGINE
            cls = STUB + 0x500 if address == 0x102AA8624 else STUB + 0x300
            assert cpu.reg_read(X[1]) == cls
        if address == 0x102AA4748:
            raw = struct.pack("<QQ", x0, cpu.reg_read(X[1]))
            assert raw[:15] == b"play.background"
        if address == STUB + 8:
            cpu.reg_write(arm.UC_ARM64_REG_S0, 0x3F800000 if case.playing else 0)
        values = {
            0x102AA8CE4: OWNER if case.current else 0, 0x102AA8C54: ENGINE if case.has_engine else 0,
            0x1013352B8: int(case.activity), 0x102AC47A0: AUDIO,
            0x1010A67D0: STUB + 0x500, 0x102AA8624: ENGINE if case.engine == "mpv" else 0,
            0x102AA863C: ENGINE if case.engine == "av" else 0, 0x102AB68C0: int(case.external),
            0x102AADC00: int(case.managed or case.pip > 0),
            0x102ABA300: 0 if case.override == 2 else STUB + 0x600,
            0x102AAC2C0: case.override, 0x102AA4748: STUB + 0x700, 0x102AAC280: int(case.preference),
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


def cases():
    for kind, background, preference, override, pip, pending in product(
        ("mpv", "av", "other"), (False, True), (False, True), (0, 1, 2), (-1, 0, 1, 2, 3), (False, True)
    ):
        case = Case(engine=kind, background=background, preference=preference, override=override, pip=pip, pending=pending)
        yield case
        yield replace(case, video=False)
    for kind, background in product(("av", "mpv"), (False, True)):
        case = Case(engine=kind, background=background)
        for prop in ("controls", "current", "has_engine", "item", "playing"):
            yield replace(case, **{prop: False})
        yield replace(case, external=True)
        yield replace(case, activity=False)
        yield replace(case, activity=False, force=True)
        yield replace(case, managed=True)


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
    print(f"Verified Now Playing and audio routing in {count} scenarios, including 1.0.52 background idle handling")
