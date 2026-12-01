"""Run the shared closing-card ABI and navigation tests against LiLite 1.0.52 (77)."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ViewerCount150"))
from test_card_cover import Trace, main


class Trace152(Trace):
    stage_closing = 0x1013D2E48
    stage_hook = 0x1013D31E4
    source_lookup = 0x1013CAC74
    origin_offset = 0x10375EFD0
    marker_offset = 0x10375ED58
    cover_got = 0x10367DCE8
    layout_if_needed = 0x102AB80C0
    weak_load = 0x102AA8C54
    release = 0x102AA7B68
    set_alpha = 0x102ABF760
    end_fade_range = (0x1013DB1C8, 0x1013DB1F0)
    system_zoom_range = (0x10146B068, 0x10146B120)
    disabled_range = (0x1013D93E4, 0x1013D947C)
    motion_choice = 0x1013D941C
    reduced_ctor = 0x1013D7FA8
    custom_ctor = 0x1013D7BFC
    opening_offset = 0x10375EFD8
    animate_transition = 0x1013D034C
    opening_entry = 0x1013D044C
    interactive_call = 0x1013D3FC0
    end_gesture = 0x1013D503C
    cancel_gesture = 0x1013D5068
    commit_gesture = 0x1013D5040
    gesture_close_call = 0x1013D505C
    button_close_call = 0x1013D041C
    close = 0x1013D33B4


if __name__ == "__main__":
    main(Trace152)
