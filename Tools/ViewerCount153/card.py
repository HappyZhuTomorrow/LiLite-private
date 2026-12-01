"""Link the existing closing-card renderer to the measured origin in official 1.0.53 (78)."""

CARD_SYMBOLS = {
    "LiLite150OriginOffset": 0x103817610,
    "LiLite150CoverMarkerOffset": 0x103817398,
    "LiLite150CardSource": 0x10142C674,
    "LiLite150LayoutIfNeeded": 0x102B47260,
    "LiLite150WeakLoadStrong": 0x102B37BEC,
    "LiLite150ObjCRelease": 0x102B36AE8,
    "LiLite150CardCoverGOT": 0x103732960,
}

# Immediately after ZoomScene.init(closing:), common to both closed-by-button
# and interactive card returns. The adapter replays the displaced mov x20, x0.
CARD_CLOSE = ((0x1434BE4, "f40300aa", "0fce8494"),)
