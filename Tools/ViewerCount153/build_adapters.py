"""Assemble the 1.0.53 bindings for the LiLite playback and navigation routines."""

import argparse
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from adaptive_av import AV_ENTRY, AV_SYMBOLS
from adaptive_mpv import MPV_ENTRY, MPV_SYMBOLS
from audio import AUDIO_SYMBOLS
from card import CARD_SYMBOLS
from detail import ROW, SYMBOLS
from dock import DOCK_SYMBOLS
from home_button import HOME_SYMBOLS
from origin_transition import ORIGIN_SYMBOLS

SHARED = Path(__file__).resolve().parents[1] / "ViewerCount150"
SECTIONS = {
    ".lilite_resume": ROW + 0x90,
    ".lilite_clock": ROW + 0x180,
    ".lilite_reset": ROW + 0x2C0,
    ".lilite_retry": ROW + 0x2E0,
    ".lilite_card": ROW + 0x320,
    ".lilite_home": ROW + 0x500,
    ".lilite_dock": ROW + 0x900,
    ".lilite_origin": ROW + 0xB00,
    ".lilite_abr_mpv": MPV_ENTRY,
    ".lilite_abr_av": AV_ENTRY,
}


def assemble(output: Path):
    with TemporaryDirectory() as temporary:
        temp = Path(temporary)
        objects = []
        here = Path(__file__).resolve().parent
        sources = [SHARED / name for name in ("DetailRow.s", "AudioResume.s", "CardCover.s")]
        previous = here.parent / "ViewerCount152"
        sources.extend(previous / name for name in ("home_button.s", "DockReturn.s", "OriginReturn.s"))
        sources.extend((here / "AdaptiveMPV.s", previous / "AdaptiveAV.s"))
        for source in sources:
            obj = temp / source.with_suffix(".o").name
            subprocess.run(["aarch64-linux-gnu-as", "--defsym", "LILITE_BUILD_78=1", source, "-o", obj], check=True)
            objects.append(obj)
        elf = temp / "adapters.elf"
        sections = [f"--section-start={key}={address:#x}" for key, address in SECTIONS.items()]
        bindings = {**SYMBOLS, **AUDIO_SYMBOLS, **CARD_SYMBOLS, **HOME_SYMBOLS, **DOCK_SYMBOLS,
                    **ORIGIN_SYMBOLS, **MPV_SYMBOLS, **AV_SYMBOLS}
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
