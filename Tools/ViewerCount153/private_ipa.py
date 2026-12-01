"""Package the private UI and playback changes into the official unsigned 1.0.53 release."""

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
from home_button import HOME_BUTTON
from now_playing import NOW_PLAYING
from origin_transition import ORIGIN_PATCH

sys.path.append(str(Path(__file__).resolve().parents[1] / "ViewerCount150"))
from package_ipa import link_detail, write_package

OFFICIAL = "485695c2f37ca9f10b4d9b03785f07245d37595631b89377dafbbd32299ca1ae"
ADAPTER_DIGEST = "c81a98e3de66647f2adbd7778cf78d6fa8b9b2c1e74e236d971da633d9f06c7e"
REVISION = "01"


def patch_player(original: bytes, adapters: bytes):
    if hashlib.sha256(adapters).hexdigest() != ADAPTER_DIGEST:
        raise ValueError("The adapters do not match LiLite 1.0.53 (78)")
    row = bytearray(adapters)
    display = f"1.0.53.{REVISION}".encode("ascii")
    offset = VERSION_LITERAL - ROW
    if any(row[offset:offset + 16]) or len(display) > 15:
        raise ValueError("Unexpected private version slot")
    row[offset:offset + 16] = display.ljust(15, b"\0") + bytes([0xE0 | len(display)])
    host = bytearray(link_detail(original, row, player_navigation=True))
    for offset, old, new in (*NOW_PLAYING, *AUDIO_RESUME, *ABOUT, *CARD_CLOSE, *DOCK_CLOSE, *HOME_BUTTON, *ORIGIN_PATCH,
                             *MPV_PATCH, *AV_ADAPTIVE):
        expected, replacement = bytes.fromhex(old), bytes.fromhex(new)
        if len(expected) != len(replacement) or host[offset:offset + len(expected)] != expected:
            raise ValueError(f"Unexpected 1.0.53 instruction at {offset:#x}")
        host[offset:offset + len(expected)] = replacement
    return bytes(host)


def package(source: Path, adapters: Path, framework: Path, output: Path):
    write_package(source, adapters, framework, output, version="1.0.53", build="78",
                  revision=REVISION, official_digest=OFFICIAL, patch_executable=patch_player)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "adapters", "framework", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    package(args.source, args.adapters, args.framework, args.output)
