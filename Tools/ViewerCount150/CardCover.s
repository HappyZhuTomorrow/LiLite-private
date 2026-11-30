// Stage the cover once, while the returning list is in place and before the
// first drag or spring pose. The stock pop still owns every view and animator.
.section .lilite_card,"ax",@progbits
.p2align 2
.global LiLite150StageCardCover
LiLite150StageCardCover:
    sub     sp, sp, #128
    stp     x19, x30, [sp, #96]
    str     x21, [sp, #112]
    mov     x19, x0                    // ZoomScene.init(closing:)
    ldrb    w8, [x19, #0x140]         // No visible, measured player hero.
    cbnz    w8, .Ldone
    ldr     x0, [x19, #0x18]          // The returning list, under the stage.
    bl      LiLite150LayoutIfNeeded
    adrp    x8, LiLite150OriginOffset
    ldr     x8, [x8, :lo12:LiLite150OriginOffset]
    ldr     x20, [x22, x8]            // CardZoomTransition.origin
    ldr     x0, [x19, #0x28]          // Ground coordinate space.
    mov     w1, #1                     // Same cover image provider as opening.
    add     x8, sp, #16                // Optional<ZoomSource> (80 bytes)
    bl      LiLite150CardSource
    ldr     x21, [sp, #88]            // nil source=1, valid source image=nil/UIImage
    cmp     x21, #1
    b.eq    .Ldone
    mov     x6, x21
    mov     x7, xzr
    cbnz    x21, .Linstall

    // Some covers lack an image provider. Only their live, matching marker
    // is eligible for a list snapshot. The framework checks its coordinates.
    adrp    x8, LiLite150CoverMarkerOffset
    ldr     x8, [x8, :lo12:LiLite150CoverMarkerOffset]
    add     x0, x20, x8
    bl      LiLite150WeakLoadStrong
    cbz     x0, .Ldone
    mov     x21, x0
    mov     x6, xzr
    mov     x7, x0

.Linstall:
    ldp     x0, x1, [x19, #0x10]      // page, under
    ldr     x2, [x19, #0x20]          // stage (may be page itself)
    add     x3, sp, #48                // source.cover
    add     x4, x19, #0x120           // measured hero in home coordinates
    add     x5, sp, #16                // source.frame
    ldr     x8, [x19, #0x38]
    str     x8, [sp]                   // dim, removed on both finish and cancel
    adrp    x16, LiLite150CardCoverGOT
    ldr     x16, [x16, :lo12:LiLite150CardCoverGOT]
    blr     x16
    mov     x0, x21                    // balance the borrowed image or marker
    bl      LiLite150ObjCRelease

.Ldone:
    mov     x0, x19
    mov     x20, x0                    // displaced mov x20, x0
    ldr     x21, [sp, #112]
    ldp     x19, x30, [sp, #96]
    add     sp, sp, #128
    ret
