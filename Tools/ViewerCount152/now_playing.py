"""The two ordinary-mpv foreground media decisions in official LiLite 1.0.52 (77)."""

# The caller checks the complete original IPA and each expected instruction before editing.
# Keep background-idle handling, remote commands, external playback, PiP, per-item
# overrides and the AVPlayer background route in the stock executable.
NOW_PLAYING = (
    # SystemMediaControls.publish: foreground video uses the existing mpv eligibility check.
    # Its Swift class metadata accessor requires a complete (zero) metadata request.
    (0x12C1D68, "3f050071", "000080d2"),  # mov x0, #0
    (0x12C1D6C, "a1000054", "e9040036"),  # tbz w9, #0, mpvOnly
    # After 1.0.52's new background-idle gate, preserve inBackground and the AVPlayer
    # class-reference page across the search for an enabled, actively playing owner.
    (0x13335F0, "1f050071", "fa03082a"),  # mov w26, w8
    (0x13335F8, "a1000054", "f91c01f0"),  # adrp x25, AVPlayerClassPage
    (0x1333828, "e00340f9", "130500b4"),  # cbz x19, restoreSession
    (0x133382C, "13efffb4", "e0031aaa"),  # mov x0, x26
    (0x1333830, "e81c01f0", "c00200b4"),  # cbz x0, mpvOnly
    (0x1333834, "00ed47f9", "20ef47f9"),  # ldr x0, [x25, #0xfd8]
)
