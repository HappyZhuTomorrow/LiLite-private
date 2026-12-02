"""Run the shared closing-card ABI and navigation tests against LiLite 1.0.55 (80)."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ViewerCount150"))
from test_card_cover import Trace, main


class Trace155(Trace):
    stage_closing = 0x101471ecc
    stage_hook = 0x101472268
    source_lookup = 0x101469CF8
    origin_offset = 0x103889db0
    marker_offset = 0x103889b38
    cover_got = 0x1037a2728
    layout_if_needed = 0x102B9DF40
    weak_load = 0x102B8E7C0
    release = 0x102B8D6A4
    set_alpha = 0x102BA57C0
    end_fade_range = (0x10147A24C, 0x10147A274)
    system_zoom_range = (0x101536110, 0x1015361C8)
    disabled_range = (0x101478468, 0x101478500)
    motion_choice = 0x1014784A0
    reduced_ctor = 0x10147702C
    custom_ctor = 0x101476c80
    opening_offset = 0x103889db8
    animate_transition = 0x10146F3D0
    opening_entry = 0x10146F4D0
    interactive_call = 0x101473044
    end_gesture = 0x1014740c0
    cancel_gesture = 0x1014740EC
    commit_gesture = 0x1014740c4
    gesture_close_call = 0x1014740E0
    button_close_call = 0x10146F4A0
    close = 0x101472438


if __name__ == "__main__":
    main(Trace155)
