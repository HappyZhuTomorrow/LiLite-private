"""Build 80's reply-sheet store and the layout accessors shared with its player."""

from adaptive_av import branch
from detail import ROW

REPLY_ENTRY = ROW + 0x1B00
REPLY_HEIGHT = ((0x1199E00, "a80e00fd", branch(0x1199E00, REPLY_ENTRY, True)),)
REPLY_SYMBOLS = {
    "LiLite155ReplyIsPresented": 0x1012E472C,
    "LiLite155FoldStateCache": 0x103875DC8,
    "LiLite155FoldStateType": 0x102C57D78,
    "LiLite155PanelLift": 0x1011A7ED4,
    "LiLite155ReleaseX20": 0x102B8E46C,
    "LiLite155PresentationPoints": 0x101194DB4,
}
