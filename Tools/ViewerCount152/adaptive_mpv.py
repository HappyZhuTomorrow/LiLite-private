"""Fixed function entries for the authorized LiLite 1.0.52 (77) MPVCore."""

import struct

MPV_ENTRY = 0x1034B8D00
MPV_SYMBOLS = {
    "LiLite152ABRCaptureGOT": 0x10367DD10,
    "LiLite152ABRLoadGOT": 0x10367DD18,
    "LiLite152ABRPollGOT": 0x10367DD20,
    "LiLite152MPVLoad": 0x1020C05B0,
    "LiLite152MPVWait": 0x10294A574,
    "LiLite152MPVGet": 0x10294B820,
    "LiLite152MPVSet": 0x10294B5CC,
    "LiLite152MPVFreeNode": 0x10294B054,
    "LiLite152MPVDestroy": 0x10294A0D4,
}


def call(site, entry):
    delta = MPV_ENTRY + entry - (0x100000000 + site)
    assert delta % 4 == 0 and -(1 << 27) <= delta < (1 << 27)
    return struct.pack("<I", 0x94000000 | ((delta // 4) & 0x3ffffff)).hex()


MPV_PATCH = (
    (0x1198F74, "000080d2", call(0x1198F74, 0x00)),  # PlayerModel.startMPV
    (0x1096AF4, "afa64094", call(0x1096AF4, 0x30)),  # MPVCore.load
    (0x1092CF4, "20de6294", call(0x1092CF4, 0x50)),  # MPVCore.poll
    (0x109B104, "f4bb6294", call(0x109B104, 0xb0)),  # MPVCore.shutdown
)
