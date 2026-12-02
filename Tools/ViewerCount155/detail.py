"""Pinned video-detail and display-version entries in the official LiLite 1.0.55 image."""

# The native detail builder copies Video into x25, sets labels/toggle, then
# initializes ArchiveMetadata.trailing to nil. Reuse the existing DetailRow.s.
CALL_SITE = 0x1012384
CALL_ORIGINAL = bytes.fromhex("3f5701f9")

ROW = 0x1035d4600
VERSION_LITERAL = ROW + 0x80
SYMBOLS = {
    "_LiLite150CIDStateCache": 0x103816EC0,
    "_LiLite150CIDStateTypeRef": 0x102BD00A0,
    "_LiLite150ResolveType": 0x100007084,
    "_LiLite150StateGet": 0x102B89A68,
    "_LiLite150ViewerGOT": 0x1037a2720,
}

ABOUT = (
    (0x1420C70, "60058052", "c0058052"),  # About joins main version and private revision with "."
    (0x1420C9C,
     "60c888d240a8aef2c08dccf280adecf2c1aa8cd2416eaef221edcdf2c1edfdf2",
     "80298dd28029adf280aeccf240aaecf2c12e8dd2612eadf2e1cdcdf201c0fdf2"),  # LiLiteRevision
    # Both OS availability branches of Version & Updates display the private
    # literal. The upstream comparator continues reading the real main version.
    (0x1596698, "682f019008012291", "e80101d008011a91"),
    (0x15967A4, "682f019008012291", "e80101d008011a91"),
)
