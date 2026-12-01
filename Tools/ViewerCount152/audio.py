"""The foreground video rebind and mpv timeline in official LiLite 1.0.52."""

# AudioResume.s is shared with revision 1.0.50. Its mpv_handle, MPContext,
# audio chain and frame fields have the same layout in these two builds.
AUDIO_SYMBOLS = {
    "LiLite150CoreIdle": 0x10327E8E0,
    "LiLite150AudioPTS": 0x10327E5C9,
    "LiLite150GetProperty": 0x10294B820,
    "LiLite150ReleaseX19": 0x102AA88F4,
}

AUDIO_RESUME = (
    # Allocate the one-shot flag after the official 0x500-byte MPContext.
    (0x2967590, "01a08052", "01a18052"),
    (0x2967594, "4e620194", "7f620194"),
    # Select the video stream without seeking playing audio on the initial rebind.
    (0x1095FF0, "601dab4e", "68889094"),
    # Consume the flag when a frame actually becomes ready.
    (0x296C4F8, "48008052", "622f2d94"),
    # Clear the flag on a global timeline reset or a failed second rebind.
    (0x296AFE0, "7f620a39", "f8342d94"),
    (0x109603C, "2e4a6894", "e9889094"),
)