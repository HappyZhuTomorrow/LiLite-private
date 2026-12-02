"""Verify the official build-80 AV URL, SwiftUI menus and native More picker."""
import struct
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))
from ViewerCount152.test_adaptive_av import AVSites, BASE, FP, Machine, main

BUILD80 = AVSites(
    av_url=0x11f94e0,
    manual_entry=0x11f4fbc,
    compact_mode=0x11c1e88,
    more_mode=0xef9c60,
    more_choices=0xef9fa4,
    more_selection=0xef9d24,
    more_name=0xef9d2c,
    more_title=0xef9e9c,
    more_tap=0xef9950,
    audio_row=0x100f01cb0,
    compact_body=0x11c20cc,
    saved_model=0x11f4b44,
    saved_manual=0x11f4b54,
    manual_flag=0x159,
    result_buffer=0x208,
    model_offset=0xb48,
)


def check_more_flow(host):
    # Follow the build-80 More sheet into its native video button. The separate
    # audio callback also uses this ForEach, so start at the actual video caller.
    for slide in (0, 0x3400000):
        m = Machine(host, slide, BUILD80)
        base = BASE + slide
        calls = []
        m.hook(BASE + 0xef9f00, lambda: calls.append(m.getx(4)))
        m.execute(base + 0xeffe38, base + 0xeffe44)
        assert calls == [base + 0xf01d90]
        m.execute(calls[0], base + 0xf01dac)
        action, label = m.getx(2), m.getx(3)
        assert (action, label) == (base + 0xf022a4, base + 0xf022f0)
        m.execute(action, base + 0xf022b0)
        assert m.getx(0) == base + 0xef9870
        m.execute(label + 4, base + 0xef9cc4)

        # More saves the tapped QN before the selection comparison and copies
        # it into the async action immediately before the normal changeQuality.
        for choice in (-80, 64):
            m.setx(21, choice)
            m.site(BUILD80.more_tap - 4)
            assert bytes(m.vm.mem_read(FP - 0x80, 8)) == struct.pack("<q", choice)
            m.site(0xef9a18)
            assert m.getx(8) == choice & ((1 << 64) - 1)


if __name__ == "__main__":
    main(BUILD80, check_more_flow)
