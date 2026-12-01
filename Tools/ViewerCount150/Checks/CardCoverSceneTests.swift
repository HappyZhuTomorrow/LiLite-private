import UIKit

@MainActor
private final class NextDisplayFrame: NSObject {
    private let continuation: CheckedContinuation<Void, Never>

    init(_ continuation: CheckedContinuation<Void, Never>) {
        self.continuation = continuation
    }

    @objc func fire(_ link: CADisplayLink) {
        link.invalidate()
        continuation.resume()
    }

    static func wait() async {
        await withCheckedContinuation { continuation in
            let target = NextDisplayFrame(continuation)
            let link = CADisplayLink(target: target, selector: #selector(NextDisplayFrame.fire(_:)))
            link.preferredFramesPerSecond = 60
            link.add(to: .main, forMode: .common)
        }
    }
}

// A real window is needed to exercise list snapshots, presentation layers and display links.
@main
@MainActor
final class CardCoverTestApp: UIResponder, UIApplicationDelegate {
    func application(_ application: UIApplication, configurationForConnecting session: UISceneSession,
                     options: UIScene.ConnectionOptions) -> UISceneConfiguration {
        let configuration = UISceneConfiguration(name: nil, sessionRole: session.role)
        configuration.delegateClass = CardCoverTestScene.self
        return configuration
    }
}

@MainActor
final class CardCoverTestScene: UIResponder, UIWindowSceneDelegate {
    var window: UIWindow?
    private var lowestTargetRatio = 1.0
    private var lowestNeighborRatio = 1.0
    private var lowestSurfaceRatio = 1.0
    private var formerProbeReport: String?

    func scene(_ scene: UIScene, willConnectTo session: UISceneSession, options: UIScene.ConnectionOptions) {
        guard let scene = scene as? UIWindowScene else { return }
        let window = UIWindow(windowScene: scene)
        let controller = UIViewController()
        window.rootViewController = controller
        self.window = window
        window.makeKeyAndVisible()
        Task { @MainActor in
            let result: String
            do {
                #if PLAYER_NAVIGATION
                try await HomeButtonChecks.run(in: controller)
                try await OriginNavigationChecks.run(in: controller)
                try await SwiftUIOriginChecks.run(in: controller)
                try await ItemOriginChecks.run(in: controller)
                try await OriginTransitionChecks.run()
                try await DockReturnChecks.run(in: controller)
                #endif
                try await exercise(in: controller.view, sharedStage: true, fromMarker: false,
                                   ending: .commit(extraFrames: 0), latePlayerSurface: true)
                for sharedStage in [false, true] {
                    for fromMarker in [false, true] {
                        for ending in [Ending.commit(extraFrames: 0), .commit(extraFrames: 2), .cancel] {
                            try await exercise(in: controller.view, sharedStage: sharedStage,
                                               fromMarker: fromMarker, ending: ending)
                        }
                        if !fromMarker {
                            try await exercise(in: controller.view, sharedStage: sharedStage,
                                               fromMarker: false, ending: .sourceScrolled)
                        }
                    }
                }
                result = String(format: "PASS: minimum target/reference %.3f; minimum neighbor/reference %.3f; minimum cover luminance with late player surface %.3f. Stage fade, removal, live badge and cancellation passed",
                                lowestTargetRatio, lowestNeighborRatio, lowestSurfaceRatio)
                    + (formerProbeReport.map { "\nFormer probe: " + $0 } ?? "")
            } catch {
                result = "FAIL: \(error)" + (formerProbeReport.map { "\nFormer probe: " + $0 } ?? "")
            }
            try! result.write(to: URL(fileURLWithPath: NSTemporaryDirectory()).appendingPathComponent("card-cover-result"),
                              atomically: true, encoding: .utf8)
        }
    }

    private struct Failure: Error, CustomStringConvertible { let description: String }
    private enum Ending { case commit(extraFrames: Int), cancel, sourceScrolled }

    private func pixel(in view: UIView, at point: CGPoint, presented: Bool = false) -> [UInt8] {
        var bytes = [UInt8](repeating: 0, count: 4)
        bytes.withUnsafeMutableBytes { data in
            let ctx = CGContext(data: data.baseAddress, width: 1, height: 1, bitsPerComponent: 8,
                                bytesPerRow: 4, space: CGColorSpace(name: CGColorSpace.sRGB)!,
                                bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
            ctx.translateBy(x: -point.x, y: -point.y)
            let layer = presented ? (view.layer.presentation() ?? view.layer) : view.layer
            layer.render(in: ctx)
        }
        return bytes
    }

    private func exercise(in root: UIView, sharedStage: Bool, fromMarker: Bool, ending: Ending,
                          latePlayerSurface: Bool = false) async throws {
        let full = CGRect(x: 0, y: 0, width: 280, height: 400)
        var cover = CGRect(x: 70, y: 125, width: 140, height: 80)
        var hero = CGRect(x: 0, y: 75, width: 280, height: 180)
        var card = CGRect(x: 70, y: 125, width: 140, height: 120)
        if latePlayerSurface {
            cover.size.height = 105
            hero.size.height = hero.width * 9 / 16
            hero.origin.y = cover.midY - hero.height / 2
            card.size.height = cover.height + 44
        }
        // Keep a neighboring list cell in its own gutter. None of the host's
        // page poses, including the untransformed shared stage, can cover it.
        let gutter: CGFloat = 36
        let canvas = UIView(frame: CGRect(x: 0, y: 0, width: full.width + gutter, height: full.height))
        let ground = UIView(frame: full.offsetBy(dx: gutter, dy: 0)), under = UIView(frame: full), dim = UIView(frame: full)
        let page = UIView(frame: full), stage = sharedStage ? page : UIView(frame: full)
        let fixture = UIView(frame: cover)
        root.addSubview(canvas)
        canvas.addSubview(ground)
        defer { canvas.removeFromSuperview() }
        ground.addSubview(under)
        under.backgroundColor = .green
        let neighborCell = UIView(frame: CGRect(x: -32, y: cover.midY - 20, width: 24, height: 40))
        neighborCell.backgroundColor = .green
        under.addSubview(neighborCell)
        let cellBackground = UIView(frame: cover)
        cellBackground.backgroundColor = .black
        under.addSubview(cellBackground)
        fixture.backgroundColor = .blue
        under.addSubview(fixture)
        let badge = UIView(frame: CGRect(x: 8, y: 58, width: 24, height: 14))
        badge.backgroundColor = .white
        let stripe = UIView(frame: CGRect(x: 100, y: 0, width: 40, height: cover.height))
        stripe.backgroundColor = .yellow
        fixture.addSubview(stripe)
        fixture.addSubview(badge)
        let marker = UIView(frame: cover)
        under.addSubview(marker)
        ground.addSubview(dim)
        ground.addSubview(stage)
        if !sharedStage { stage.addSubview(page) }
        page.backgroundColor = .red
        let clip = UIView(frame: full)
        clip.backgroundColor = .black
        stage.mask = clip
        badge.isHidden = true
        let image = UIGraphicsImageRenderer(size: cover.size).image { fixture.layer.render(in: $0.cgContext) }
        badge.isHidden = false
        func pointer<T: AnyObject>(_ object: T) -> UnsafeRawPointer {
            UnsafeRawPointer(Unmanaged.passUnretained(object).toOpaque())
        }
        try await Task.sleep(for: .milliseconds(120))
        beginCardCover(pointer(page), pointer(under), pointer(stage), &cover, &hero, &card,
                       fromMarker ? nil : pointer(image), fromMarker ? pointer(marker) : nil, pointer(dim))
        guard page.subviews.count == 1 else { throw Failure(description: "Did not create the cover (marker=\(fromMarker))") }

        // Apply the same clip used by the host. The shared-stage layout stores that clip
        // in page-local coordinates after its own transform. Sample real composited pixels.
        func pose(_ p: CGFloat, horizontalOffset: CGFloat = 0) {
            let landingScale = max(cover.width / hero.width, cover.height / hero.height)
            let s = 1 + (landingScale - 1) * p
            page.transform = CGAffineTransform(scaleX: s, y: s)
            page.center = CGPoint(x: full.midX + horizontalOffset, y: hero.midY + s * (full.midY - hero.midY))
            let world = CGRect(x: card.minX * p + horizontalOffset, y: card.minY * p,
                               width: full.width + p * (card.width - full.width),
                               height: full.height + p * (card.height - full.height))
            clip.frame = stage.convert(world, from: ground)
        }
        func settle() async throws { try await Task.sleep(for: .milliseconds(140)) }
        let center = CGPoint(x: cover.midX, y: cover.midY)
        pose(0)
        try await settle()
        guard pixel(in: ground, at: center)[0] > 240 else { throw Failure(description: "Video hidden at start") }
        pose(0.47)
        try await settle()
        let middle = pixel(in: ground, at: center)
        guard middle[0] > 45, middle[2] > 45, middle[1] < 18 else {
            throw Failure(description: "Missing mid-close overlap: \(middle), shared=\(sharedStage), marker=\(fromMarker)")
        }
        pose(0)
        try await settle()
        let cancelled = pixel(in: ground, at: center)
        guard cancelled[0] > 240, cancelled[2] < 12 else { throw Failure(description: "Cover stuck after reversal") }
        if case .cancel = ending {
            page.transform = .identity
            page.frame = full
            stage.mask = nil
            if !sharedStage {
                ground.addSubview(page)
                stage.removeFromSuperview()
            }
            dim.removeFromSuperview()
            under.removeFromSuperview()
            for _ in 0..<3 { await NextDisplayFrame.wait() }
            let video = pixel(in: ground, at: center)
            guard page.subviews.isEmpty, video[0] > 240, video[2] < 12 else {
                throw Failure(description: "Canceled pop retained cover or altered video")
            }
            return
        }
        if case .sourceScrolled = ending {
            fixture.removeFromSuperview()
            marker.removeFromSuperview()
            let replacement = UIView(frame: cover)
            replacement.backgroundColor = .cyan
            under.addSubview(replacement)
            // A missing origin uses the host's shallow 0.86x recede, well away
            // from the original card. A reused cell must never get its old cover.
            let fallback = UIViewPropertyAnimator(duration: 0.17, curve: .linear) {
                page.transform = CGAffineTransform(scaleX: 0.86, y: 0.86)
                page.center = CGPoint(x: full.midX, y: full.midY)
                let smaller = full.insetBy(dx: full.width * 0.07, dy: full.height * 0.07)
                clip.frame = stage.convert(smaller, from: ground)
                stage.alpha = 0
            }
            var ended = false
            fallback.addCompletion { _ in ended = true }
            fallback.startAnimation()
            for _ in 0..<90 {
                await NextDisplayFrame.wait()
                if ended { break }
            }
            guard ended else { throw Failure(description: "Original fallback transition did not finish") }
            await NextDisplayFrame.wait()
            let visible = pixel(in: ground, at: center, presented: true)
            guard visible[1] > 240, visible[2] > 240 else {
                throw Failure(description: "Missing source installed stale artwork over reused cell: \(visible)")
            }
            dim.removeFromSuperview()
            stage.removeFromSuperview()
            for _ in 0..<3 { await NextDisplayFrame.wait() }
            guard under.subviews.elementsEqual([neighborCell, cellBackground, replacement], by: { $0 === $1 }) else {
                throw Failure(description: "Reused cell retained a cover after the fallback")
            }
            return
        }
        pose(1)
        try await settle()
        for x in [cover.minX + 4, cover.midX, cover.maxX - 4] {
            let sample = CGPoint(x: x, y: cover.midY)
            let actual = pixel(in: ground, at: sample), expected = pixel(in: under, at: sample)
            guard zip(actual, expected).allSatisfy({ abs(Int($0) - Int($1)) < 6 }) else {
                throw Failure(description: "Card and moving image do not match at landing: \(actual) / \(expected)")
            }
        }
        guard case .commit(let extraFrames) = ending else { return }
        let neighbor = neighborCell.convert(CGPoint(x: neighborCell.bounds.midX, y: neighborCell.bounds.midY), to: canvas)
        let formerProbe = CGPoint(x: 30, y: center.y)
        let reference = pixel(in: ground, at: center, presented: true)
        let neighborReference = pixel(in: canvas, at: neighbor, presented: true)
        let formerReference = pixel(in: ground, at: formerProbe, presented: true)
        // Compare the settled thumbnail at a blue patch, its center and the yellow stripe.
        func luminance(at point: CGPoint) -> Double {
            let rgba = pixel(in: ground, at: point, presented: true)
            return 0.2126 * Double(rgba[0]) + 0.7152 * Double(rgba[1]) + 0.0722 * Double(rgba[2])
        }
        let probes = [cover.minX + 12, cover.midX, cover.maxX - 12].map { CGPoint(x: $0, y: center.y) }
        let referenceLuma = latePlayerSurface ? probes.map(luminance) : []
        let caseName = "shared=\(sharedStage) marker=\(fromMarker) late=\(extraFrames)"
        guard reference[2] > 240, neighborReference[1] > 220 else {
            throw Failure(description: "Invalid handoff fixture \(caseName) center=\(reference) neighbor=\(neighborReference) at \(neighbor)")
        }
        var lowest = 1.0, neighborLowest = 1.0
        var surfaceLowest = 1.0, surfaceFrames = 0
        var lowestStep = ""
        func geometry() -> String {
            guard stage.superview != nil, let g = ground.layer.presentation(), let s = stage.layer.presentation(),
                  let p = page.layer.presentation() else { return "stage detached" }
            let source = s.mask == nil ? p : s
            let displayedClip = source.convert(source.mask?.frame ?? source.bounds, to: g)
            let overlay = page.subviews.first
            return "stageOpacity=\(s.opacity) clip(in ground)=\(displayedClip) page(in ground)=\(p.convert(p.bounds, to: g)) "
                + "coverAlpha(model/display)=\(overlay?.alpha ?? -1)/\(overlay?.layer.presentation()?.opacity ?? -1) "
                + "coverFrame=\(overlay?.frame ?? .null) groundChildren=\(ground.subviews.count) target=\(card)"
        }
        func sample(_ step: String) throws {
            let actual = pixel(in: ground, at: center, presented: true)
            let beside = pixel(in: canvas, at: neighbor, presented: true)
            guard abs(Int(beside[1]) - Int(neighborReference[1])) < 10 else {
                throw Failure(description: "Neighbor dimmed \(step) \(caseName) canvasPoint=\(neighbor) "
                    + "rgba=\(beside) reference=\(neighborReference) \(geometry())")
            }
            if formerProbeReport == nil {
                let former = pixel(in: ground, at: formerProbe, presented: true)
                if abs(Int(former[1]) - Int(formerReference[1])) >= 10 {
                    formerProbeReport = "\(step) \(caseName) groundPoint=\(formerProbe) rgba=\(former) "
                        + "reference=\(formerReference) \(geometry())"
                }
            }
            let ratio = Double(actual[2]) / Double(reference[2])
            if ratio < lowest {
                lowest = ratio
                lowestStep = "\(step) rgba=\(actual) at \(center) \(geometry())"
            }
            neighborLowest = min(neighborLowest, Double(beside[1]) / Double(neighborReference[1]))
        }
        func checkLuminance() throws {
            lowestTargetRatio = min(lowestTargetRatio, lowest)
            lowestNeighborRatio = min(lowestNeighborRatio, neighborLowest)
            guard lowest >= 0.82 else {
                let measurement = String(format: "target/reference %.3f, neighbor/reference %.3f", lowest, neighborLowest)
                throw Failure(description: "HANDOFF_LUMINANCE_DIP " + lowestStep + " " + measurement
                              + " " + caseName)
            }
        }

        // The host sets the stage's *model* alpha straight to zero. It is the
        // presentation layer that traverses the intermediate values during the fade.
        let moving = extraFrames > 0
        let explicitTransform = moving && sharedStage
        let restartedSpring = explicitTransform && fromMarker
        let springKey = "LiLite.test.player-transform"
        // In a shared stage the real host adds a filling CA spring to the
        // page, leaving its model transform alone. Its mask takes the inverse
        // map so its *on-screen* frame still follows the closing card.
        func pageMap(_ progress: CGFloat, offset: CGFloat) -> CGAffineTransform {
            let scale = 1 - 0.5 * progress
            return CGAffineTransform(a: scale, b: 0, c: 0, d: scale,
                                     tx: full.midX * (1 - scale) + offset, ty: hero.midY * (1 - scale))
        }
        func layerTransform(_ map: CGAffineTransform) -> NSValue {
            let cx = full.midX, cy = full.midY
            // CALayer scales around its anchor at the page center.
            let local = CGAffineTransform(a: map.a, b: 0, c: 0, d: map.d,
                                          tx: map.tx - cx * (1 - map.a), ty: map.ty - cy * (1 - map.d))
            return NSValue(caTransform3D: CATransform3DMakeAffineTransform(local))
        }
        let startMap = pageMap(0.91, offset: 42)
        let endMap = pageMap(1, offset: 0)
        if explicitTransform {
            let p: CGFloat = 0.91
            let startClip = CGRect(x: card.minX * p + 42, y: card.minY * p,
                                   width: full.width + p * (card.width - full.width),
                                   height: full.height + p * (card.height - full.height))
            page.transform = .identity
            page.center = CGPoint(x: full.midX, y: full.midY)
            clip.frame = startClip.applying(startMap.inverted())
            if restartedSpring {
                // Separate stress case: replacing a filling animation can present
                // its identity model for one sample. A committed pop must never
                // reveal the outgoing video again in response to that sample.
                let hold = CABasicAnimation(keyPath: "transform")
                hold.fromValue = layerTransform(startMap)
                hold.toValue = hold.fromValue
                hold.duration = 0.001
                hold.fillMode = .forwards
                hold.isRemovedOnCompletion = false
                page.layer.add(hold, forKey: springKey)
                try await settle()
            }
        } else if moving {
            pose(0.91, horizontalOffset: 42)
            try await settle()
        }
        if explicitTransform {
            let spring = CASpringAnimation(keyPath: "transform")
            spring.damping = 32
            spring.stiffness = 360
            spring.fromValue = layerTransform(startMap)
            spring.toValue = layerTransform(endMap)
            spring.duration = spring.settlingDuration
            spring.speed = Float(spring.duration / (restartedSpring ? 0.2 : 0.5))
            spring.fillMode = .forwards
            spring.isRemovedOnCompletion = false
            page.layer.add(spring, forKey: springKey)
            if !restartedSpring {
                // The host starts this same spring before it fades out the stage.
                // Require three different on-screen frame positions while the
                // model is still at identity, then let it continue into the fade.
                let maskMotion = UIViewPropertyAnimator(duration: 0.38, curve: .easeOut) {
                    clip.frame = card.applying(endMap.inverted())
                }
                maskMotion.startAnimation()
                var lastX: CGFloat?, changedFrames = 0
                for _ in 0..<25 {
                    await NextDisplayFrame.wait()
                    guard let g = ground.layer.presentation(), let p = page.layer.presentation(),
                          p.affineTransform().a < 0.65 else { continue }
                    let x = p.convert(p.bounds, to: g).minX
                    if let lastX, abs(x - lastX) > 0.05 { changedFrames += 1 }
                    lastX = x
                    if changedFrames >= 3 { break }
                }
                guard changedFrames >= 3 else {
                    throw Failure(description: "Spring did not approach the card before fade \(caseName) \(geometry())")
                }
            }
        }
        fixture.alpha = 0.2
        // The phone recording briefly mixes a darker image into the cover before its
        // badges reappear. A late player subview models that visual interference only.
        // It makes no assumptions about the player or view class used on the phone.
        let lateSurface = UIView(frame: hero)
        if latePlayerSurface {
            // The artwork is nearly at its destination while the shrinking page still
            // shows detail content beneath it. Animate that lower clip independently.
            clip.frame = stage.convert(CGRect(x: card.minX, y: card.minY, width: card.width,
                                              height: card.height + 50), from: ground)
            await NextDisplayFrame.wait()
            await NextDisplayFrame.wait()
            lateSurface.backgroundColor = UIColor(white: 0.015, alpha: 1)
            lateSurface.alpha = 0
            page.addSubview(lateSurface)
        }
        let fade = UIViewPropertyAnimator(duration: 0.17, curve: .linear) {
            if restartedSpring {
                clip.frame = card.applying(endMap.inverted())
            } else if latePlayerSurface || (moving && !explicitTransform) {
                pose(1)
            }
            stage.alpha = 0
        }
        var completed = false, intermediateFrames = 0
        var exposedEdgeFrames = 0, divergentTransformFrames = 0
        var previousCoverAlpha = page.subviews.first?.alpha ?? 0
        fade.addCompletion { _ in completed = true }
        if latePlayerSurface {
            UIView.animate(withDuration: 0.045, delay: 0, options: [.curveLinear]) {
                lateSurface.alpha = 0.78
            }
        }
        fade.startAnimation()
        for i in 0..<90 {
            await NextDisplayFrame.wait()
            let stageOpacity = CGFloat(stage.layer.presentation()?.opacity ?? stage.layer.opacity)
            if restartedSpring, let coverAlpha = page.subviews.first?.alpha {
                guard coverAlpha + 0.002 >= previousCoverAlpha else {
                    throw Failure(description: "Committed cover reversed from \(previousCoverAlpha) to \(coverAlpha) \(caseName) \(geometry())")
                }
                previousCoverAlpha = coverAlpha
            }
            if stageOpacity > 0.01, stageOpacity < 0.99, stage.alpha == 0 {
                intermediateFrames += 1
                if latePlayerSurface {
                    surfaceFrames += 1
                    for (point, expected) in zip(probes, referenceLuma) {
                        surfaceLowest = min(surfaceLowest, luminance(at: point) / expected)
                    }
                }
                if explicitTransform, let visible = page.layer.presentation(),
                   abs(page.layer.affineTransform().a - visible.affineTransform().a) > 0.2 {
                    divergentTransformFrames += 1
                }
            }
            if extraFrames == 0, stageOpacity < 0.32 {
                fixture.alpha = 1 - 0.8 * stageOpacity / 0.32
            }
            // In the moving case the left of the target is still outside the
            // approaching clip. Only the dim live list cell may be visible there.
            if moving, let s = stage.layer.presentation(), let g = ground.layer.presentation(),
               let mask = s.mask, stageOpacity > 0.01, stageOpacity < 0.99 {
                let edge = CGPoint(x: cover.minX + 5, y: cover.midY)
                let visibleClip = s.convert(mask.frame, to: g)
                if visibleClip.minX > edge.x + 4 {
                    let source = pixel(in: under, at: edge, presented: true)
                    let shown = pixel(in: ground, at: edge, presented: true)
                    if source[2] < 100 {
                        exposedEdgeFrames += 1
                        guard abs(Int(shown[2]) - Int(source[2])) < 22 else {
                            throw Failure(description: "Cover escaped the moving clip \(caseName) at \(edge): "
                                + "\(shown) vs \(source) \(geometry())")
                        }
                    }
                }
            }
            try sample("fade-\(i)")
            if completed { break }
        }
        guard completed, intermediateFrames >= 2 else {
            throw Failure(description: "Stage fade did not provide intermediate presentation frames: \(intermediateFrames)")
        }
        guard !moving || exposedEdgeFrames > 0 else {
            throw Failure(description: "No sample of the moving clip before landing \(caseName) \(geometry())")
        }
        guard !explicitTransform || divergentTransformFrames > 0 else {
            throw Failure(description: "Missing shared-stage model/presentation transform separation")
        }
        if latePlayerSurface {
            guard surfaceFrames >= 2, referenceLuma.allSatisfy({ $0 > 10 }) else {
                throw Failure(description: "Insufficient moving cover samples: \(surfaceFrames) \(referenceLuma)")
            }
            lowestSurfaceRatio = min(lowestSurfaceRatio, surfaceLowest)
            guard surfaceLowest >= 0.82 else {
                throw Failure(description: String(format: "PLAYER_SURFACE_LUMINANCE_DIP minimum target/reference %.3f, neighbor/reference %.3f over %d frames",
                                                  surfaceLowest, neighborLowest, surfaceFrames))
            }
            lateSurface.removeFromSuperview()
        }
        stage.removeFromSuperview()
        dim.removeFromSuperview()
        for i in 0..<extraFrames {
            fixture.alpha = i == 0 ? 0.35 : 0.7
            await NextDisplayFrame.wait()
            try sample("removed-\(i)")
        }
        fixture.alpha = 1
        await NextDisplayFrame.wait()
        try sample("restored")
        try checkLuminance()

        // A bridge can match the original artwork even if it leaked over the real cell.
        // Change a live badge and require both the new pixels and the original hierarchy.
        badge.backgroundColor = .magenta
        let badgePoint = CGPoint(x: cover.minX + badge.frame.midX, y: cover.minY + badge.frame.midY)
        for _ in 0..<40 {
            await NextDisplayFrame.wait()
            try sample("release")
            let live = pixel(in: ground, at: badgePoint)
            if live[0] > 240, live[1] < 12, live[2] > 240, page.subviews.isEmpty,
               ground.subviews.elementsEqual([under], by: { $0 === $1 }),
               under.subviews.elementsEqual([neighborCell, cellBackground, fixture, marker], by: { $0 === $1 }) {
                try checkLuminance()
                return
            }
        }
        throw Failure(description: "Live badge or original hierarchy did not return after handoff")
    }
}
