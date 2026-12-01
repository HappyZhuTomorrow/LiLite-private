"""Verify the official build-78 AV URL, SwiftUI menus and native More picker."""
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))
from ViewerCount152.test_adaptive_av import AVSites, main

BUILD78 = AVSites(
    av_url=0x11bec48,
    manual_entry=0x11ba9f8,
    compact_mode=0x1187dec,
    more_mode=0xed09a8,
    more_choices=0xed0cfc,
    more_selection=0xed0a6c,
    more_name=0xed0a74,
    more_title=0xed0be4,
    more_tap=0xed06a4,
    audio_row=0x100ed8760,
    compact_body=0x1188030,
    saved_model=0x11ba584,
    saved_manual=0x11ba594,
)


if __name__ == "__main__":
    main(BUILD78)
