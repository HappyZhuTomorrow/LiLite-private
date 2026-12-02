"""The SwiftUI video-page header in the official 1.0.54 (79) executable."""

from struct import pack

HOME_ENTRY = 0x103594600
ANY_VIEW_TYPE = 0x2F9B486  # 02 + relative reference to SwiftUI.AnyView's descriptor
NATIVE_BODY_TYPE = 0x307C2DE
HOME_SYMBOLS = {
    "LiLite152HeaderGOT": 0x103760668,
    "LiLite152NativeHeaderCache": 0x103835518,
    "LiLite152NativeHeaderRef": 0x102C24C10,
    "LiLite152NativeBackBody": 0x10117c728,
    "LiLite152NativeBackWitness": 0x10118C7E8,
    "LiLite152EraseView": 0x102B5645C,
    "LiLite152AnyViewWitnessGOT": 0x10375CDC0,
}


def relative(offset, previous, current):
    return offset, pack("<i", previous - offset).hex(), pack("<i", current - offset).hex()


# SwiftUI allocates and destroys the returned value using the associated Body type.
# Keep the original native body's separate specialization (0x2C24C10) untouched so
# it can be erased with its own metadata. The low bit on the resilient View requirement
# distinguishes the mangled type reference from a callable witness.
HOME_BUTTON = (
    (0x117CCE8, "90feff17", pack("<I", 0x14000000 | ((HOME_ENTRY - 0x10117CCE8) // 4)).hex()),
    relative(0x2C24A08, NATIVE_BODY_TYPE + 1, ANY_VIEW_TYPE + 1),  # View.Body
    relative(0x2E047A8, NATIVE_BODY_TYPE, ANY_VIEW_TYPE),  # underlying type of the opaque Body
    relative(0x2E047AC, 0x307D8A2, HOME_ENTRY - 0x100000000 + 0xCC),  # opaque Body: View
    relative(0x33E0AB0, NATIVE_BODY_TYPE, ANY_VIEW_TYPE),  # associated type reflection
)
