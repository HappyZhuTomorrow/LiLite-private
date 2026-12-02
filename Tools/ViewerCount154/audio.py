"""The foreground video rebind and mpv timeline in official LiLite 1.0.54."""

# AudioResume.s is shared with revision 1.0.50. Its mpv_handle, MPContext,
# audio chain and frame fields have the same layout through 1.0.54.
AUDIO_SYMBOLS = {
    "LiLite150CoreIdle": 0x1033836EA,
    "LiLite150AudioPTS": 0x1033833D3,
    "LiLite150GetProperty": 0x1029FDC4C,
    "LiLite150ReleaseX19": 0x102B5B214,
}

AUDIO_RESUME = (
    # Allocate the one-shot flag after the official 0x500-byte MPContext.
    (0x2A19C34, "01a08052", "01a18052"),
    (0x2A19C38, "4e620194", "7f620194"),
    # Select the video stream without seeking playing audio on the initial rebind.
    (0x10FD6DC, "601dab4e", "ad5a9294"),
    # Consume the flag when a frame actually becomes ready.
    (0x2A1EB9C, "48008052", "b9d52d94"),
    # Clear the flag on a global timeline reset or a failed second rebind.
    (0x2A1D684, "7f620a39", "4fdb2d94"),
    (0x10FD728, "bb766994", "2e5b9294"),
)