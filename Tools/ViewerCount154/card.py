"""Link the existing closing-card renderer to the measured origin in official 1.0.54 (79)."""

CARD_SYMBOLS = {
    "LiLite150OriginOffset": 0x103848c20,
    "LiLite150CoverMarkerOffset": 0x1038489a8,
    "LiLite150CardSource": 0x10143C3B8,
    "LiLite150LayoutIfNeeded": 0x102B6AC80,
    "LiLite150WeakLoadStrong": 0x102B5B580,
    "LiLite150ObjCRelease": 0x102B5A470,
    "LiLite150CardCoverGOT": 0x103760660,
}

# Immediately after ZoomScene.init(closing:), common to both closed-by-button
# and interactive card returns. The adapter replays the displaced mov x20, x0.
CARD_CLOSE = ((0x1444928, "f40300aa", "be3e8594"),)
