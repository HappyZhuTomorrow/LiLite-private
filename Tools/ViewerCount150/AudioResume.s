// LiLite 1.0.50 (75), MPVCore's serial video-rebind operation.
// Input: x0 = x22 = live mpv handle, x1 = hwdec name, w2 = enable video,
// d8 = effective playback rate, d11 = original exact-seek target or -1.
// Return the target for the first rebind in d0; keep d11 for the original retry.
.section .lilite_resume,"ax",@progbits
.p2align 2
.global LiLite150AudioResume
LiLite150AudioResume:
    // The 1.0.50 mpv_handle holds its MPContext at +0x48. Our zero-initialized
    // one-shot byte follows the original 0x500-byte MPContext allocation.
    // Each newer rebind supersedes any previous handoff for this player.
    ldr     x9, [x22, #0x48]
    add     x9, x9, #0x500
    stlrb   wzr, [x9]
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
    ldr     x9, [x22, #0x48]
    add     x9, x9, #0x500
    mov     w10, #1
    stlrb   w10, [x9]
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

// Called exactly where handle_playback_restart changes video READY to PLAYING.
// The mpv core thread owns the clock; the rebind queue only touches the byte.
.section .lilite_clock,"ax",@progbits
.p2align 2
.global LiLite150ResumeClock
LiLite150ResumeClock:
    add     x9, x19, #0x500
    ldarb   w8, [x9]
    cbz     w8, .Lready
.Ltake:
    ldaxrb  w8, [x9]
    cbz     w8, .Llost
    stlxrb  w10, wzr, [x9]
    cbnz    w10, .Ltake

    ldr     w8, [x19, #0x294]          // audio_status == STATUS_PLAYING
    cmp     w8, #2
    b.ne    .Lready
    ldrb    w8, [x19, #0x298]          // restart_complete
    cbz     w8, .Lready
    ldrb    w8, [x19, #0x2d4]          // hrseek_active
    cbnz    w8, .Lready
    ldrb    w8, [x19, #0x3b5]          // paused
    cbnz    w8, .Lready
    ldr     w8, [x19, #0x398]          // a new seek is queued
    cbnz    w8, .Lready
    ldr     x9, [x19, #0x210]          // ao_chain
    cbz     x9, .Lready
    ldr     x10, [x9, #0x50]           // written_audio_pts == last_out_pts
    tbnz    x10, #63, .Lready
    lsr     x8, x10, #52
    cmp     x8, #0x7ff
    b.eq    .Lready

    // write_video has already shifted the frame it just queued for display.
    // Use the next queued PTS when available; otherwise use video_pts.
    ldr     w8, [x19, #0x280]
    cmp     w8, #0
    b.le    .Lshown
    ldr     x8, [x19, #0x228]
    cbz     x8, .Lshown
    ldr     x11, [x8, #0x190]
    b       .Lpts
.Lshown:
    ldr     x11, [x19, #0x320]
.Lpts:
    tbnz    x11, #63, .Lready
    lsr     x8, x11, #52
    cmp     x8, #0x7ff
    b.eq    .Lready
    ldr     x8, [x19, #0x18]
    ldr     w9, [x8, #0x198]           // opts->audio_delay in media seconds
    ubfx    w8, w9, #23, #8
    cmp     w8, #0xff
    b.eq    .Lready
    fmov    s0, w9
    fcvt    d0, s0
    fmov    d1, x10
    fadd    d0, d1, d0
    fmov    d1, x11
    fsub    d0, d0, d1
    fmov    x8, d0
    ubfx    x8, x8, #52, #11
    cmp     x8, #0x7ff
    b.eq    .Lready
    // mpv's adjust_sync uses written_audio_pts + audio_delay - delay - v_pts.
    // Start that difference at zero, then let normal speed/PTS updates continue.
    str     d0, [x19, #0x300]
    b       .Lready
.Llost:
    clrex
.Lready:
    mov     w8, #2                      // displaced READY -> PLAYING assignment
    ret

// Global seeks and new media reset the entire mpv timeline. Do not apply the
// previous stream's rebind correction to a later video track.
.section .lilite_reset,"ax",@progbits
.p2align 2
.global LiLite150ResetResume
LiLite150ResetResume:
    strb    wzr, [x19, #0x298]          // original restart_complete = false
    add     x9, x19, #0x500
    stlrb   wzr, [x9]
    ret

// On the original retry path x0 is the second rebind's mpv result, and x22
// is the live mpv handle. A successful retry still needs its pending clock.
.section .lilite_retry,"ax",@progbits
.p2align 2
.global LiLite150FinishResumeRetry
LiLite150FinishResumeRetry:
    tbz     w0, #31, .Lrelease
    ldr     x9, [x22, #0x48]
    add     x9, x9, #0x500
    stlrb   wzr, [x9]
.Lrelease:
    b       LiLite150ReleaseX19          // original swift_release_x19 stub
