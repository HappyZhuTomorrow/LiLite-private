"""Pinned video-detail and display-version entries in the official LiLite 1.0.53 image."""

# The native detail builder copies Video into x25, sets labels/toggle, then
# initializes ArchiveMetadata.trailing to nil. Reuse the existing DetailRow.s.
CALL_SITE = 0xFE6F78
CALL_ORIGINAL = bytes.fromhex("3f5701f9")

ROW = 0x103568100
VERSION_LITERAL = ROW + 0x80
SYMBOLS = {
    "_LiLite150CIDStateCache": 0x1037A5740,
    "_LiLite150CIDStateTypeRef": 0x102B78DC0,
    "_LiLite150ResolveType": 0x100007084,
    "_LiLite150StateGet": 0x102B32EB8,
    "_LiLite150ViewerGOT": 0x103732958,
}

ABOUT = (
    (0x13E2F18, "60058052", "c0058052"),  # About joins main version and private revision with "."
    (0x13E2F44,
     "60c888d240a8aef2c08dccf280adecf2c1aa8cd2416eaef221edcdf2c1edfdf2",
     "80298dd28029adf280aeccf240aaecf2c12e8dd2612eadf2e1cdcdf201c0fdf2"),  # LiLiteRevision
    # Both OS availability branches of Version & Updates display the private
    # literal. The upstream comparator continues reading the real main version.
    (0x1543FF8, "482e01d008411c91", "280101b008010691"),
    (0x1544104, "482e01b008411c91", "2801019008010691"),
)
