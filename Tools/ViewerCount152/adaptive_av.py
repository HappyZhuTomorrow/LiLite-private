"""Bind only the official build-77 ordinary DASH player and its native quality picker."""
from struct import pack

from home_button import ANY_VIEW_TYPE, HOME_ENTRY, relative

AV_ENTRY = 0x1034B9500
AV_EXPORTS = (b"_LiLite152AVMaster\0", b"_LiLite152WriteQualityMenu\0", b"_LiLite152ManualQuality\0", b"_LiLite152MoreQuality\0")
AV_SYMBOLS = {
    "LiLite152AVMasterGOT": 0x10367DD28,
    "LiLite152QualityMenuGOT": 0x10367DD30,
    "LiLite152MoreQualityGOT": 0x10367DD40,
    "LiLite152MoreVideoRow": 0x100E849AC,
    "LiLite152QualityName": 0x100F6BC38,
    "LiLite152ManualQualityGOT": 0x10367DD38,
    "LiLite152StockQualityBody": 0x10112D214,
    "LiLite152StockQualitySetter": 0x10112D7D0,
    "LiLite152StockQualityWitness": 0x1011356C0,
    "LiLite152PanelBodyCache": 0x103743EC8,
    "LiLite152PanelBodyRef": 0x102B6DFF0,
    "LiLite152StockPanelBody": 0x1010248C0,
    "LiLite152StockPanelWitness": 0x10102D6E8,
    "LiLite152QualityBodyCache": 0x10374C7E0,
    "LiLite152QualityBodyRef": 0x102B77B68,
}


def branch(site, endpoint, link):
    return pack("<I", (0x94000000 if link else 0x14000000)
                | (((endpoint - (0x100000000 + site)) // 4) & 0x3ffffff)).hex()


AV_ADAPTIVE = (
    (0x11649BC, "f40300aa", branch(0x11649BC, AV_ENTRY, True)),
    (0x116076C, "c0220891", branch(0x116076C, AV_ENTRY + 0x30, True)),
    (0x112DACC, "22008052", branch(0x112DACC, AV_ENTRY + 0x60, True)),
    (0x112DD10, "800640a9", branch(0x112DD10, AV_ENTRY + 0xC0, False)),
    relative(0x2B77764, 0x2F7B10F, ANY_VIEW_TYPE + 1),
    relative(0x2D059DC, 0x2F7B10E, ANY_VIEW_TYPE),
    relative(0x2D059E0, 0x2F7B59A, HOME_ENTRY - 0x100000000 + 0xCC),
    relative(0x31B9D00, 0x2F7B10E, ANY_VIEW_TYPE),
    (0xE7CDE0, "b7835af8", branch(0xE7CDE0, AV_ENTRY + 0x240, True)),
    (0xE7CB50, "f50340f9", branch(0xE7CB50, AV_ENTRY + 0x280, True)),
    (0xE7CB58, "38bc0394", branch(0xE7CB58, AV_ENTRY + 0x2C0, True)),
    (0xE7CCC8, "dcbb0394", branch(0xE7CCC8, AV_ENTRY + 0x300, True)),
    (0xE7C788, "bf0208eb", branch(0xE7C788, AV_ENTRY + 0x350, True)),
    (0xE7CA8C, "22008052", branch(0xE7CA8C, AV_ENTRY + 0x60, True)),
    relative(0x2B6DDA0, 0x10248C0, AV_ENTRY - 0x100000000 + 0x180),
    relative(0x2B6DD80, 0x2F67D0F, ANY_VIEW_TYPE + 1),
    relative(0x2D025D0, 0x2F67D0E, ANY_VIEW_TYPE),
    relative(0x2D025D4, 0x2F6C974, HOME_ENTRY - 0x100000000 + 0xCC),
    relative(0x31B91F0, 0x2F67D0E, ANY_VIEW_TYPE),
)
