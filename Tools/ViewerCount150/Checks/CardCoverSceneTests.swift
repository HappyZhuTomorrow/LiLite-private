import UIKit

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
                for sharedStage in [false, true] {
                    for fromMarker in [false, true] {
                        try await exercise(in: controller.view, sharedStage: sharedStage, fromMarker: fromMarker)
                    }
                }
                result = "PASS: mixed moving video, exact landing, cancellation and cleanup in both UIKit layouts"
            } catch { result = "FAIL: \(error)" }
            try! result.write(to: URL(fileURLWithPath: NSTemporaryDirectory()).appendingPathComponent("card-cover-result"),
                              atomically: true, encoding: .utf8)
        }
    }

    private struct Failure: Error, CustomStringConvertible { let description: String }

    private func pixel(in view: UIView, at point: CGPoint) -> [UInt8] {
        var bytes = [UInt8](repeating: 0, count: 4)
        bytes.withUnsafeMutableBytes { data in
            let ctx = CGContext(data: data.baseAddress, width: 1, height: 1, bitsPerComponent: 8,
                                bytesPerRow: 4, space: CGColorSpace(name: CGColorSpace.sRGB)!,
                                bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
            ctx.translateBy(x: -point.x, y: -point.y)
            view.layer.render(in: ctx)
        }
        return bytes
    }

    private func exercise(in root: UIView, sharedStage: Bool, fromMarker: Bool) async throws {
        let full = CGRect(x: 0, y: 0, width: 280, height: 400)
        var cover = CGRect(x: 70, y: 125, width: 140, height: 80)
        var hero = CGRect(x: 0, y: 75, width: 280, height: 180)
        var card = CGRect(x: 70, y: 125, width: 140, height: 120)
        let ground = UIView(frame: full), under = UIView(frame: full), dim = UIView(frame: full)
        let page = UIView(frame: full), stage = sharedStage ? page : UIView(frame: full)
        let fixture = UIView(frame: cover)
        root.addSubview(ground)
        defer { ground.removeFromSuperview() }
        ground.addSubview(under)
        under.backgroundColor = .green
        fixture.backgroundColor = .blue
        under.addSubview(fixture)
        let stripe = UIView(frame: CGRect(x: 100, y: 0, width: 40, height: 80))
        stripe.backgroundColor = .yellow
        fixture.addSubview(stripe)
        let marker = UIView(frame: cover)
        under.addSubview(marker)
        ground.addSubview(dim)
        ground.addSubview(stage)
        if !sharedStage { stage.addSubview(page) }
        page.backgroundColor = .red
        let clip = UIView(frame: full)
        clip.backgroundColor = .black
        stage.mask = clip
        let image = UIGraphicsImageRenderer(size: cover.size).image { fixture.layer.render(in: $0.cgContext) }
        func pointer<T: AnyObject>(_ object: T) -> UnsafeRawPointer {
            UnsafeRawPointer(Unmanaged.passUnretained(object).toOpaque())
        }
        try await Task.sleep(for: .milliseconds(120))
        beginCardCover(pointer(page), pointer(under), pointer(stage), &cover, &hero, &card,
                       fromMarker ? nil : pointer(image), fromMarker ? pointer(marker) : nil, pointer(dim))
        guard page.subviews.count == 1 else { throw Failure(description: "Did not create the cover (marker=\(fromMarker))") }

        // Apply the same clip used by the host. The shared-stage layout stores that clip
        // in page-local coordinates after its own transform. Sample real composited pixels.
        func pose(_ p: CGFloat) {
            let s = 1 - 0.5 * p
            page.transform = CGAffineTransform(scaleX: s, y: s)
            page.center = CGPoint(x: full.midX, y: hero.midY + s * (full.midY - hero.midY))
            let world = CGRect(x: card.minX * p, y: card.minY * p,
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
        pose(1)
        try await settle()
        for x in [cover.minX + 4, cover.midX, cover.maxX - 4] {
            let sample = CGPoint(x: x, y: cover.midY)
            let actual = pixel(in: ground, at: sample), expected = pixel(in: under, at: sample)
            guard zip(actual, expected).allSatisfy({ abs(Int($0) - Int($1)) < 6 }) else {
                throw Failure(description: "Card and moving image do not match at landing: \(actual) / \(expected)")
            }
        }
        dim.removeFromSuperview()
        try await settle()
        guard page.subviews.isEmpty else { throw Failure(description: "Cover outlived its transition") }
    }
}
