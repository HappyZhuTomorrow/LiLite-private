"""Fixed function entries for the authorized LiLite 1.0.53 (78) MPVCore."""

import struct

MPV_ENTRY = 0x103568D00
MPV_SYMBOLS = {
    "LiLite152ABRCaptureGOT": 0x103732988,
    "LiLite152ABRLoadGOT": 0x103732990,
    "LiLite152ABRPollGOT": 0x103732998,
    "LiLite152MPVLoad": 0x10214F28C,
    "LiLite152MPVWait": 0x1029D8FD4,
    "LiLite152MPVGet": 0x1029DA2DC,
    "LiLite152MPVSet": 0x1029DA088,
    "LiLite152MPVFreeNode": 0x1029D9AB4,
    "LiLite152MPVDestroy": 0x1029D8B34,
}


def call(site, entry):
    delta = MPV_ENTRY + entry - (0x100000000 + site)
    assert delta % 4 == 0 and -(1 << 27) <= delta < (1 << 27)
    return struct.pack("<I", 0x94000000 | ((delta // 4) & 0x3ffffff)).hex()


MPV_PATCH = (
    (0x11F3724, "000080d2", call(0x11F3724, 0x00)),  # PlayerModel.startMPV
    (0x10F09A4, "3a7a4194", call(0x10F09A4, 0x30)),  # MPVCore.load
    (0x10ECBD8, "ffb06394", call(0x10ECBD8, 0x50)),  # MPVCore.poll
    (0x10F50BC, "9e8e6394", call(0x10F50BC, 0xb0)),  # MPVCore.shutdown
)
