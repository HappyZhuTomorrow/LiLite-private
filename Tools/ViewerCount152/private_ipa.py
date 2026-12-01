"""Build private 1.0.52.01 from the official unsigned release and the tested .06 UI framework."""

import argparse
import hashlib
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from audio import AUDIO_RESUME
from card import CARD_CLOSE
from detail import ABOUT, ROW, VERSION_LITERAL
from now_playing import NOW_PLAYING

sys.path.append(str(Path(__file__).resolve().parents[1] / "ViewerCount150"))
from package_ipa import FRAMEWORK, FRAMEWORK_PATH, link_detail, write_package

OFFICIAL = "7ed927276143e9040dd4c848d2d5cd9e335aa6fcc3a9ca8fe732bf1245910c44"
PREVIOUS = "19441f43b89efa2346f6c0ee2b7e53d2c4b8d2ea716d476f5d15555039f89ac2"
FRAMEWORK_DIGEST = "d108ebb35c59d7381c3186b87006042944abcc0021bebc3d4b6b1aecf9b963f4"
ADAPTER_DIGEST = "81b64a3d4f652536cb8c7e0f602f7761ca42c6f038ee37f2de187e50e5c51323"
REVISION = "01"


def patch_player(original: bytes, adapters: bytes):
    if hashlib.sha256(adapters).hexdigest() != ADAPTER_DIGEST:
        raise ValueError("The adapters do not match LiLite 1.0.52 (77)")
    row = bytearray(adapters)
    display = f"1.0.52.{REVISION}".encode("ascii")
    offset = VERSION_LITERAL - ROW
    if any(row[offset:offset + 16]) or len(display) > 15:
        raise ValueError("Unexpected private version slot")
    row[offset:offset + 16] = display.ljust(15, b"\0") + bytes([0xE0 | len(display)])
    host = bytearray(link_detail(original, row))
    for offset, old, new in (*NOW_PLAYING, *AUDIO_RESUME, *ABOUT, *CARD_CLOSE):
        expected, replacement = bytes.fromhex(old), bytes.fromhex(new)
        if len(expected) != len(replacement) or host[offset:offset + len(expected)] != expected:
            raise ValueError(f"Unexpected 1.0.52 instruction at {offset:#x}")
        host[offset:offset + len(expected)] = replacement
    return bytes(host)


def package(source: Path, previous: Path, adapters: Path, output: Path):
    if hashlib.sha256(previous.read_bytes()).hexdigest() != PREVIOUS:
        raise ValueError("Expected the previously tested private 1.0.50.06 IPA")
    with ZipFile(previous) as archive:
        library = archive.read(f"{FRAMEWORK_PATH}/{FRAMEWORK}")
    if hashlib.sha256(library).hexdigest() != FRAMEWORK_DIGEST:
        raise ValueError("Unexpected private UI framework")
    with TemporaryDirectory() as temp:
        framework = Path(temp) / FRAMEWORK
        framework.write_bytes(library)
        write_package(source, adapters, framework, output, version="1.0.52", build="77",
                      revision=REVISION, official_digest=OFFICIAL, patch_executable=patch_player)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "previous", "adapters", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    package(args.source, args.previous, args.adapters, args.output)
