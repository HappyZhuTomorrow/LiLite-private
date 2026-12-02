// Enter the stock mpv eligibility path from a foreground ordinary video.
// Both callers have already saved the nonvolatile registers used below.
.section .lilite_media,"ax",@progbits
.p2align 2
.global LiLite155MediaPublish
LiLite155MediaPublish:
    mov x19, x0             // Engine and its protocol witness
    mov x21, x1
    mov x0, #0              // Complete Swift metadata request
    b LiLite155PublishMPV

.org 0x20
.global LiLite155MediaRoute
LiLite155MediaRoute:
    tbz w26, #0, .Lforeground
    adrp x8, LiLite155AVPlayerClass
    b LiLite155RouteAV
.Lforeground:
    mov x0, #0
    b LiLite155RouteMPV
