"""Recover an unresolved tab-root scroll owner in the official 1.0.55 (80) image."""
from struct import pack

from detail import ROW

SCROLL_ENTRY = ROW + 0x1800
SCROLL_SYMBOLS = {
    "LiLite154ScrollWeakLoad": 0x102B8E7C0,
    "LiLite154ScrollWeakAssign": 0x102B8E784,
    "LiLite154ScrollAvailable": 0x102AF5D78,
    "LiLite154ScrollInstall": 0x1015203D0,
    "LiLite154ScrollNav": 0x102B9F940,
    "LiLite154ScrollTop": 0x102BACFA0,
    "LiLite154ScrollView": 0x102BAEA00,
    "LiLite154ScrollDescendant": 0x102B9C360,
    "LiLite154ScrollRelease": 0x102B8D6A4,
}

# Marker.begin(_:) has selected its scroll view. Return a retained controller
# for the host's original half-width guard and contentScrollView identity check.
_SITE = 0x151FF78
DOCK_SCROLL = (
    (_SITE, "12ba5994", pack("<I", 0x94000000 | ((SCROLL_ENTRY - 0x100000000 - _SITE) // 4)).hex()),
)
