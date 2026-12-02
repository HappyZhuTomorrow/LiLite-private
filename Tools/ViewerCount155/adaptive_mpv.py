"""Fixed function entries for the authorized LiLite 1.0.55 (80) MPVCore."""

import struct

MPV_ENTRY = 0x1035D5200
MPV_SYMBOLS = {
    "LiLite152ABRCaptureGOT": 0x1037a2750,
    "LiLite152ABRLoadGOT": 0x1037a2758,
    "LiLite152ABRPollGOT": 0x1037a2760,
    "LiLite152MPVLoad": 0x1021A5E08,
    "LiLite152MPVWait": 0x102A2FB54,
    "LiLite152MPVGet": 0x102A30E5C,
    "LiLite152MPVSet": 0x102A30C08,
    "LiLite152MPVFreeNode": 0x102A30634,
    "LiLite152MPVDestroy": 0x102A2F6B4,
}


def call(site, entry):
    delta = MPV_ENTRY + entry - (0x100000000 + site)
    assert delta % 4 == 0 and -(1 << 27) <= delta < (1 << 27)
    return struct.pack("<I", 0x94000000 | ((delta // 4) & 0x3ffffff)).hex()


MPV_PATCH = (
    (0x122E570, "000080d2", call(0x122E570, 0x00)),  # PlayerModel.startMPV
    (0x111D744, "b1214294", call(0x111D744, 0x30)),  # MPVCore.load
    (0x1119764, "fc586494", call(0x1119764, 0x50)),  # MPVCore.poll
    (0x11224E4, "74346494", call(0x11224E4, 0xb0)),  # MPVCore.shutdown
)
