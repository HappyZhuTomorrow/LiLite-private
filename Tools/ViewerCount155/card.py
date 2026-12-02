"""Link the existing closing-card renderer to the measured origin in official 1.0.55 (80)."""

CARD_SYMBOLS = {
    "LiLite150OriginOffset": 0x103889db0,
    "LiLite150CoverMarkerOffset": 0x103889b38,
    "LiLite150CardSource": 0x101469CF8,
    "LiLite150LayoutIfNeeded": 0x102B9DF40,
    "LiLite150WeakLoadStrong": 0x102B8E7C0,
    "LiLite150ObjCRelease": 0x102B8D6A4,
    "LiLite150CardCoverGOT": 0x1037a2728,
}

# Immediately after ZoomScene.init(closing:), common to both closed-by-button
# and interactive card returns. The adapter replays the displaced mov x20, x0.
CARD_CLOSE = ((0x1472268, "f40300aa", "ae898594"),)
