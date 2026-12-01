"""Bind only the official build-78 ordinary DASH player and its native quality picker."""
from struct import pack

from home_button import ANY_VIEW_TYPE, HOME_ENTRY, relative

AV_ENTRY = 0x103569500
AV_EXPORTS = (b"_LiLite152AVMaster\0", b"_LiLite152WriteQualityMenu\0", b"_LiLite152ManualQuality\0", b"_LiLite152MoreQuality\0")
AV_SYMBOLS = {
    "LiLite152AVMasterGOT": 0x1037329A0,
    "LiLite152QualityMenuGOT": 0x1037329A8,
    "LiLite152MoreQualityGOT": 0x1037329B8,
    "LiLite152MoreVideoRow": 0x100ED8840,
    "LiLite152QualityName": 0x100FC1690,
    "LiLite152ManualQualityGOT": 0x1037329B0,
    "LiLite152StockQualityBody": 0x101187534,
    "LiLite152StockQualitySetter": 0x101187AF0,
    "LiLite152StockQualityWitness": 0x10118F9E8,
    "LiLite152PanelBodyCache": 0x1037FBEB0,
    "LiLite152PanelBodyRef": 0x102BF76E0,
    "LiLite152StockPanelBody": 0x10107D178,
    "LiLite152StockPanelWitness": 0x101085D14,
    "LiLite152QualityBodyCache": 0x103804BC8,
    "LiLite152QualityBodyRef": 0x102C016F8,
}


def branch(site, endpoint, link):
    return pack("<I", (0x94000000 if link else 0x14000000)
                | (((endpoint - (0x100000000 + site)) // 4) & 0x3ffffff)).hex()


AV_ADAPTIVE = (
    (0x11BEC48, "f40300aa", branch(0x11BEC48, AV_ENTRY, True)),
    (0x11BA9F8, "c0220891", branch(0x11BA9F8, AV_ENTRY + 0x30, True)),
    (0x1187DEC, "22008052", branch(0x1187DEC, AV_ENTRY + 0x60, True)),
    (0x1188030, "800640a9", branch(0x1188030, AV_ENTRY + 0xC0, False)),
    relative(0x2C012E4, 0x30568E3, ANY_VIEW_TYPE + 1),
    relative(0x2DDE118, 0x30568E2, ANY_VIEW_TYPE),
    relative(0x2DDE11C, 0x3056D6E, HOME_ENTRY - 0x100000000 + 0xCC),
    relative(0x33B56BC, 0x30568E2, ANY_VIEW_TYPE),
    (0xED0CFC, "b7835af8", branch(0xED0CFC, AV_ENTRY + 0x240, True)),
    (0xED0A6C, "f50340f9", branch(0xED0A6C, AV_ENTRY + 0x280, True)),
    (0xED0A74, "07c30394", branch(0xED0A74, AV_ENTRY + 0x2C0, True)),
    (0xED0BE4, "abc20394", branch(0xED0BE4, AV_ENTRY + 0x300, True)),
    (0xED06A4, "bf0208eb", branch(0xED06A4, AV_ENTRY + 0x350, True)),
    (0xED09A8, "22008052", branch(0xED09A8, AV_ENTRY + 0x60, True)),
    relative(0x2BF7490, 0x107D178, AV_ENTRY - 0x100000000 + 0x180),
    relative(0x2BF7470, 0x304425D, ANY_VIEW_TYPE + 1),
    relative(0x2DDAAE8, 0x304425C, ANY_VIEW_TYPE),
    relative(0x2DDAAEC, 0x3048AD2, HOME_ENTRY - 0x100000000 + 0xCC),
    relative(0x33B4B1C, 0x304425C, ANY_VIEW_TYPE),
)
