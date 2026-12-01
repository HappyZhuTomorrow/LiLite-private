"""Package the private UI and playback changes into the official unsigned 1.0.52 release."""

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

OFFICIAL = "7ed927276143e9040dd4c848d2d5cd9e335aa6fcc3a9ca8fe732bf1245910c44"
ADAPTER_DIGEST = "f8ff2de8fdc0245eb6348bb74d69e09e0756bb955697417c8e38a3e5210d5feb"
REVISION = "04"


def patch_player(original: bytes, adapters: bytes):
    if hashlib.sha256(adapters).hexdigest() != ADAPTER_DIGEST:
        raise ValueError("The adapters do not match LiLite 1.0.52 (77)")
    row = bytearray(adapters)
    display = f"1.0.52.{REVISION}".encode("ascii")
    offset = VERSION_LITERAL - ROW
    if any(row[offset:offset + 16]) or len(display) > 15:
        raise ValueError("Unexpected private version slot")
    row[offset:offset + 16] = display.ljust(15, b"\0") + bytes([0xE0 | len(display)])
    host = bytearray(link_detail(original, row, player_navigation=True))
    for offset, old, new in (*NOW_PLAYING, *AUDIO_RESUME, *ABOUT, *CARD_CLOSE, *DOCK_CLOSE, *HOME_BUTTON, *ORIGIN_PATCH,
                             *MPV_PATCH, *AV_ADAPTIVE):
        expected, replacement = bytes.fromhex(old), bytes.fromhex(new)
        if len(expected) != len(replacement) or host[offset:offset + len(expected)] != expected:
            raise ValueError(f"Unexpected 1.0.52 instruction at {offset:#x}")
        host[offset:offset + len(expected)] = replacement
    return bytes(host)


def package(source: Path, adapters: Path, framework: Path, output: Path):
    write_package(source, adapters, framework, output, version="1.0.52", build="77",
                  revision=REVISION, official_digest=OFFICIAL, patch_executable=patch_player)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "adapters", "framework", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    package(args.source, args.adapters, args.framework, args.output)
