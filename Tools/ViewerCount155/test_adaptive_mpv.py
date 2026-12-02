"""Verify the native build-80 mpv arguments, entry ID writeback, polling and shutdown."""
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))
from ViewerCount152.test_adaptive_mpv import LoadABI, main

BUILD80 = LoadABI(19, 0x111d160, "790e40f9", True,
                  "395ed93b7bd22406a6de0cbd8f0282575e1a522df20f4c0f5d2dbd537d2ff780", 0xc0, 0xb8)


if __name__ == "__main__":
    main(BUILD80)
