// Build 77's PlayerPageHeaderButtons View.body witness. Its original compiler-generated
// body still creates the Back button and reads the player chrome through Observation.
// Erase that actual native body before handing its owned result to the Swift header.
.section .lilite_home,"ax",@progbits
.p2align 2
.global LiLite152PlayerHomeHeader
LiLite152PlayerHomeHeader:
    stp     x29, x30, [sp, #-64]!
    mov     x29, sp
    stp     x19, x20, [x29, #16]
    stp     x21, x22, [x29, #32]
    mov     x19, x8                     // caller's uninitialized AnyView result
    adrp    x0, LiLite152NativeHeaderCache
    add     x0, x0, :lo12:LiLite152NativeHeaderCache
    adrp    x1, LiLite152NativeHeaderRef
    add     x1, x1, :lo12:LiLite152NativeHeaderRef
    bl      _LiLite150ResolveType
    mov     x21, x0                     // actual concrete Back view metadata
    ldur    x9, [x21, #-8]
    ldr     x9, [x9, #64]               // value witness size
    add     x9, x9, #15
    and     x9, x9, #-16
    sub     sp, sp, x9
    mov     x8, sp
    bl      LiLite152NativeBackBody     // Swift self in x20, indirect concrete result in x8
    bl      LiLite152NativeBackWitness
    mov     x2, x0
    mov     x1, x21
    mov     x0, sp
    bl      LiLite152EraseView          // takes the native view, sole owned AnyView in x0
    mov     sp, x29
    str     x0, [sp, #48]
    ldr     x8, [x20]                  // PlayerChromeVisibility
    ldrb    w1, [x8, #16]              // value observed by NativeBackBody above
    ldr     d0, [x20, #8]              // headroom for this playback page
    add     x0, sp, #48
    mov     x2, x19
    adrp    x16, LiLite152HeaderGOT
    ldr     x16, [x16, :lo12:LiLite152HeaderGOT]
    blr     x16                         // consumes Back and initializes AnyView in x2
    ldp     x21, x22, [sp, #32]
    ldp     x19, x20, [sp, #16]
    ldp     x29, x30, [sp], #64
    ret

// Associated conformance of the private header's new erased Body.
.org 0xc0
.global LiLite152AnyViewWitness
LiLite152AnyViewWitness:
    adrp    x8, LiLite152AnyViewWitnessGOT
    ldr     x0, [x8, :lo12:LiLite152AnyViewWitnessGOT]
    ret

// Swift symbolic reference for an opaque type's conformance accessor, matching
// the original header descriptor. The old record remains usable for the Back view.
.global LiLite152AnyViewConformanceRef
LiLite152AnyViewConformanceRef:
    .byte 0xff, 0x09
    .long LiLite152AnyViewWitness - .
    .byte 0
    .p2align 2, 0
