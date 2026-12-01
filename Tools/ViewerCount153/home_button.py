"""The SwiftUI video-page header in the official 1.0.53 (78) executable."""

from struct import pack

HOME_ENTRY = 0x103568600
ANY_VIEW_TYPE = 0x2F6E8A6  # 02 + relative reference to SwiftUI.AnyView's descriptor
NATIVE_BODY_TYPE = 0x3054F28
HOME_SYMBOLS = {
    "LiLite152HeaderGOT": 0x103732968,
    "LiLite152NativeHeaderCache": 0x103803F00,
    "LiLite152NativeHeaderRef": 0x102C005E0,
    "LiLite152NativeBackBody": 0x10116d80c,
    "LiLite152NativeBackWitness": 0x10117D8EC,
    "LiLite152EraseView": 0x102B32AD4,
    "LiLite152AnyViewWitnessGOT": 0x10372F0C8,
}


def relative(offset, previous, current):
    return offset, pack("<i", previous - offset).hex(), pack("<i", current - offset).hex()


# SwiftUI allocates and destroys the returned value using the associated Body type.
# Keep the original native body's separate specialization (0x2C005E0) untouched so
# it can be erased with its own metadata. The low bit on the resilient View requirement
# distinguishes the mangled type reference from a callable witness.
HOME_BUTTON = (
    (0x116DDCC, "90feff17", pack("<I", 0x14000000 | ((HOME_ENTRY - 0x10116DDCC) // 4)).hex()),
    relative(0x2C003B8, NATIVE_BODY_TYPE + 1, ANY_VIEW_TYPE + 1),  # View.Body
    relative(0x2DDDA60, NATIVE_BODY_TYPE, ANY_VIEW_TYPE),  # underlying type of the opaque Body
    relative(0x2DDDA64, 0x30564EC, HOME_ENTRY - 0x100000000 + 0xCC),  # opaque Body: View
    relative(0x33B54D4, NATIVE_BODY_TYPE, ANY_VIEW_TYPE),  # associated type reflection
)
