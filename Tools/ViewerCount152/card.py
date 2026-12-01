"""Link the existing closing-card renderer to the measured origin in official 1.0.52 (77)."""

CARD_SYMBOLS = {
    "LiLite150OriginOffset": 0x10375EFD0,
    "LiLite150CoverMarkerOffset": 0x10375ED58,
    "LiLite150CardSource": 0x1013CAC74,
    "LiLite150LayoutIfNeeded": 0x102AB80C0,
    "LiLite150WeakLoadStrong": 0x102AA8C54,
    "LiLite150ObjCRelease": 0x102AA7B68,
    "LiLite150CardCoverGOT": 0x10367DCE8,
}

# Immediately after ZoomScene.init(closing:), common to both closed-by-button
# and interactive card returns. The adapter replays the displaced mov x20, x0.
CARD_CLOSE = ((0x13D31E4, "f40300aa", "8f948394"),)
