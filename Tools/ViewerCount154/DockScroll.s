// Marker.begin has already selected a vertical scroll view and registered its pan.
// x19 is the touched list and x20 is Swift self. The caller owns the returned +1.
.section .lilite_dock_scroll,"ax",@progbits
.p2align 2
.global LiLite154ScrollOwner
LiLite154ScrollOwner:
    stp     x29, x30, [sp, #-32]!
    mov     x29, sp
    stp     x21, x22, [sp, #16]
    mov     x21, x0
    bl      LiLite154ScrollWeakLoad
    cbnz    x0, .Ldone
    mov     w0, #2                  // iOS platform, first system minimizing tab bar
    mov     w1, #26
    mov     w2, #0
    mov     w3, #0
    bl      LiLite154ScrollAvailable
    cbz     w0, .Lnone

    // A first install in a transition container can attach the probe to a
    // fallback view/window before navigationController.viewControllers.first exists.
    bl      LiLite154ScrollInstall
    mov     x0, x21
    bl      LiLite154ScrollWeakLoad
    cbz     x0, .Ldone
    mov     x22, x0
    bl      LiLite154ScrollNav
    cbz     x0, .Ldiscard
    bl      LiLite154ScrollTop
    cmp     x0, x22
    b.ne    .Ldiscard
    mov     x0, x22
    bl      LiLite154ScrollView
    cbz     x0, .Ldiscard
    mov     x2, x0
    mov     x0, x19
    bl      LiLite154ScrollDescendant
    tbz     w0, #0, .Ldiscard
    mov     x0, x22
    b       .Ldone

.Ldiscard:
    // Leave a fallback marker eligible to resolve again after this transition.
    mov     x0, x21
    mov     x1, #0
    bl      LiLite154ScrollWeakAssign
    mov     x0, x22
    bl      LiLite154ScrollRelease
.Lnone:
    mov     x0, #0
.Ldone:
    ldp     x21, x22, [sp, #16]
    ldp     x29, x30, [sp], #32
    ret
