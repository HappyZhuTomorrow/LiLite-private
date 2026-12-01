"""Verify the native build-78 mpv arguments, entry ID writeback, polling and shutdown."""
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))
from ViewerCount152.test_adaptive_mpv import LoadABI, main

BUILD78 = LoadABI(19, 0x10f0494, "790e40f9", True,
                  "dbabca87931af4f6282bb5bb07d51d8115adf97c10f2dc13cfdd6f6c4e9a85f4")


if __name__ == "__main__":
    main(BUILD78)
