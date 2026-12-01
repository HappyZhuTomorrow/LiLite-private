"""Pinned video-detail and display-version entries in the official LiLite 1.0.52 image."""

# The native detail builder copies Video into x26, sets labels/toggle, then
# initializes ArchiveMetadata.trailing to nil. Reuse the existing DetailRow.s.
CALL_SITE = 0xF91288
CALL_ORIGINAL = bytes.fromhex("5f5701f9")

ROW = 0x1034B8100
VERSION_LITERAL = ROW + 0x80
SYMBOLS = {
    "_LiLite150CIDStateCache": 0x1036EF2F8,
    "_LiLite150CIDStateTypeRef": 0x102AF3180,
    "_LiLite150ResolveType": 0x100007704,
    "_LiLite150StateGet": 0x102AA4028,
    "_LiLite150ViewerGOT": 0x10367DCE0,
}

ABOUT = (
    (0x1381E44, "60058052", "c0058052"),  # About joins main version and private revision with "."
    (0x1381E70,
     "60c888d240a8aef2c08dccf280adecf2c1aa8cd2416eaef221edcdf2c1edfdf2",
     "80298dd28029adf280aeccf240aaecf2c12e8dd2612eadf2e1cdcdf201c0fdf2"),  # LiLiteRevision
    # Both OS availability branches of Version & Updates display the private
    # literal. The upstream comparator continues reading the real main version.
    (0x14B9998, "a82c01d008c13991", "e8ff00f008010691"),
    (0x14B9AA4, "a82c01d008c13991", "e8ff00f008010691"),
)
