"""Run the shared closing-card ABI and navigation tests against LiLite 1.0.53 (78)."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ViewerCount150"))
from test_card_cover import Trace, main


class Trace153(Trace):
    stage_closing = 0x101434848
    stage_hook = 0x101434BE4
    source_lookup = 0x10142C674
    origin_offset = 0x103817610
    marker_offset = 0x103817398
    cover_got = 0x103732960
    layout_if_needed = 0x102B47260
    weak_load = 0x102B37BEC
    release = 0x102B36AE8
    set_alpha = 0x102B4EA80
    end_fade_range = (0x10143CBC8, 0x10143CBF0)
    system_zoom_range = (0x1014F3CA0, 0x1014F3D58)
    disabled_range = (0x10143ADE4, 0x10143AE7C)
    motion_choice = 0x10143AE1C
    reduced_ctor = 0x1014399A8
    custom_ctor = 0x1014395FC
    opening_offset = 0x103817618
    animate_transition = 0x101431D4C
    opening_entry = 0x101431E4C
    interactive_call = 0x1014359C0
    end_gesture = 0x101436A3C
    cancel_gesture = 0x101436A68
    commit_gesture = 0x101436A40
    gesture_close_call = 0x101436A5C
    button_close_call = 0x101431E1C
    close = 0x101434DB4


if __name__ == "__main__":
    main(Trace153)
