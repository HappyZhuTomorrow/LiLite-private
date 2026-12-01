"""Home tab bar integration for the custom card transition in LiLite 1.0.53 (78)."""

DOCK_SYMBOLS = {
    "LiLite152TabBarHoldOffset": 0x1038176C8,
    "LiLite152DockReturnGOT": 0x103732970,
    "LiLite152DockFinishGOT": 0x103732978,
    "LiLite152DockReleaseX23": 0x102B36B3C,
    "LiLite152ReduceMotion": 0x102B35C0C,
}

DOCK_CLOSE = (
    (0x1434BE8, "d5075c94", "86cf8494"),  # stageClosing after ZoomScene.init
    (0x1431884, "e2105c94", "7fdc8494"),  # root tab restoration, after controller reconciliation
)
