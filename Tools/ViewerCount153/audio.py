"""The foreground video rebind and mpv timeline in official LiLite 1.0.53."""

# AudioResume.s is shared with revision 1.0.50. Its mpv_handle, MPContext,
# audio chain and frame fields have the same layout through 1.0.53.
AUDIO_SYMBOLS = {
    "LiLite150CoreIdle": 0x10335883A,
    "LiLite150AudioPTS": 0x103358523,
    "LiLite150GetProperty": 0x1029DA2DC,
    "LiLite150ReleaseX19": 0x102B3788C,
}

AUDIO_RESUME = (
    # Allocate the one-shot flag after the official 0x500-byte MPContext.
    (0x29F62C4, "01a08052", "01a18052"),
    (0x29F62C8, "4e620194", "7f620194"),
    # Select the video stream without seeking playing audio on the initial rebind.
    (0x10EFDE0, "601dab4e", "ece09194"),
    # Consume the flag when a frame actually becomes ready.
    (0x29FB22C, "48008052", "15b42d94"),
    # Clear the flag on a global timeline reset or a failed second rebind.
    (0x29F9D14, "7f620a39", "abb92d94"),
    (0x10EFE2C, "981e6994", "6de19194"),
)