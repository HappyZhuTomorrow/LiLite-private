"""Pinned video-detail and display-version entries in the official LiLite 1.0.54 image."""

# The native detail builder copies Video into x25, sets labels/toggle, then
# initializes ArchiveMetadata.trailing to nil. Reuse the existing DetailRow.s.
CALL_SITE = 0xFF38B0
CALL_ORIGINAL = bytes.fromhex("3f5701f9")

ROW = 0x103594100
VERSION_LITERAL = ROW + 0x80
SYMBOLS = {
    "_LiLite150CIDStateCache": 0x1037D6518,
    "_LiLite150CIDStateTypeRef": 0x102B9CC20,
    "_LiLite150ResolveType": 0x100007084,
    "_LiLite150StateGet": 0x102B5684C,
    "_LiLite150ViewerGOT": 0x103760658,
}

ABOUT = (
    (0x13F3330, "60058052", "c0058052"),  # About joins main version and private revision with "."
    (0x13F335C,
     "60c888d240a8aef2c08dccf280adecf2c1aa8cd2416eaef221edcdf2c1edfdf2",
     "80298dd28029adf280aeccf240aaecf2c12e8dd2612eadf2e1cdcdf201c0fdf2"),  # LiLiteRevision
    # Both OS availability branches of Version & Updates display the private
    # literal. The upstream comparator continues reading the real main version.
    (0x1564D4C, "e82e019008613e91", "8801019008010691"),
    (0x1564E58, "e82e019008613e91", "8801019008010691"),
)
