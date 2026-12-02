"""Verify the native build-79 mpv arguments, entry ID writeback, polling and shutdown."""
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))
from ViewerCount152.test_adaptive_mpv import LoadABI, main

BUILD79 = LoadABI(19, 0x10fdd90, "790e40f9", True,
                  "944d920c627a1f731de3ef1a9e3f5c4eca2f920d47e55a317be3d425685e6429")


if __name__ == "__main__":
    main(BUILD79)
