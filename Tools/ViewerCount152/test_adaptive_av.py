"""Verify AV input, menu actions and ownership at two ASLR slides."""
import argparse
import struct
from pathlib import Path
from zipfile import ZipFile
from typing import NamedTuple

from unicorn import Uc, UC_ARCH_ARM64, UC_HOOK_CODE, UC_MODE_ARM
from unicorn import arm64_const as arm

from adaptive_av import AV_ADAPTIVE, AV_ENTRY, AV_SYMBOLS
from detail import SYMBOLS
from home_button import HOME_SYMBOLS
from test_home_button import commands, exports, u32

BASE = 0x100000000
HEAP = 0x700000000
OWNER, CTX, NSURL, MASTER, MENU, META, WITNESS, OUTPUT, RETURN, CALLBACK = [
    HEAP + 0x1000 * n for n in range(1, 11)]
SP, FP = HEAP + 0x1e000, HEAP + 0x1f000
X = [getattr(arm, f"UC_ARM64_REG_X{i}") for i in range(31)]
PREFIX = "Payload/PiliNative.app/"


class AVSites(NamedTuple):
    av_url: int
    manual_entry: int
    compact_mode: int
    more_mode: int
    more_choices: int
    more_selection: int
    more_name: int
    more_title: int
    more_tap: int
    audio_row: int
    compact_body: int
    saved_model: int
    saved_manual: int
    manual_flag: int = 0xb7
    result_buffer: int = 0x208
    model_offset: int = 0xb20


BUILD77 = AVSites(
    av_url=0x11649bc,
    manual_entry=0x116076c,
    compact_mode=0x112dacc,
    more_mode=0xe7ca8c,
    more_choices=0xe7cde0,
    more_selection=0xe7cb50,
    more_name=0xe7cb58,
    more_title=0xe7ccc8,
    more_tap=0xe7c788,
    audio_row=0x100e848cc,
    compact_body=0x112dd10,
    saved_model=0x11602f8,
    saved_manual=0x1160308,
)


class Machine:
    def __init__(self, host, slide, sites):
        self.sites = sites
        self.slide = slide
        self.vm = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        self.vm.mem_map(BASE + slide, (len(host) + 4095) & -4096)
        self.vm.mem_write(BASE + slide, host)
        self.vm.mem_map(HEAP, 0x20000)
        self.calls = {}
        self.vm.hook_add(UC_HOOK_CODE, self.trap)
        self.av, self.body, self.manual, self.more = (CALLBACK + i * 16 for i in range(4))
        for key, callback in [("AVMaster", self.av), ("QualityMenu", self.body),
                              ("ManualQuality", self.manual), ("MoreQuality", self.more)]:
            self.put(AV_SYMBOLS[f"LiLite152{key}GOT"] + slide, callback)

    def trap(self, _vm, pc, _size, _ctx):
        action = self.calls.get(pc)
        if action:
            action()
            self.vm.reg_write(arm.UC_ARM64_REG_PC, self.getx(30))

    def put(self, address, value):
        self.vm.mem_write(address, struct.pack("<Q", value & ((1 << 64) - 1)))

    def get(self, address):
        return struct.unpack("<Q", self.vm.mem_read(address, 8))[0]

    def setx(self, n, value):
        self.vm.reg_write(X[n], value & ((1 << 64) - 1))

    def getx(self, n):
        return self.vm.reg_read(X[n])

    def execute(self, start, end):
        self.vm.reg_write(arm.UC_ARM64_REG_SP, SP)
        self.setx(29, FP)
        self.setx(30, RETURN)
        self.vm.emu_start(start, end, count=140)
        assert self.vm.reg_read(arm.UC_ARM64_REG_PC) == end
        assert self.vm.reg_read(arm.UC_ARM64_REG_SP) == SP

    def site(self, offset):
        start = BASE + offset + self.slide
        self.execute(start, start + 4)

    def hook(self, offset, action):
        self.calls[offset + self.slide] = action

    def test(self):
        self.put(CTX + self.sites.model_offset, OWNER)
        self.setx(22, CTX)
        for selected in [NSURL, MASTER]:
            def av():
                assert (self.getx(0), self.getx(1)) == (OWNER, NSURL)
                self.setx(0, selected)
            self.calls[self.av] = av
            self.setx(0, NSURL)
            self.site(self.sites.av_url)
            assert self.getx(20) == selected

        flags = []
        self.calls[self.manual] = lambda: flags.append((self.getx(0), self.getx(1)))
        for manual in [0, 1]:
            flags.clear()
            self.vm.mem_write(CTX + self.sites.manual_flag, bytes([manual]))
            self.site(self.sites.manual_entry)
            assert self.getx(0) == CTX + self.sites.result_buffer
            assert flags == ([(OWNER, 0)] if manual else [])

        # When opting in or explicitly locking the current QN, the stock setter
        # creates its normal task even if that QN was already selected.
        for quality in [16, 32, 64, 80]:
            for tagged, manual in [(quality, 1), (-quality, 0), (quality | 0x40000000, 1)]:
                for where in [self.sites.compact_mode, self.sites.more_mode]:
                    self.setx(0, tagged)
                    self.site(where)
                    assert (self.getx(0), self.getx(2)) == (quality, manual)
        chosen = []
        self.hook(AV_SYMBOLS["LiLite152StockQualitySetter"], lambda: chosen.append(
            (self.get(self.getx(0)), self.getx(3), self.getx(4))))
        self.setx(0, OWNER); self.setx(1, 72); self.setx(2, -32)
        self.execute(AV_ENTRY + self.slide + 0x80, RETURN)
        assert chosen == [((1 << 64) - 32, 72, OWNER)]

        for eligible in [False, True]:
            calls = []
            def more():
                calls.append((self.getx(0), self.getx(1), self.getx(2)))
                self.setx(0, int(eligible))
            self.calls[self.more] = more
            self.put(FP - 0x58, MENU)
            self.setx(19, AV_SYMBOLS["LiLite152MoreVideoRow"] + self.slide)
            self.setx(28, OWNER)
            self.site(self.sites.more_choices)
            assert calls == [(OWNER, 0, FP - 0x58)] and self.getx(23) == MENU
            calls.clear()
            self.setx(19, self.sites.audio_row + self.slide)  # separate native audio row
            self.site(self.sites.more_choices)
            assert not calls
            for q in [-64, 64]:
                self.put(SP, 64); self.setx(20, q); self.setx(21, OWNER)
                self.site(self.sites.more_selection)
                assert (self.getx(21) == self.getx(20)) == (eligible if q < 0 else not eligible)
            self.setx(0, -64)
            self.site(self.sites.more_name)
            assert self.getx(0).to_bytes(8, "little")[:6].decode() == "自动"
            assert self.getx(1) == 0xe600000000000000

            def title():
                assert self.getx(0) == OWNER and self.getx(1) == 2
                self.put(self.getx(2), 173)
                self.put(self.getx(2) + 8, 174)
                self.setx(0, int(eligible))

            def native_name():
                assert self.getx(0) == 64
                self.setx(0, 273)
                self.setx(1, 274)

            self.calls[self.more] = title
            self.hook(AV_SYMBOLS["LiLite152QualityName"], native_name)
            self.setx(20, OWNER)
            self.setx(0, 64)
            self.site(self.sites.more_title)
            assert (self.getx(0), self.getx(1)) == ((173, 174) if eligible else (273, 274))

        for q in [-32, 32]:
            flags.clear()
            self.setx(24, OWNER); self.setx(21, q); self.setx(8, 32)
            self.site(self.sites.more_tap)
            assert flags == ([(OWNER, 1)] if q < 0 else [])
            assert bool(self.vm.reg_read(arm.UC_ARM64_REG_NZCV) & (1 << 30)) == (q == 32)

        for panel in [False, True]:
            self.put(MENU, 73); self.put(MENU + 8, OWNER)
            self.put(META - 8, META + 0x100); self.put(META + 0x140, 93)
            self.setx(8, OUTPUT); self.setx(20, MENU)
            self.hook(SYMBOLS["_LiLite150ResolveType"], lambda: self.setx(0, META))
            def native():
                if not panel: assert (self.getx(0), self.getx(1)) == (73, OWNER)
                assert self.getx(20) == MENU
                self.put(self.getx(8), MENU + 120)
            label = "Panel" if panel else "Quality"
            self.hook(AV_SYMBOLS[f"LiLite152Stock{label}Body"], native)
            self.hook(AV_SYMBOLS[f"LiLite152Stock{label}Witness"], lambda: self.setx(0, WITNESS))
            def erase():
                assert (self.get(self.getx(0)), self.getx(1), self.getx(2)) == (MENU + 120, META, WITNESS)
                self.setx(0, MENU + 160)
            self.hook(HOME_SYMBOLS["LiLite152EraseView"], erase)
            def render():
                assert (self.get(self.getx(0)), self.getx(1), self.getx(2),
                        self.getx(3), self.getx(4), self.getx(5)) == (
                            MENU + 160, OWNER, 73, AV_ENTRY + self.slide + 0x80, OUTPUT, int(panel))
                self.put(OUTPUT, MENU + 170)
            self.calls[self.body] = render
            self.put(OUTPUT, 0)
            entry = AV_ENTRY + 0x180 if panel else BASE + self.sites.compact_body
            self.execute(entry + self.slide, RETURN)
            assert self.get(OUTPUT) == MENU + 170


def verify(host, framework=None, original=False, sites=BUILD77):
    for offset, before, after in AV_ADAPTIVE:
        assert host[offset:offset + 4].hex() == (before if original else after), hex(offset)
    # The saved user action still uses changeQuality's common, actor-isolated continuation.
    assert u32(host, sites.saved_model) == (0xf90002d4 | ((sites.model_offset // 8) << 10))  # PlayerModel saved in async frame
    # strb w2, [x22, #manualVideo]
    assert u32(host, sites.saved_manual) == (0x390002c2 | (sites.manual_flag << 10))
    if original: return
    if framework:
        trie, size = next(struct.unpack_from("<II", framework, p + 8) for cmd, p in commands(framework)
                          if cmd == 0x80000033)
        from adaptive_av import AV_EXPORTS
        for symbol in AV_EXPORTS:
            assert exports(framework[trie:trie + size], symbol.rstrip(b"\0"))
    for slide in [0, 0x3400000]:
        Machine(host, slide, sites).test()


def main(sites=BUILD77, native_flow_check=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ipa", type=Path)
    parser.add_argument("--original", action="store_true")
    args = parser.parse_args()
    with ZipFile(args.ipa) as z:
        host = z.read(PREFIX + "PiliNative")
        framework = None if args.original else z.read(PREFIX + "Frameworks/LiLiteViewers.framework/LiLiteViewers")
    if native_flow_check:
        native_flow_check(host)
    verify(host, framework, args.original, sites)
    print("AV URL ownership, native video-only More menu, manual mode and SwiftUI player menus passed")


if __name__ == "__main__":
    main()
