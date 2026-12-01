"""Home tab bar integration for the custom card transition in LiLite 1.0.52 (77)."""

DOCK_SYMBOLS = {
    "LiLite152TabBarHoldOffset": 0x10375F088,
    "LiLite152DockReturnGOT": 0x10367DCF8,
    "LiLite152DockFinishGOT": 0x10367DD00,
    "LiLite152DockReleaseX23": 0x102AA7BBC,
    "LiLite152ReduceMotion": 0x102AA6C98,
}

DOCK_CLOSE = (
    (0x13D31E8, "75525b94", "06968394"),  # stageClosing after ZoomScene.init
    (0x13CFE84, "855b5b94", "ffa28394"),  # root tab restoration, after controller reconciliation
)
