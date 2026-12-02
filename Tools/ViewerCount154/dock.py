"""Home tab bar integration for the custom card transition in LiLite 1.0.54 (79)."""

DOCK_SYMBOLS = {
    "LiLite152TabBarHoldOffset": 0x103848CD8,
    "LiLite152DockReturnGOT": 0x103760670,
    "LiLite152DockFinishGOT": 0x103760678,
    "LiLite152DockReleaseX23": 0x102B5A4C4,
    "LiLite152ReduceMotion": 0x102B59594,
}

DOCK_CLOSE = (
    (0x144492C, "e6565c94", "35408594"),  # stageClosing after ZoomScene.init
    (0x14415c8, "f35f5c94", "2e4d8594"),  # root tab restoration, after controller reconciliation
)
