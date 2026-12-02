"""Bind only the official build-79 ordinary DASH player and its native quality picker."""
from struct import pack

from home_button import ANY_VIEW_TYPE, HOME_ENTRY, relative

AV_ENTRY = 0x103595500
AV_EXPORTS = (b"_LiLite152AVMaster\0", b"_LiLite152WriteQualityMenu\0", b"_LiLite152ManualQuality\0", b"_LiLite152MoreQuality\0")
AV_SYMBOLS = {
    "LiLite152AVMasterGOT": 0x1037606A0,
    "LiLite152QualityMenuGOT": 0x1037606A8,
    "LiLite152MoreQualityGOT": 0x1037606B8,
    "LiLite152MoreVideoRow": 0x100EE33C4,
    "LiLite152QualityName": 0x100FCDFA4,
    "LiLite152ManualQualityGOT": 0x1037606B0,
    "LiLite152StockQualityBody": 0x101196990,
    "LiLite152StockQualitySetter": 0x101196F4C,
    "LiLite152StockQualityWitness": 0x10119EE44,
    "LiLite152PanelBodyCache": 0x10382D490,
    "LiLite152PanelBodyRef": 0x102C1BCB0,
    "LiLite152StockPanelBody": 0x10108A684,
    "LiLite152StockPanelWitness": 0x101093258,
    "LiLite152QualityBodyCache": 0x1038361D8,
    "LiLite152QualityBodyRef": 0x102C25D28,
}


def branch(site, endpoint, link):
    return pack("<I", (0x94000000 if link else 0x14000000)
                | (((endpoint - (0x100000000 + site)) // 4) & 0x3ffffff)).hex()


AV_ADAPTIVE = (
    (0x11CE5E0, "f40300aa", branch(0x11CE5E0, AV_ENTRY, True)),
    (0x11CA1E0, "c0e20291", branch(0x11CA1E0, AV_ENTRY + 0x30, True)),
    (0x1197248, "22008052", branch(0x1197248, AV_ENTRY + 0x60, True)),
    (0x119748C, "800640a9", branch(0x119748C, AV_ENTRY + 0xC0, False)),
    relative(0x2C25914, 0x307DC99, ANY_VIEW_TYPE + 1),
    relative(0x2E04E60, 0x307DC98, ANY_VIEW_TYPE),
    relative(0x2E04E64, 0x307E124, HOME_ENTRY - 0x100000000 + 0xCC),
    relative(0x33E0C98, 0x307DC98, ANY_VIEW_TYPE),
    (0xEDB5D8, "b7835af8", branch(0xEDB5D8, AV_ENTRY + 0x240, True)),
    (0xEDB358, "f50340f9", branch(0xEDB358, AV_ENTRY + 0x280, True)),
    (0xEDB360, "11cb0394", branch(0xEDB360, AV_ENTRY + 0x2C0, True)),
    (0xEDB4D0, "b5ca0394", branch(0xEDB4D0, AV_ENTRY + 0x300, True)),
    (0xEDAF84, "bf0208eb", branch(0xEDAF84, AV_ENTRY + 0x350, True)),
    (0xEDB294, "22008052", branch(0xEDB294, AV_ENTRY + 0x60, True)),
    relative(0x2C1BA60, 0x108A684, AV_ENTRY - 0x100000000 + 0x180),
    relative(0x2C1BA40, 0x306BB9B, ANY_VIEW_TYPE + 1),
    relative(0x2E0180C, 0x306BB9A, ANY_VIEW_TYPE),
    relative(0x2E01810, 0x3070410, HOME_ENTRY - 0x100000000 + 0xCC),
    relative(0x33E00C8, 0x306BB9A, ANY_VIEW_TYPE),
)
