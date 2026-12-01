// Build 77's custom close has just staged the page and populated its root-only
// tabBarHold. Borrow its views and transition context, then replay release_x23.
.section .lilite_dock,"ax",@progbits
.p2align 2
.global LiLite152StageDock
LiLite152StageDock:
    str     x30, [sp, #-16]!
    adrp    x8, LiLite152TabBarHoldOffset
    ldr     x8, [x8, :lo12:LiLite152TabBarHoldOffset]
    ldr     x3, [x22, x8]
    cbz     x3, .Lrelease
    ldr     x0, [x20, #0x20]  // Travelling stage, which can be the player itself.
    ldr     x1, [x20, #0x38]  // Dim view removed on either commit or cancellation.
    mov     x2, x21            // UIViewControllerContextTransitioning
    ldr     x4, [x20, #0x10]  // The page actually mounted in this scene.
    adrp    x16, LiLite152DockReturnGOT
    ldr     x16, [x16, :lo12:LiLite152DockReturnGOT]
    blr     x16
.Lrelease:
    ldr     x30, [sp], #16
    b       LiLite152DockReleaseX23

// After UIKit reconciles the tab bar for the final controller, build 77
// normally adds a second opacity ramp. A return that showed the live dock can
// use the same no-fade completion path as Reduce Motion.
.org 0x80
.global LiLite152FinishDock
LiLite152FinishDock:
    str     x30, [sp, #-16]!
    bl      LiLite152ReduceMotion
    tbnz    w0, #0, .Lanswer
    mov     x0, x19            // Retained UITabBar from this hold's registry lookup.
    adrp    x16, LiLite152DockFinishGOT
    ldr     x16, [x16, :lo12:LiLite152DockFinishGOT]
    blr     x16
.Lanswer:
    ldr     x30, [sp], #16
    ret
