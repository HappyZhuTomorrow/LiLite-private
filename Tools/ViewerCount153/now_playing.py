"""The two ordinary-mpv foreground media decisions in official LiLite 1.0.53 (78)."""

# The caller checks the complete original IPA and each expected instruction before editing.
# Keep background-idle handling, remote commands, external playback, PiP, per-item
# overrides and the AVPlayer background route in the stock executable.
NOW_PLAYING = (
    # SystemMediaControls.publish: foreground video uses the existing mpv eligibility check.
    # Its Swift class metadata accessor requires a complete (zero) metadata request.
    (0x13219A8, "3f050071", "000080d2"),  # mov x0, #0
    (0x13219AC, "a1000054", "e9040036"),  # tbz w9, #0, mpvOnly
    # After the stock background-idle gate, preserve inBackground and the AVPlayer
    # class-reference page across the search for an enabled, actively playing owner.
    (0x139481C, "1f050071", "fa03082a"),  # mov w26, w8
    (0x1394824, "a1000054", "b91f0190"),  # adrp x25, AVPlayerClassPage
    (0x1394A54, "e00340f9", "130500b4"),  # cbz x19, restoreSession
    (0x1394A58, "13efffb4", "e0031aaa"),  # mov x0, x26
    (0x1394A5C, "a81f0190", "c00200b4"),  # cbz x0, mpvOnly
    (0x1394A60, "001943f9", "201b43f9"),  # ldr x0, [x25, #0x630]
)
