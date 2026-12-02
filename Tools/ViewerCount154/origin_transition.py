"""Reuse the first video's animation when selecting the build-79 pop animator."""

ORIGIN_SYMBOLS = {"LiLite152OriginMotionGOT": 0x103760680}
ORIGIN_PATCH = (
    (0x15042DC, "b90316f8", "49428294"),  # MotionRouting.animator's noninteractive selection
)
