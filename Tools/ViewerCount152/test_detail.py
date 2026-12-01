"""Exercise the real 1.0.52 detail row and check the host's Swift layouts and version display."""

import argparse
from itertools import product
from pathlib import Path
import plistlib
import struct
from zipfile import ZipFile

from unicorn import Uc, UC_ARCH_ARM64, UC_HOOK_CODE, UC_MODE_ARM
from unicorn import arm64_const as arm

from detail import ABOUT, CALL_ORIGINAL, CALL_SITE, ROW, SYMBOLS, VERSION_LITERAL


BASE = 0x100000000
APP = "Payload/PiliNative.app/"
REGS = [getattr(arm, f"UC_ARM64_REG_X{i}") for i in range(31)]


def exercise(code, slide, selected, initial, row_register=26, metadata_slot=0x98):
    machine = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    entry = ROW + slide
    resolve, getter, got = (SYMBOLS[name] + slide for name in
                            ("_LiLite150ResolveType", "_LiLite150StateGet", "_LiLite150ViewerGOT"))
    factory, done = 0x720000000 + slide * 2, 0x600000000
    frame, detail_view, type_info, row, stack = (0x620000000 + offset for offset in
                                                 (0x800, 0x2400, 0x3300, 0x4400, 0x8800))
    machine.mem_map(0x620000000, 0x10000)
    for address in (entry, resolve, getter, got, factory, done):
        machine.mem_map(address & ~0xFFF, 0x1000)
    machine.mem_write(entry, code)
    for address, value in ((got, factory), (frame + metadata_slot, type_info), (frame + 0x110, detail_view),
                           (row + 0x2A8, 0xBAD)):
        machine.mem_write(address, struct.pack("<Q", value))
    machine.mem_write(type_info + 0xA8, struct.pack("<i", 0x50))
    machine.mem_write(row + 0x270, struct.pack("<qB", initial or 0, initial is None))
    for i, register in enumerate(REGS):
        machine.reg_write(register, 0xAB0000 + i)
    for register, value in ((REGS[19], frame), (REGS[row_register], row), (REGS[30], done), (arm.UC_ARM64_REG_SP, stack)):
        machine.reg_write(register, value)
    before = [machine.reg_read(reg) for reg in REGS[19:]]
    calls = []
    chosen = initial if selected is None else selected

    def call(vm, address, size, state):
        if address == done:
            vm.emu_stop()
            return
        if address not in (resolve, getter, factory):
            return
        calls.append(address)
        read = vm.reg_read
        assert read(arm.UC_ARM64_REG_SP) % 16 == 0
        if address == resolve:
            assert read(REGS[0]) == SYMBOLS["_LiLite150CIDStateCache"] + slide
            assert read(REGS[1]) == SYMBOLS["_LiLite150CIDStateTypeRef"] + slide
        elif address == getter:
            assert read(REGS[0]) == type_info and read(REGS[20]) == detail_view + 0x50
            vm.mem_write(read(REGS[8]), struct.pack("<qB", selected or 0, selected is None))
        else:
            assert tuple(read(reg) for reg in REGS[:3]) == (row + 0x180, chosen, row + 0x2A8)
            vm.mem_write(read(REGS[2]), struct.pack("<Q", 0xFEED))
        for register in REGS[:18]:
            vm.reg_write(register, 0xBAD)
        if address == resolve:
            vm.reg_write(REGS[0], type_info)
        vm.reg_write(arm.UC_ARM64_REG_PC, read(REGS[30]))

    machine.hook_add(UC_HOOK_CODE, call)
    machine.emu_start(entry, 0, count=96)
    visible = chosen is not None and chosen > 0
    assert calls == ([resolve, getter, factory] if visible else [resolve, getter])
    assert machine.mem_read(row + 0x2A8, 8) == struct.pack("<Q", 0xFEED if visible else 0)
    assert [machine.reg_read(reg) for reg in REGS[19:]] == before
    assert machine.reg_read(arm.UC_ARM64_REG_SP) == stack and machine.reg_read(arm.UC_ARM64_REG_PC) == done


def check_adapter(code, **layout):
    for args in product((0, 0x23450000), (None, -1, 0, 331, 2**46), (None, -1, 0, 224, 2**41)):
        exercise(code, *args, **layout)
    print("50 ordinary-video detail cases passed, including selected and default CIDs at two slides")


def fields(host, descriptor, expected_name):
    def relative(address):
        return address + struct.unpack_from("<i", host, address)[0]

    def name(address):
        return host[address:host.index(0, address)].decode()

    assert name(relative(descriptor + 8)) == expected_name
    table = relative(descriptor + 16)
    stride, count = struct.unpack_from("<HI", host, table + 10)
    return [name(relative(table + 24 + index * stride)) for index in range(count)]


def check_host(ipa, original):
    with ZipFile(ipa) as bundle:
        info = plistlib.loads(bundle.read(APP + "Info.plist"))
        host = bundle.read(APP + "PiliNative")
    assert (info["CFBundleShortVersionString"], info["CFBundleVersion"]) == ("1.0.52", "77")
    video = fields(host, 0x2CFAD54, "Video")
    metadata = 0x34FF850
    assert struct.unpack_from("<Q", host, metadata)[0] == 0x200
    assert struct.unpack_from("<I", host, metadata + 8)[0] == 0x2CFAD54
    offsets = struct.unpack_from(f"<{len(video)}I", host, metadata + 16)
    assert (offsets[video.index("bvid")], offsets[video.index("cid")]) == (0x180, 0x270)
    assert fields(host, 0x2D0091C, "ArchiveMetadata")[4] == "trailing"
    index = fields(host, 0x2D01D10, "DetailView").index("__cid")
    assert 16 + index * 4 == 0xA8
    # This same native builder calls the State<Int64?> getter using that field entry.
    assert host[0xF91784:0xF917A8].hex() == (
        "14a980b9e03a01d000e00b9101db00d021000691dbd7c19768020591d402148b214a6c94")
    for address, old, new in ABOUT:
        expected = bytes.fromhex(old if original else new)
        assert host[address:address + len(expected)] == expected
    site = host[CALL_SITE:CALL_SITE + 4]
    if original:
        assert site == CALL_ORIGINAL
    else:
        instruction, = struct.unpack("<I", site)
        assert instruction == (0x94000000 | ((ROW - BASE - CALL_SITE) // 4))
        version = "1.0.52.04"
        assert info["LiLiteRevision"] == version.rsplit(".", 1)[1]
        literal = VERSION_LITERAL - BASE
        assert host[literal:literal + 16] == version.encode("ascii").ljust(15, b"\0") + b"\xe9"
        check_adapter(host[ROW - BASE:literal])
    print("Verified 1.0.52 video metadata, detail selection, About and both version display routes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--original", action="store_true")
    mode.add_argument("--adapter", action="store_true")
    args = parser.parse_args()
    if args.adapter:
        check_adapter(args.file.read_bytes()[:VERSION_LITERAL - ROW])
    else:
        check_host(args.file, args.original)
