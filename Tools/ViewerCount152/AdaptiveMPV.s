// Only for the ordinary 1.0.52 (77) MPVCore entry points. These callbacks run
// inline on the same queues as the upstream methods they augment.
.section .lilite_abr_mpv,"ax",@progbits
.p2align 2
.global LiLite152ABRMPV
LiLite152ABRMPV:
    // startMPV has saved every argument and copied the PlayerModel into x24.
    str     x30, [sp, #-16]!
    mov     x0, x24
    adrp    x16, LiLite152ABRCaptureGOT
    ldr     x16, [x16, :lo12:LiLite152ABRCaptureGOT]
    blr     x16
    ldr     x30, [sp], #16
    mov     x0, #0                 // The displaced complete-metadata request.
    ret

.org 0x30
    // All six integer arguments and d0 remain in their native C ABI slots.
    // Supply the original function so Swift can scope its rewritten C string.
    mov     x7, x22                // MPVCore owning this live handle.
    adrp    x6, LiLite152MPVLoad
    add     x6, x6, :lo12:LiLite152MPVLoad
    adrp    x16, LiLite152ABRLoadGOT
    ldr     x16, [x16, :lo12:LiLite152ABRLoadGOT]
    br      x16

.org 0x50
    stp     x19, x30, [sp, #-32]!
    mov     x19, x0
    bl      LiLite152MPVWait
    str     x0, [sp, #16]
    mov     x1, x0                 // mpv_event; valid until this client's next wait.
    mov     x0, x19
    adrp    x2, LiLite152MPVGet
    add     x2, x2, :lo12:LiLite152MPVGet
    adrp    x3, LiLite152MPVSet
    add     x3, x3, :lo12:LiLite152MPVSet
    adrp    x4, LiLite152MPVFreeNode
    add     x4, x4, :lo12:LiLite152MPVFreeNode
    adrp    x16, LiLite152ABRPollGOT
    ldr     x16, [x16, :lo12:LiLite152ABRPollGOT]
    blr     x16
    ldr     x0, [sp, #16]
    ldp     x19, x30, [sp], #32
    ret

.org 0xb0
    // Unregister the session on MPVCore's serial queue before destroying handle.
    stp     x0, x30, [sp, #-16]!
    mov     x1, #0
    mov     x2, #0
    mov     x3, #0
    mov     x4, #0
    adrp    x16, LiLite152ABRPollGOT
    ldr     x16, [x16, :lo12:LiLite152ABRPollGOT]
    blr     x16
    ldp     x0, x30, [sp], #16
    b       LiLite152MPVDestroy
