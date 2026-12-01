"""Assemble the 1.0.52 bindings for the three existing LiLite playback/UI routines."""

import argparse
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from audio import AUDIO_SYMBOLS
from card import CARD_SYMBOLS
from detail import ROW, SYMBOLS

SHARED = Path(__file__).resolve().parents[1] / "ViewerCount150"
SECTIONS = {
    ".lilite_resume": ROW + 0x90,
    ".lilite_clock": ROW + 0x180,
    ".lilite_reset": ROW + 0x2C0,
    ".lilite_retry": ROW + 0x2E0,
    ".lilite_card": ROW + 0x320,
}


def assemble(output: Path):
    with TemporaryDirectory() as temporary:
        temp = Path(temporary)
        objects = []
        for name in ("DetailRow", "AudioResume", "CardCover"):
            obj = temp / (name + ".o")
            subprocess.run(["aarch64-linux-gnu-as", SHARED / (name + ".s"), "-o", obj], check=True)
            objects.append(obj)
        elf = temp / "adapters.elf"
        sections = [f"--section-start={key}={address:#x}" for key, address in SECTIONS.items()]
        bindings = {**SYMBOLS, **AUDIO_SYMBOLS, **CARD_SYMBOLS}
        symbols = [f"--defsym={key}={address:#x}" for key, address in bindings.items()]
        subprocess.run(["aarch64-linux-gnu-ld", "-e", "_LiLite150DetailRow", f"-Ttext={ROW:#x}",
                        *sections, *symbols, *objects, "-o", elf], check=True)
        output.parent.mkdir(parents=True, exist_ok=True)
        keep = [f"--only-section={section}" for section in (".text", *SECTIONS)]
        subprocess.run(["aarch64-linux-gnu-objcopy", "-O", "binary", *keep, elf, output], check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    assemble(parser.parse_args().output)
