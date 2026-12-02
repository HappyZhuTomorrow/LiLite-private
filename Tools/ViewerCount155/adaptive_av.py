"""Bind only the official build-80 ordinary DASH player and its native quality picker."""
from struct import pack

from home_button import ANY_VIEW_TYPE, HOME_ENTRY, relative

AV_ENTRY = 0x1035d5a00
AV_EXPORTS = (b"_LiLite152AVMaster\0", b"_LiLite152WriteQualityMenu\0", b"_LiLite152ManualQuality\0", b"_LiLite152MoreQuality\0")
AV_SYMBOLS = {
    "LiLite152AVMasterGOT": 0x1037A2768,
    "LiLite152QualityMenuGOT": 0x1037A2770,
    "LiLite152MoreQualityGOT": 0x1037A2780,
    "LiLite152MoreVideoRow": 0x100F01D90,
    "LiLite152QualityName": 0x100FECA74,
    "LiLite152ManualQualityGOT": 0x1037A2778,
    "LiLite152StockQualityBody": 0x1011c15d0,
    "LiLite152StockQualitySetter": 0x1011C1B8C,
    "LiLite152StockQualityWitness": 0x1011C9B44,
    "LiLite152PanelBodyCache": 0x10386E3F0,
    "LiLite152PanelBodyRef": 0x102C4FA20,
    "LiLite152StockPanelBody": 0x1010A9390,
    "LiLite152StockPanelWitness": 0x1010b1f64,
    "LiLite152QualityBodyCache": 0x1038772F8,
    "LiLite152QualityBodyRef": 0x102C59BD8,
}


def branch(site, endpoint, link):
    return pack("<I", (0x94000000 if link else 0x14000000)
                | (((endpoint - (0x100000000 + site)) // 4) & 0x3ffffff)).hex()


AV_ADAPTIVE = (
    (0x11F94E0, "f40300aa", branch(0x11F94E0, AV_ENTRY, True)),
    (0x11F4FBC, "c0220891", branch(0x11F4FBC, AV_ENTRY + 0x30, True)),
    (0x11c1e88, "22008052", branch(0x11c1e88, AV_ENTRY + 0x60, True)),
    (0x11C20CC, "800640a9", branch(0x11C20CC, AV_ENTRY + 0xC0, False)),
    relative(0x2C597C4, 0x30B71FD, ANY_VIEW_TYPE + 1),
    relative(0x2E396A4, 0x30B71FC, ANY_VIEW_TYPE),
    relative(0x2E396A8, 0x30B7688, HOME_ENTRY - 0x100000000 + 0xCC),
    relative(0x341CB30, 0x30B71FC, ANY_VIEW_TYPE),
    (0xEF9FA4, "b7835af8", branch(0xEF9FA4, AV_ENTRY + 0x240, True)),
    (0xEF9D24, "f50340f9", branch(0xEF9D24, AV_ENTRY + 0x280, True)),
    (0xEF9D2C, "52cb0394", branch(0xEF9D2C, AV_ENTRY + 0x2C0, True)),
    (0xEF9E9C, "f6ca0394", branch(0xEF9E9C, AV_ENTRY + 0x300, True)),
    (0xEF9950, "bf0208eb", branch(0xEF9950, AV_ENTRY + 0x350, True)),
    (0xEF9C60, "22008052", branch(0xEF9C60, AV_ENTRY + 0x60, True)),
    relative(0x2C4F7D0, 0x10A9390, AV_ENTRY - 0x100000000 + 0x180),
    relative(0x2C4F7B0, 0x30A4EC9, ANY_VIEW_TYPE + 1),
    relative(0x2E36050, 0x30A4EC8, ANY_VIEW_TYPE),
    relative(0x2E36054, 0x30a973e, HOME_ENTRY - 0x100000000 + 0xCC),
    relative(0x341BF60, 0x30A4EC8, ANY_VIEW_TYPE),
)
