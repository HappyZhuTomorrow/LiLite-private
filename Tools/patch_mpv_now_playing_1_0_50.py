"""Build the mpv Now Playing test IPA from the official unsigned 1.0.50 (75) release."""

import argparse
import hashlib
import os
from copy import copy
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZipFile


OFFICIAL_IPA_SHA256 = "f571ee60e6a6c464a27cc94e61aedf2e65336a9cbd451047ca4749e2de94ab4a"
EXECUTABLE = "Payload/PiliNative.app/PiliNative"
OFFICIAL_EXECUTABLE_SHA256 = "b217fcb431d38175cc262a22370c38ea871ac5b792a74f51963dd0383a23ddeb"

# ARM64 file offsets in this specific unsigned executable. Keep the app's
# existing tests for the current owner, video engine, background override and PiP.
INSTRUCTIONS = (
    # SystemMediaControls.publish: foreground video goes through the mpv-only
    # check. Pass a complete (zero) Swift metadata request even on its first use.
    (0x11D5F14, "3f050071", "000080d2"),  # mov x0, #0
    (0x11D5F18, "a1000054", "e9040036"),  # tbz w9, #0, mpvOnly
    # VideoAudioSession: retain inBackground and the original AVPlayer class
    # reference across the current-video-owner lookup using saved registers.
    (0x1246D58, "1f050071", "fa03082a"),  # mov w26, w8
    (0x1246D60, "a1000054", "d9160190"),  # adrp x25, AVPlayerClassPage
    # No eligible owner: restore AVAudioSession and use the default video policy.
    (0x1246F90, "e00340f9", "130500b4"),  # cbz x19, restoreSession
    # Foreground: try only mpv, with a zero metadata request. Background:
    # retain the original AVPlayer-then-mpv selection and pending-policy gate.
    (0x1246F94, "13efffb4", "e0031aaa"),  # mov x0, x26
    (0x1246F98, "c8160190", "c00200b4"),  # cbz x0, mpvOnly
    (0x1246F9C, "005d42f9", "205f42f9"),  # ldr x0, [x25, #0x4b8]
)


def build(source: Path, output: Path) -> None:
    if source.resolve() == output.resolve():
        raise ValueError("Choose a separate output path for the patched IPA")
    if hashlib.sha256(source.read_bytes()).hexdigest() != OFFICIAL_IPA_SHA256:
        raise ValueError("Expected the official LiLite 1.0.50 (75) unsigned IPA")

    with ZipFile(source) as original:
        executable = bytearray(original.read(EXECUTABLE))
        if hashlib.sha256(executable).hexdigest() != OFFICIAL_EXECUTABLE_SHA256:
            raise ValueError("Unexpected 1.0.50 executable")
        for offset, expected, replacement in INSTRUCTIONS:
            if executable[offset:offset + 4] != bytes.fromhex(expected):
                raise ValueError(f"Unexpected instruction at {offset:#x}")
            executable[offset:offset + 4] = bytes.fromhex(replacement)

        with NamedTemporaryFile(dir=output.parent, delete=False) as temp:
            temporary_path = Path(temp.name)
        try:
            with ZipFile(temporary_path, "w") as patched:
                patched.comment = original.comment
                for entry in original.infolist():
                    data = executable if entry.filename == EXECUTABLE else original.read(entry)
                    patched.writestr(copy(entry), data)
            os.replace(temporary_path, output)
        finally:
            temporary_path.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    build(args.source, args.output)
