"""Home tab bar integration for the custom card transition in LiLite 1.0.55 (80)."""

DOCK_SYMBOLS = {
    "LiLite152TabBarHoldOffset": 0x103889E68,
    "LiLite152DockReturnGOT": 0x1037a2738,
    "LiLite152DockFinishGOT": 0x1037a2740,
    "LiLite152DockReleaseX23": 0x102B8D6F8,
    "LiLite152ReduceMotion": 0x102B8C7BC,
}

DOCK_CLOSE = (
    (0x147226C, "236d5c94", "258b8594"),  # stageClosing after ZoomScene.init
    (0x146ef08, "2d765c94", "1e988594"),  # root tab restoration, after controller reconciliation
)
