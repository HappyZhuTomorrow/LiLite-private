"""The SwiftUI video-page header in the official 1.0.55 (80) executable."""

from struct import pack

HOME_ENTRY = 0x1035d4b00
ANY_VIEW_TYPE = 0x2FD0CE6  # 02 + relative reference to SwiftUI.AnyView's descriptor
NATIVE_BODY_TYPE = 0x30B5842
HOME_SYMBOLS = {
    "LiLite152HeaderGOT": 0x1037a2730,
    "LiLite152NativeHeaderCache": 0x103876638,
    "LiLite152NativeHeaderRef": 0x102C58AC0,
    "LiLite152NativeBackBody": 0x1011a735c,
    "LiLite152NativeBackWitness": 0x1011B741C,
    "LiLite152EraseView": 0x102B89678,
    "LiLite152AnyViewWitnessGOT": 0x10379EE58,
}


def relative(offset, previous, current):
    return offset, pack("<i", previous - offset).hex(), pack("<i", current - offset).hex()


# SwiftUI allocates and destroys the returned value using the associated Body type.
# Keep the original native body's separate specialization (0x2C58AC0) untouched so
# it can be erased with its own metadata. The low bit on the resilient View requirement
# distinguishes the mangled type reference from a callable witness.
HOME_BUTTON = (
    (0x11A791C, "90feff17", pack("<I", 0x14000000 | ((HOME_ENTRY - 0x1011A791C) // 4)).hex()),
    relative(0x2C588B8, NATIVE_BODY_TYPE + 1, ANY_VIEW_TYPE + 1),  # View.Body
    relative(0x2E38FEC, NATIVE_BODY_TYPE, ANY_VIEW_TYPE),  # underlying type of the opaque Body
    relative(0x2E38FF0, 0x30B6E06, HOME_ENTRY - 0x100000000 + 0xCC),  # opaque Body: View
    relative(0x341C948, NATIVE_BODY_TYPE, ANY_VIEW_TYPE),  # associated type reflection
)
