"""Run the linked detail row with Unicorn. Usage: python test_row.py detail.bin"""

from itertools import product
from pathlib import Path
import struct
import sys

from unicorn import Uc, UC_ARCH_ARM64, UC_HOOK_CODE, UC_MODE_ARM
from unicorn import arm64_const as arm


ROW = 0x103310100
RESOLVE_TYPE = 0x1000075A8
GET_STATE = 0x1029694A4
FACTORY_GOT = 0x1034CCD28
X = [getattr(arm, f"UC_ARM64_REG_X{i}") for i in range(31)]


def run(code, slide, selected, initial):
    vm = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    row, resolve, getter, got = (address + slide for address in (ROW, RESOLVE_TYPE, GET_STATE, FACTORY_GOT))
    # Simulate a separate framework image. Its address cannot be encoded in a
    # direct branch from the row; dyld would populate the app's GOT with it.
    factory = 0x720000000 + slide * 2
    done = 0x600000000
    frame, detail, metadata, video, stack = (0x620000000 + off for off in (0x800, 0x2400, 0x3300, 0x4400, 0x8800))
    vm.mem_map(0x620000000, 0x10000)
    for address in (row, resolve, getter, got, factory, done):
        vm.mem_map(address & ~0xFFF, 0x1000)
    vm.mem_write(row, code)
    vm.mem_write(got, struct.pack("<Q", factory))
    vm.mem_write(frame + 0x98, struct.pack("<Q", metadata))
    vm.mem_write(frame + 0x110, struct.pack("<Q", detail))
    vm.mem_write(metadata + 0xA8, struct.pack("<i", 0x50))
    vm.mem_write(video + 0x270, struct.pack("<qB", initial or 0, initial is None))
    vm.mem_write(video + 0x2A8, struct.pack("<Q", 0xBAD))
    for i, reg in enumerate(X):
        vm.reg_write(reg, 0xAB0000 + i)
    for reg, value in ((X[19], frame), (X[26], video), (X[30], done), (arm.UC_ARM64_REG_SP, stack)):
        vm.reg_write(reg, value)
    saved = [vm.reg_read(reg) for reg in X[19:]]
    calls = []

    def execute_call(machine, address, size, user_data):
        if address == done:
            machine.emu_stop()
            return
        if address not in (resolve, getter, factory):
            return
        calls.append(address)
        read = machine.reg_read
        assert read(arm.UC_ARM64_REG_SP) % 16 == 0
        if address == resolve:
            assert (read(X[0]), read(X[1])) == (0x1035393A0 + slide, 0x1029B5F00 + slide)
        elif address == getter:
            assert read(X[0]) == metadata and read(X[20]) == detail + 0x50
            machine.mem_write(read(X[8]), struct.pack("<qB", selected or 0, selected is None))
        else:
            assert read(X[0]) == video + 0x180
            assert read(X[1]) == (initial if selected is None else selected)
            assert read(X[2]) == video + 0x2A8
            machine.mem_write(read(X[2]), struct.pack("<Q", 0xFEED))
        for reg in X[:18]:
            machine.reg_write(reg, 0xBA01234)
        if address == resolve:
            machine.reg_write(X[0], metadata)
        machine.reg_write(arm.UC_ARM64_REG_PC, read(X[30]))

    vm.hook_add(UC_HOOK_CODE, execute_call)
    vm.emu_start(row, 0, count=100)
    cid = initial if selected is None else selected
    show = cid is not None and cid > 0
    assert calls == ([resolve, getter, factory] if show else [resolve, getter])
    assert vm.mem_read(video + 0x2A8, 8) == struct.pack("<Q", 0xFEED if show else 0)
    assert [vm.reg_read(reg) for reg in X[19:]] == saved
    assert vm.reg_read(arm.UC_ARM64_REG_PC) == done
    assert vm.reg_read(arm.UC_ARM64_REG_SP) == stack


if __name__ == "__main__":
    binary = Path(sys.argv[1]).read_bytes()
    scenarios = product((0, 0x23450000), (None, -1, 0, 331, 2**46), (None, -1, 0, 224, 2**41))
    for slide, selected, initial in scenarios:
        run(binary, slide, selected, initial)
    print("50 detail-row cases passed at two image slides, including the framework GOT call")
