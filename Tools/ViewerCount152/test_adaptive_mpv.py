"""Execute the host's four mpv call sites, checking their C/Swift ABI and lifecycle."""

import argparse
import hashlib
import struct
from pathlib import Path
from zipfile import ZipFile
from typing import NamedTuple

from unicorn import Uc, UC_ARCH_ARM64, UC_HOOK_CODE, UC_MODE_ARM
from unicorn import arm64_const as reg

from adaptive_mpv import MPV_PATCH, MPV_SYMBOLS

BASE = 0x100000000
TEST = 0x710000000
HANDLE, CORE, OWNER, EVENT, CAPTURE, REWRITE, POLL = (TEST + n * 0x100 for n in range(1, 8))
STACK = TEST + 0x6000
X = [getattr(reg, f"UC_ARM64_REG_X{i}") for i in range(31)]


class LoadABI(NamedTuple):
    core_register: int
    handle_load: int
    handle_instruction: str
    playlist_id_out: bool
    host_sha256: str
    audio_word0: int = 0xd0
    audio_word1: int = 0xc0


BUILD77 = LoadABI(22, 0x1096690, "da0e40f9", False,
                  "faf9c7caf23c52c9d6e2ebd79ff1d44b57940b56be2de07e8d83b4668db7dd56")


def run(image, slide, stock, abi=BUILD77):
    capture, load, poll, shutdown = (site for site, _, _ in MPV_PATCH)
    for site, before, after in MPV_PATCH:
        assert image[site:site + 4] == bytes.fromhex(before if stock else after)

    vm = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    vm.mem_map(BASE + slide, (len(image) + 4095) & -4096)
    vm.mem_write(BASE + slide, image)
    vm.mem_map(TEST, 0x8000)
    sym = {key: address + slide for key, address in MPV_SYMBOLS.items()}
    for name, target in (("Capture", CAPTURE), ("Load", REWRITE), ("Poll", POLL)):
        vm.mem_write(sym[f"LiLite152ABR{name}GOT"], struct.pack("<Q", target))
    callbacks = []
    original_args = [HANDLE, TEST + 0x800, TEST + 0x880, TEST + 0x900, TEST + 0x980, 1]
    id_pointer = TEST + 0xa00
    fp = TEST + 0x5000
    audio_words = (0x1122334455667788, 0x8877665544332211)
    if abi.playlist_id_out:
        # Build 78 attaches audio after loadfile has written the new playlist ID.
        original_args = [HANDLE, TEST + 0x800, TEST + 0x900, TEST + 0x980, 1, id_pointer]
    offset_bits = struct.unpack("<Q", struct.pack("<d", 17.25))[0]
    original_load = sym["LiLite152MPVLoad"]
    native_wait, destroy = sym["LiLite152MPVWait"], sym["LiLite152MPVDestroy"]
    get, set_property, free_node = (sym["LiLite152MPV" + name] for name in ("Get", "Set", "FreeNode"))

    def callback(machine, pc, _size, _data):
        callbacks.append(pc)
        args = [machine.reg_read(r) for r in X[:8]]
        assert machine.reg_read(reg.UC_ARM64_REG_SP) % 16 == 0
        result = 0
        if pc == CAPTURE:
            assert args[0] == OWNER
        elif pc in (REWRITE, original_load):
            assert args[:6] == original_args
            assert machine.reg_read(reg.UC_ARM64_REG_D0) == offset_bits
            if pc == REWRITE:
                assert args[6:] == [original_load, CORE]
                if abi.playlist_id_out:
                    sp = machine.reg_read(reg.UC_ARM64_REG_SP)
                    audio, = struct.unpack("<Q", machine.mem_read(sp, 8))
                    assert struct.unpack("<QQ", machine.mem_read(audio, 16)) == audio_words
            if abi.playlist_id_out:
                machine.mem_write(args[5], struct.pack("<q", 12345))
            result = 0xfffffffd
        elif pc == native_wait:
            assert args[0] == HANDLE and machine.reg_read(reg.UC_ARM64_REG_D0) == 0
            result = EVENT
        elif pc == POLL:
            assert tuple(args[:5]) in ((HANDLE, EVENT, get, set_property, free_node), (HANDLE, 0, 0, 0, 0))
        elif pc == destroy:
            assert args[0] == HANDLE
        else:
            raise AssertionError(hex(pc))
        for register in X[:18]:
            machine.reg_write(register, 0xfffe)
        machine.reg_write(X[0], result)
        machine.reg_write(reg.UC_ARM64_REG_PC, machine.reg_read(X[30]))

    for value in (CAPTURE, REWRITE, POLL, native_wait, original_load, destroy):
        vm.hook_add(UC_HOOK_CODE, callback, begin=value, end=value)

    def execute(site):
        callbacks.clear()
        vm.reg_write(reg.UC_ARM64_REG_SP, STACK)
        vm.emu_start(BASE + slide + site, BASE + slide + site + 4, count=100)
        assert vm.reg_read(reg.UC_ARM64_REG_PC) == BASE + slide + site + 4
        assert vm.reg_read(reg.UC_ARM64_REG_SP) == STACK

    # In startMPV, the method self has already been copied to x24. Its caller
    # is the native quality commit that just adopted the authorized catalog.
    assert struct.unpack_from("<I", image, capture - 28)[0] == 0xaa1403f8
    assert image[capture - 24:capture].hex() == "a49f32a9fa0306aaf90305aaa20f31a9a10310f8f50300aa"
    vm.reg_write(X[24], OWNER)
    execute(capture)
    assert callbacks == ([] if stock else [CAPTURE]) and vm.reg_read(X[0]) == 0

    # The load entry reads this live handle from MPVCore + 0x18.
    assert image[abi.handle_load:abi.handle_load + 4].hex() == abi.handle_instruction
    for register, value in zip(X[:6], original_args):
        vm.reg_write(register, value)
    if abi.playlist_id_out:
        vm.reg_write(X[29], fp)
        vm.mem_write(fp - abi.audio_word0, struct.pack("<Q", audio_words[0]))
        vm.mem_write(fp - abi.audio_word1, struct.pack("<Q", audio_words[1]))
    vm.reg_write(X[abi.core_register], CORE)
    vm.reg_write(reg.UC_ARM64_REG_D0, offset_bits)
    execute(load)
    assert callbacks == [original_load if stock else REWRITE]
    assert vm.reg_read(X[0]) == 0xfffffffd

    if abi.playlist_id_out:
        assert struct.unpack("<q", vm.mem_read(id_pointer, 8))[0] == 12345

    vm.reg_write(X[0], HANDLE)
    vm.reg_write(X[19], 0x5577)
    vm.reg_write(reg.UC_ARM64_REG_D0, 0)
    execute(poll)
    assert callbacks == ([native_wait] if stock else [native_wait, POLL])
    assert vm.reg_read(X[0]) == EVENT and vm.reg_read(X[19]) == 0x5577

    vm.reg_write(X[0], HANDLE)
    execute(shutdown)
    assert callbacks == ([destroy] if stock else [POLL, destroy])


def main(abi=BUILD77):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ipa", type=Path)
    parser.add_argument("--original", action="store_true")
    args = parser.parse_args()
    with ZipFile(args.ipa) as archive:
        host = archive.read("Payload/PiliNative.app/PiliNative")
    if args.original:
        assert hashlib.sha256(host).hexdigest() == abi.host_sha256
    for aslr in (0, 0x4000000):
        run(host, aslr, args.original, abi)
    print("PlayerModel capture, retained audio/start arguments, mpv poll result and shutdown validated at two slides")


if __name__ == "__main__":
    main()
