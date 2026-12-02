"""Fixed function entries for the authorized LiLite 1.0.54 (79) MPVCore."""

import struct

MPV_ENTRY = 0x103594D00
MPV_SYMBOLS = {
    "LiLite152ABRCaptureGOT": 0x103760688,
    "LiLite152ABRLoadGOT": 0x103760690,
    "LiLite152ABRPollGOT": 0x103760698,
    "LiLite152MPVLoad": 0x102172BF8,
    "LiLite152MPVWait": 0x1029FC944,
    "LiLite152MPVGet": 0x1029FDC4C,
    "LiLite152MPVSet": 0x1029FD9F8,
    "LiLite152MPVFreeNode": 0x1029FD424,
    "LiLite152MPVDestroy": 0x1029FC4A4,
}


def call(site, entry):
    delta = MPV_ENTRY + entry - (0x100000000 + site)
    assert delta % 4 == 0 and -(1 << 27) <= delta < (1 << 27)
    return struct.pack("<I", 0x94000000 | ((delta // 4) & 0x3ffffff)).hex()


MPV_PATCH = (
    (0x12034C0, "000080d2", call(0x12034C0, 0x00)),  # PlayerModel.startMPV
    (0x10FE2A0, "56d24194", call(0x10FE2A0, 0x30)),  # MPVCore.load
    (0x10FA4D4, "1c096494", call(0x10FA4D4, 0x50)),  # MPVCore.poll
    (0x11029B8, "bbe66394", call(0x11029B8, 0xb0)),  # MPVCore.shutdown
)
