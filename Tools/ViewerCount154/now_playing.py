"""The two ordinary-mpv foreground media decisions in official LiLite 1.0.54 (79)."""

# The caller checks the complete original IPA and each expected instruction before editing.
# Keep background-idle handling, remote commands, external playback, PiP, per-item
# overrides and the AVPlayer background route in the stock executable.
NOW_PLAYING = (
    # SystemMediaControls.publish: foreground video uses the existing mpv eligibility check.
    # Its Swift class metadata accessor requires a complete (zero) metadata request.
    (0x133197C, "3f050071", "000080d2"),  # mov x0, #0
    (0x1331980, "a1000054", "e9040036"),  # tbz w9, #0, mpvOnly
    # After the stock background-idle gate, preserve inBackground and the AVPlayer
    # class-reference page across the search for an enabled, actively playing owner.
    (0x13A4A68, "1f050071", "fa03082a"),  # mov w26, w8
    (0x13A4A70, "a1000054", "b9200190"),  # adrp x25, AVPlayerClassPage
    (0x13A4CA0, "e00340f9", "130500b4"),  # cbz x19, restoreSession
    (0x13A4CA4, "13efffb4", "e0031aaa"),  # mov x0, x26
    (0x13A4CA8, "a8200190", "c00200b4"),  # cbz x0, mpvOnly
    (0x13A4CAC, "008d47f9", "208f47f9"),  # ldr x0, [x25, #0xf18]
)
