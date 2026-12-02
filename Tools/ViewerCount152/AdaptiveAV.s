// Each audited build supplies its changeQuality async-frame offsets.
.ifndef LiLiteManualVideoOffset
.set LiLiteManualVideoOffset, 0xb7
.endif
.ifndef LiLiteQualityResultOffset
.set LiLiteQualityResultOffset, 0x208
.endif
.ifndef LiLiteQualityModelOffset
.set LiLiteQualityModelOffset, 0xb20
.endif
.section .lilite_abr_av,"ax",@progbits
.p2align 2
.global LiLite152AVURL
LiLite152AVURL:
    str     x30, [sp, #-16]!
    mov     x1, x0                  // Owned result of Foundation.URL._bridgeToObjectiveC()
    ldr     x0, [x22, #LiLiteQualityModelOffset]       // changeQuality's retained PlayerModel
    adrp    x16, LiLite152AVMasterGOT
    ldr     x16, [x16, :lo12:LiLite152AVMasterGOT]
    blr     x16                     // returns one owned NSURL, including on fallback
    mov     x20, x0                 // original instruction at the audited initWithURL: site
    ldr     x30, [sp], #16
    ret

.org 0x30
.global LiLite152ManualEnter
LiLite152ManualEnter:
    ldrb    w8, [x22, #LiLiteManualVideoOffset]        // manualVideo flag stored by changeQuality before main actor hop
    cbz     w8, .Ljoin
    str     x30, [sp, #-16]!
    ldr     x0, [x22, #LiLiteQualityModelOffset]
    mov     w1, #0
    adrp    x16, LiLite152ManualQualityGOT
    ldr     x16, [x16, :lo12:LiLite152ManualQualityGOT]
    blr     x16
    ldr     x30, [sp], #16
.Ljoin:
    add     x0, x22, #LiLiteQualityResultOffset         // original local result buffer
    ret

.org 0x60
.global LiLite152QualityMode
LiLite152QualityMode:
    // The private menu uses -QN for automatic, and bit 30 when explicitly
    // leaving automatic for the already selected QN. Decode only in this
    // specific quality menu's Task, before any value is passed to the host.
    cmp     x0, #0
    cset    w2, ge                  // stock manualVideo flag
    cneg    x0, x0, lt
    bic     x0, x0, #0x40000000
    ret

.org 0x80
.global LiLite152QualityAction
LiLite152QualityAction:
    // C args: borrowed PlayerModel, ObservedObject identity, tagged quality.
    // Supply the original picker setter with &QN, identity and the model.
    stp     x29, x30, [sp, #-32]!
    mov     x29, sp
    str     x2, [sp, #16]
    mov     x4, x0
    mov     x3, x1
    add     x0, sp, #16
    bl      LiLite152StockQualitySetter
    ldp     x29, x30, [sp], #32
    ret

.macro quality_body name, cache, ref, native, witness, panel
.global \name
\name:
    stp     x29, x30, [sp, #-64]!
    mov     x29, sp
    stp     x19, x20, [sp, #16]
    stp     x21, x22, [sp, #32]
    mov     x19, x8
    adrp    x0, \cache
    add     x0, x0, :lo12:\cache
    adrp    x1, \ref
    add     x1, x1, :lo12:\ref
    bl      _LiLite150ResolveType
    mov     x21, x0
    ldur    x9, [x0, #-8]
    ldr     x9, [x9, #64]
    add     x9, x9, #15
    and     x9, x9, #-16
    sub     sp, sp, x9
    mov     x8, sp
    ldp     x0, x1, [x20]          // stock ObservedObject identity, PlayerModel
    bl      \native
    bl      \witness
    mov     x2, x0
    mov     x1, x21
    mov     x0, sp
    bl      LiLite152EraseView
    mov     sp, x29
    str     x0, [sp, #48]
    add     x0, sp, #48            // owned native view for unsupported sources
    ldp     x2, x1, [x20]         // raw ObservedObject identity, model
    adr     x3, LiLite152QualityAction
    mov     x4, x19
    mov     w5, #\panel
    adrp    x16, LiLite152QualityMenuGOT
    ldr     x16, [x16, :lo12:LiLite152QualityMenuGOT]
    blr     x16
    ldp     x21, x22, [sp, #32]
    ldp     x19, x20, [sp, #16]
    ldp     x29, x30, [sp], #64
    ret

.endm

.org 0xc0
quality_body LiLite152QualityBody, LiLite152QualityBodyCache, LiLite152QualityBodyRef, LiLite152StockQualityBody, LiLite152StockQualityWitness, 0

.org 0x180
quality_body LiLite152QualityPanel, LiLite152PanelBodyCache, LiLite152PanelBodyRef, LiLite152StockPanelBody, LiLite152StockPanelWitness, 1

// Build 77 shares the ForEach<[Int]> content builder between video and audio.
// Only the video row's known closure gains an extra choice.
.org 0x240
LiLite152MoreChoices:
    adrp    x9, LiLite152MoreVideoRow
    add     x9, x9, :lo12:LiLite152MoreVideoRow
    cmp     x19, x9
    b.ne    .Larray
    str     x30, [sp, #-16]!
    mov     x0, x28                  // PlayerModel
    mov     w1, #0
    sub     x2, x29, #0x58           // Owned [Int] result; modify only this display copy.
    bl      .Lmore
    ldr     x30, [sp], #16
.Larray:
    ldur    x23, [x29, #-0x58]
    ret

.org 0x280
LiLite152MoreSelected:
    ldr     x9, [sp]                 // current fixed QN from Published subscript
    stp     x9, x30, [sp, #-16]!
    mov     x0, x21                  // PlayerModel
    mov     w1, #1
    mov     x2, #0
    bl      .Lmore
    ldp     x21, x30, [sp], #16
    cbz     w0, .Lselected
    cmp     x20, #0                 // auto row uses -initialQN
    mov     x9, #-1
    csel    x21, x20, x9, lt
.Lselected:
    ret

.org 0x2c0
LiLite152MoreRowName:
    tbz     x0, #63, .LnativeName
    movz    x0, #0x87e8
    movk    x0, #0xe5aa, lsl #16
    movk    x0, #0xa88a, lsl #32    // UTF-8 "自动"
    movz    x1, #0xe600, lsl #48
    ret
.LnativeName:
    b       LiLite152QualityName

.org 0x300
LiLite152MoreTitle:
    stp     x29, x30, [sp, #-48]!
    mov     x29, sp
    str     x0, [sp, #32]           // Original QN in case native title is needed.
    mov     x0, x20                 // PlayerModel
    mov     w1, #2
    add     x2, sp, #16             // Uninitialized owned Swift String result.
    bl      .Lmore
    cbz     w0, .LstockTitle
    ldp     x0, x1, [sp, #16]
    ldp     x29, x30, [sp], #48
    ret
.LstockTitle:
    ldr     x0, [sp, #32]
    ldp     x29, x30, [sp], #48
    b       LiLite152QualityName
.Lmore:
    adrp    x16, LiLite152MoreQualityGOT
    ldr     x16, [x16, :lo12:LiLite152MoreQualityGOT]
    br      x16

.org 0x350
LiLite152MoreTap:
    tbz     x21, #63, .Lcompare
    stp     x8, x30, [sp, #-16]!
    mov     x0, x24                 // PlayerModel before creating the normal async Task.
    mov     w1, #1
    adrp    x16, LiLite152ManualQualityGOT
    ldr     x16, [x16, :lo12:LiLite152ManualQualityGOT]
    blr     x16
    ldp     x8, x30, [sp], #16
.Lcompare:
    cmp     x21, x8
    ret
