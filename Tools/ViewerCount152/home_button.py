"""The SwiftUI video-page header in the official 1.0.52 (77) executable."""

from struct import pack

HOME_ENTRY = 0x1034B8600
ANY_VIEW_TYPE = 0x2E9AACE  # 02 + relative reference to SwiftUI.AnyView's descriptor
NATIVE_BODY_TYPE = 0x2F7976C
HOME_SYMBOLS = {
    "LiLite152HeaderGOT": 0x10367DCF0,
    "LiLite152NativeHeaderCache": 0x10374BB28,
    "LiLite152NativeHeaderRef": 0x102B76A68,
    "LiLite152NativeBackBody": 0x101113564,
    "LiLite152NativeBackWitness": 0x1011235CC,
    "LiLite152EraseView": 0x102AA3C80,
    "LiLite152AnyViewWitnessGOT": 0x10367A598,
}


def relative(offset, previous, current):
    return offset, pack("<i", previous - offset).hex(), pack("<i", current - offset).hex()


# SwiftUI allocates and destroys the returned value using the associated Body type.
# Keep the original native body's separate specialization (0x2B76A68) untouched so
# it can be erased with its own metadata. The low bit on the resilient View requirement
# distinguishes the mangled type reference from a callable witness.
HOME_BUTTON = (
    (0x1113B24, "90feff17", pack("<I", 0x14000000 | ((HOME_ENTRY - 0x101113B24) // 4)).hex()),
    relative(0x2B76858, NATIVE_BODY_TYPE + 1, ANY_VIEW_TYPE + 1),  # View.Body
    relative(0x2D05324, NATIVE_BODY_TYPE, ANY_VIEW_TYPE),  # underlying type of the opaque Body
    relative(0x2D05328, 0x2F7AD0A, HOME_ENTRY - 0x100000000 + 0xCC),  # opaque Body: View
    relative(0x31B9B18, NATIVE_BODY_TYPE, ANY_VIEW_TYPE),  # associated type reflection
)
