"""Retain build 80's media-session and PiP decisions for private playback."""

from adaptive_av import branch
from detail import ROW

MEDIA_ENTRY = ROW + 0x1A00
MEDIA_SYMBOLS = {
    "LiLite155PublishMPV": 0x1013D26E8,
    "LiLite155RouteMPV": 0x1013D1D18,
    "LiLite155RouteAV": 0x1013D1CC0,
    "LiLite155AVPlayerClass": 0x1037F96F0,
}

NOW_PLAYING = (
    # Background publication still checks the pending item before selecting an engine.
    (0x13D2654, "1f050071", "48000037"),  # tbnz w8, #0, background
    (0x13D2658, "a1000054", branch(0x13D2658, MEDIA_ENTRY, False)),
    # Preserve the session's background flag across its pending-item and active-owner checks.
    (0x13D1C98, "1f050071", "fa03082a"),  # mov w26, w8
    (0x13D1C9C, "61060054", "1f2003d5"),  # continue with the native pending-item check
    (0x13D1CBC, "48210190", branch(0x13D1CBC, MEDIA_ENTRY + 0x20, False)),
)
