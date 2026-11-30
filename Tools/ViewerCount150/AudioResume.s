// LiLite 1.0.50 (75), MPVCore's serial video-rebind operation.
// Input: x0 = x22 = live mpv handle, x1 = hwdec name, w2 = enable video,
// d8 = effective playback rate, d11 = original exact-seek target or -1.
// Return the target for the first rebind in d0; keep d11 for the original retry.
.section .lilite_resume,"ax",@progbits
.p2align 2
.global LiLite150AudioResume
LiLite150AudioResume:
    fmov    d0, d11
    cbz     w2, .Lreturn
    fcmp    d11, #0
    b.lt    .Lreturn
    fcmp    d8, #0
    b.le    .Lreturn

    // A pause or stall may have occurred since the main-thread snapshot.
    stp     x1, x30, [sp, #-32]!
    adrp    x1, LiLite150CoreIdle
    add     x1, x1, :lo12:LiLite150CoreIdle
    mov     w2, #3                      // MPV_FORMAT_FLAG
    add     x3, sp, #16
    bl      LiLite150GetProperty
    cbnz    w0, .Loriginal
    ldr     w9, [sp, #16]
    cbnz    w9, .Loriginal

    mov     x0, x22
    adrp    x1, LiLite150AudioPTS
    add     x1, x1, :lo12:LiLite150AudioPTS
    mov     w2, #5                      // MPV_FORMAT_DOUBLE
    add     x3, sp, #16
    bl      LiLite150GetProperty
    cbnz    w0, .Loriginal
    ldr     x9, [sp, #16]
    tbnz    x9, #63, .Loriginal
    lsr     x9, x9, #52
    cmp     x9, #0x7ff                 // NaN or infinity
    b.eq    .Loriginal

    // The audio clock is running. Selecting the video stream uses the
    // current playback position; a second, whole-media seek flushes audio.
    fmov    d0, #-1.0
    b       .Lrestore
.Loriginal:
    fmov    d0, d11
.Lrestore:
    mov     x0, x22
    mov     w2, #1
    ldp     x1, x30, [sp], #32
.Lreturn:
    ret
