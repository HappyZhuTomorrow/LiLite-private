"""Recover an unresolved tab-root scroll owner in the official 1.0.54 (79) image."""
from struct import pack

from detail import ROW

SCROLL_ENTRY = ROW + 0x1800
SCROLL_SYMBOLS = {
    "LiLite154ScrollWeakLoad": 0x102B5B580,
    "LiLite154ScrollWeakAssign": 0x102B5B544,
    "LiLite154ScrollAvailable": 0x102AC2B68,
    "LiLite154ScrollInstall": 0x1014EE974,
    "LiLite154ScrollNav": 0x102B6C660,
    "LiLite154ScrollTop": 0x102B79C00,
    "LiLite154ScrollView": 0x102B7B660,
    "LiLite154ScrollDescendant": 0x102B690C0,
    "LiLite154ScrollRelease": 0x102B5A470,
}

# Marker.begin(_:) has selected its scroll view. Return a retained controller
# for the host's original half-width guard and contentScrollView identity check.
_SITE = 0x14EE51C
DOCK_SCROLL = (
    (_SITE, "19b45994", pack("<I", 0x94000000 | ((SCROLL_ENTRY - 0x100000000 - _SITE) // 4)).hex()),
)
