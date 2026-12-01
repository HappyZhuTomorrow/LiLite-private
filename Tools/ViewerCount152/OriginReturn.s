// Build 77 MotionRouting.animator saves its page key after the interactive
// pop checks. The original from/to controllers still belong to UIKit.
.section .lilite_origin,"ax",@progbits
.p2align 2
.global LiLite152SelectOrigin
LiLite152SelectOrigin:
    cmp     x19, #2             // UINavigationController.Operation.pop
    b.ne    .Lstore
    str     x30, [sp, #-16]!
    mov     x0, x21             // UINavigationController
    mov     x1, x25             // Actual outgoing video
    mov     x2, x28             // Actual destination
    adrp    x16, LiLite152OriginMotionGOT
    ldr     x16, [x16, :lo12:LiLite152OriginMotionGOT]
    blr     x16
    mov     x25, x0
    ldr     x30, [sp], #16
.Lstore:
    stur    x25, [x29, #-0xa0] // Replay original spill used by all animator lookups.
    ret
