"""Reuse the first video's animation when selecting the build-78 pop animator."""

ORIGIN_SYMBOLS = {"LiLite152OriginMotionGOT": 0x103732980}
ORIGIN_PATCH = (
    (0x14F38C8, "b90316f8", "ced48194"),  # MotionRouting.animator's noninteractive selection
)
