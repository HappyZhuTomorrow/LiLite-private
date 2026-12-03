// PlaybackPanels has finished building the thread binding in x21. d8 is the
// original detent in presentation points, including the page's bottom inset.
.section .lilite_reply_height,"ax",@progbits
.p2align 2
.global LiLite155WriteReplyHeight
LiLite155WriteReplyHeight:
    str d8, [x21, #0x18]
    ldr w9, [x19, #0x250]      // Resolved PlayerPageLayout (stacked = 0)
    cbnz w9, .Ldone
    stp x20, x30, [sp, #-32]!

    // Read the same binding that presents the thread. Opening or reopening it
    // invalidates this layout; scrolling with the sheet closed observes no fold.
    mov x2, x21
    add x8, sp, #16
    bl LiLite155ReplyIsPresented
    ldrb w9, [sp, #16]
    cbz w9, .Lrestore

    adrp x0, LiLite155FoldStateCache
    add x0, x0, :lo12:LiLite155FoldStateCache
    adrp x1, LiLite155FoldStateType
    add x1, x1, :lo12:LiLite155FoldStateType
    bl _LiLite150ResolveType
    ldrsw x9, [x26, #0xb8]    // PlaybackPanels.__fold
    add x20, x24, x9
    add x8, sp, #16
    bl _LiLite150StateGet
    ldr x20, [sp, #16]
    bl LiLite155PanelLift       // Includes both shrinking and lifting the paused header
    str d0, [sp, #16]
    bl LiLite155ReleaseX20
    ldr d0, [sp, #16]
    mov x20, x24
    mov x0, x26
    bl LiLite155PresentationPoints
    fadd d0, d8, d0
    str d0, [x21, #0x18]
.Lrestore:
    ldp x20, x30, [sp], #32
.Ldone:
    ret
