"""Assemble the 1.0.55 bindings for the LiLite playback and navigation routines."""

import argparse
import sys
from pathlib import Path

from adaptive_av import AV_ENTRY, AV_SYMBOLS
from adaptive_mpv import MPV_ENTRY, MPV_SYMBOLS
from audio import AUDIO_SYMBOLS
from card import CARD_SYMBOLS
from detail import ROW, SYMBOLS
from dock import DOCK_SYMBOLS
from dock_scroll import SCROLL_ENTRY, SCROLL_SYMBOLS
from home_button import HOME_SYMBOLS
from now_playing import MEDIA_ENTRY, MEDIA_SYMBOLS
from origin_transition import ORIGIN_SYMBOLS
from reply_height import REPLY_ENTRY, REPLY_SYMBOLS

SHARED = Path(__file__).resolve().parents[1] / "ViewerCount150"
sys.path.append(str(SHARED))
from build_release_adapters import assemble as assemble_sections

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
    ".lilite_dock_scroll": SCROLL_ENTRY,
    ".lilite_media": MEDIA_ENTRY,
    ".lilite_reply_height": REPLY_ENTRY,
}


def assemble(output: Path):
    here = Path(__file__).resolve().parent
    previous = here.parent / "ViewerCount152"
    sources = [SHARED / name for name in ("DetailRow.s", "AudioResume.s", "CardCover.s")]
    sources.extend(previous / name for name in ("home_button.s", "DockReturn.s", "OriginReturn.s"))
    sources.extend((here / "AdaptiveMPV.s", here / "AdaptiveAV.s",
                    here.parent / "ViewerCount154" / "DockScroll.s", here / "NowPlaying.s",
                    here / "ReplyHeight.s"))
    bindings = {**SYMBOLS, **AUDIO_SYMBOLS, **CARD_SYMBOLS, **HOME_SYMBOLS, **DOCK_SYMBOLS,
                **ORIGIN_SYMBOLS, **MPV_SYMBOLS, **AV_SYMBOLS, **SCROLL_SYMBOLS, **MEDIA_SYMBOLS,
                **REPLY_SYMBOLS}
    assemble_sections(output, ROW, SECTIONS, bindings, sources)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    assemble(parser.parse_args().output)
