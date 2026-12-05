"""Package the private UI and playback changes into the official unsigned 1.0.55 release."""

import argparse
import hashlib
import sys
from pathlib import Path

from adaptive_av import AV_ADAPTIVE
from adaptive_mpv import MPV_PATCH
from audio import AUDIO_RESUME
from card import CARD_CLOSE
from detail import ABOUT, ROW, VERSION_LITERAL
from dock import DOCK_CLOSE
from dock_refresh import DOCK_REFRESH
from dock_scroll import DOCK_SCROLL
from home_button import HOME_BUTTON
from now_playing import NOW_PLAYING
from origin_transition import ORIGIN_PATCH
from reply_height import REPLY_HEIGHT

sys.path.append(str(Path(__file__).resolve().parents[1] / "ViewerCount150"))
from package_ipa import link_detail, write_package

OFFICIAL = "0d236b60c31ec55158e0d4d7ecbcb8683f37b28cef1ed0b2d3f901df84aa342c"
ADAPTER_DIGEST = "b7397e42bdec5ca338a686c96c31e0591e79f5805f85016bb8a1ccd59eb363eb"
REVISION = "03"

# Build 80 captures the screen level on entry and restores it in either exit path.
# Take the existing skip branches so that only explicit brightness gestures write to UIKit.
PAGE_BRIGHTNESS = (
    (0x1033708, "a1020054", "15000014"),  # skip the onAppear snapshot
    (0x1017B6C, "c0010054", "0e000014"),  # skip the DetailView state restore
    (0x1033B58, "c0010054", "0e000014"),  # skip the navigation binding restore
)


def patch_player(original: bytes, adapters: bytes):
    if hashlib.sha256(adapters).hexdigest() != ADAPTER_DIGEST:
        raise ValueError("The adapters do not match LiLite 1.0.55 (80)")
    row = bytearray(adapters)
    display = f"1.0.55.{REVISION}".encode("ascii")
    offset = VERSION_LITERAL - ROW
    if any(row[offset:offset + 16]) or len(display) > 15:
        raise ValueError("Unexpected private version slot")
    row[offset:offset + 16] = display.ljust(15, b"\0") + bytes([0xE0 | len(display)])
    host = bytearray(link_detail(original, row, player_navigation=True))
    for offset, old, new in (*NOW_PLAYING, *AUDIO_RESUME, *ABOUT, *CARD_CLOSE, *DOCK_CLOSE, *HOME_BUTTON, *ORIGIN_PATCH,
                             *MPV_PATCH, *AV_ADAPTIVE, *DOCK_REFRESH, *DOCK_SCROLL, *REPLY_HEIGHT, *PAGE_BRIGHTNESS):
        expected, replacement = bytes.fromhex(old), bytes.fromhex(new)
        if len(expected) != len(replacement) or host[offset:offset + len(expected)] != expected:
            raise ValueError(f"Unexpected 1.0.55 instruction at {offset:#x}")
        host[offset:offset + len(expected)] = replacement
    return bytes(host)


def package(source: Path, adapters: Path, framework: Path, output: Path):
    write_package(source, adapters, framework, output, version="1.0.55", build="80",
                  revision=REVISION, official_digest=OFFICIAL, patch_executable=patch_player)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "adapters", "framework", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    package(args.source, args.adapters, args.framework, args.output)
