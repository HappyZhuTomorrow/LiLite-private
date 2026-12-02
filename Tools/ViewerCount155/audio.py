"""The foreground video rebind and mpv timeline in official LiLite 1.0.55."""

# AudioResume.s is shared with revision 1.0.50. Its mpv_handle, MPContext,
# audio chain and frame fields have the same layout through 1.0.55.
AUDIO_SYMBOLS = {
    "LiLite150CoreIdle": 0x1033BE7A2,
    "LiLite150AudioPTS": 0x1033BE48B,
    "LiLite150GetProperty": 0x102A30E5C,
    "LiLite150ReleaseX19": 0x102B8E454,
}

AUDIO_RESUME = (
    # Allocate the one-shot flag after the official 0x500-byte MPContext.
    (0x2A4CE44, "01a08052", "01a18052"),
    (0x2A4CE48, "4e620194", "7f620194"),
    # Select the video stream without seeking playing audio on the initial rebind.
    (0x111CA94, "601dab4e", "ffde9294"),
    # Consume the flag when a frame actually becomes ready.
    (0x2A51DAC, "48008052", "750a2e94"),
    # Clear the flag on a global timeline reset or a failed second rebind.
    (0x2A50894, "7f620a39", "0b102e94"),
    (0x111CAE0, "5dc66994", "80df9294"),
)