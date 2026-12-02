// LiLite ordinary video detail, ArchiveMetadata.trailing.
// The caller has just copied the displayed Video into the row register and initialized
// every preceding stored property. The original trailing value was nil.
.ifdef LILITE_DETAIL_ROW_X25
row     .req x25
.set DETAIL_METADATA, 0x90
.else
row     .req x26
.set DETAIL_METADATA, 0x98
.endif

.text
.p2align 2
.globl _LiLite150DetailRow
_LiLite150DetailRow:
    stp     x20, x30, [sp, #-32]!

    // Read the selected part through the page's own State<Int64?> getter.
    // x19 is the detail builder's frame. The offset of DetailView.__cid
    // is loaded from the runtime field table, just as the page does.
    ldr     x8, [x19, #DETAIL_METADATA]
    ldrsw   x9, [x8, #0xa8]
    ldr     x20, [x19, #0x110]
    add     x20, x20, x9
    adrp    x0, _LiLite150CIDStateCache
    add     x0, x0, :lo12:_LiLite150CIDStateCache
    adrp    x1, _LiLite150CIDStateTypeRef
    add     x1, x1, :lo12:_LiLite150CIDStateTypeRef
    bl      _LiLite150ResolveType
    add     x8, sp, #16
    bl      _LiLite150StateGet

    ldrb    w9, [sp, #24]
    cbnz    w9, LdefaultPart
    ldr     x1, [sp, #16]
    b       LcheckCID

LdefaultPart:
    // Before the first selection is available use the displayed Video.cid.
    // Both this and State.wrappedValue use the Int64? payload/tag layout.
    ldrb    w9, [row, #0x278]
    cbnz    w9, Lempty
    ldr     x1, [row, #0x270]

LcheckCID:
    cmp     x1, #0
    b.le    Lempty
    add     x0, row, #0x180            // borrowed Video.bvid (Swift String)
    add     x2, row, #0x2a8            // uninitialized AnyView? destination
    bl      _LiLite150WriteOnlineView
    b       Ldone

Lempty:
    str     xzr, [row, #0x2a8]         // the official Optional<AnyView>.none
Ldone:
    ldp     x20, x30, [sp], #32
    ret

// The app's additional binding is resolved by dyld. Like a normal arm64
// symbol stub, tail-call its value while retaining the caller's return link.
_LiLite150WriteOnlineView:
    adrp    x16, _LiLite150ViewerGOT
    ldr     x16, [x16, :lo12:_LiLite150ViewerGOT]
    br      x16
