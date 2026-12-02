"""Run the shared closing-card ABI and navigation tests against LiLite 1.0.54 (79)."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ViewerCount150"))
from test_card_cover import Trace, main


class Trace154(Trace):
    stage_closing = 0x10144458c
    stage_hook = 0x101444928
    source_lookup = 0x10143C3B8
    origin_offset = 0x103848c20
    marker_offset = 0x1038489a8
    cover_got = 0x103760660
    layout_if_needed = 0x102B6AC80
    weak_load = 0x102B5B580
    release = 0x102B5A470
    set_alpha = 0x102B724A0
    end_fade_range = (0x10144C90C, 0x10144C934)
    system_zoom_range = (0x1015046B4, 0x10150476C)
    disabled_range = (0x10144AB28, 0x10144ABC0)
    motion_choice = 0x10144AB60
    reduced_ctor = 0x1014496EC
    custom_ctor = 0x101449340
    opening_offset = 0x103848c28
    animate_transition = 0x101441A90
    opening_entry = 0x101441B90
    interactive_call = 0x101445704
    end_gesture = 0x101446780
    cancel_gesture = 0x1014467AC
    commit_gesture = 0x101446784
    gesture_close_call = 0x1014467A0
    button_close_call = 0x101441B60
    close = 0x101444AF8


if __name__ == "__main__":
    main(Trace154)
