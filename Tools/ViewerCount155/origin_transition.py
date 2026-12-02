"""Reuse the first video's animation when selecting the build-80 pop animator."""

ORIGIN_SYMBOLS = {"LiLite152OriginMotionGOT": 0x1037a2748}
ORIGIN_PATCH = (
    (0x1535D38, "b90316f8", "f27c8294"),  # MotionRouting.animator's noninteractive selection
)
