"""Verify the official build-79 AV URL, SwiftUI menus and native More picker."""
import struct
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))
from ViewerCount152.test_adaptive_av import AVSites, BASE, FP, Machine, main

BUILD79 = AVSites(
    av_url=0x11ce5e0,
    manual_entry=0x11ca1e0,
    compact_mode=0x1197248,
    more_mode=0xedb294,
    more_choices=0xedb5d8,
    more_selection=0xedb358,
    more_name=0xedb360,
    more_title=0xedb4d0,
    more_tap=0xedaf84,
    audio_row=0x100ee32e4,
    compact_body=0x119748c,
    saved_model=0x11c9d6c,
    saved_manual=0x11c9d7c,
    manual_flag=0x159,
    result_buffer=0xb8,
)


def check_more_flow(host):
    # Follow the build-79 More sheet into its native video button. The separate
    # audio callback also uses this ForEach, so start at the actual video caller.
    for slide in (0, 0x3400000):
        m = Machine(host, slide, BUILD79)
        base = BASE + slide
        calls = []
        m.hook(BASE + 0xedb534, lambda: calls.append(m.getx(4)))
        m.execute(base + 0xee146c, base + 0xee1478)
        assert calls == [base + 0xee33c4]
        m.execute(calls[0], base + 0xee33e0)
        action, label = m.getx(2), m.getx(3)
        assert (action, label) == (base + 0xee38d8, base + 0xee3924)
        m.execute(action, base + 0xee38e4)
        assert m.getx(0) == base + 0xedaea4
        m.execute(label + 4, base + 0xedb2f8)

        # More saves the tapped QN before the selection comparison and copies
        # it into the async action immediately before the normal changeQuality.
        for choice in (-80, 64):
            m.setx(21, choice)
            m.site(BUILD79.more_tap - 4)
            assert bytes(m.vm.mem_read(FP - 0x80, 8)) == struct.pack("<q", choice)
            m.site(0xedb04c)
            assert m.getx(8) == choice & ((1 << 64) - 1)


if __name__ == "__main__":
    main(BUILD79, check_more_flow)
