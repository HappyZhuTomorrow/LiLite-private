"""Reuse the first video's animation when selecting the build-77 pop animator."""

ORIGIN_SYMBOLS = {"LiLite152OriginMotionGOT": 0x10367DD08}
ORIGIN_PATCH = (
    (0x146AC90, "b90316f8", "dc378194"),  # MotionRouting.animator's noninteractive selection
)
