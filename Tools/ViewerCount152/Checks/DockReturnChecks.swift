import UIKit

@MainActor
enum DockReturnChecks {
    private struct CheckFailed: Error, CustomStringConvertible { let description: String }

    static func run(in controller: UIViewController) async throws {
        let tabs = UITabBarController()
        let home = UIViewController(), feed = UIViewController(), detail = UIViewController()
        let nav = UINavigationController(rootViewController: home)
        let other = UINavigationController(rootViewController: feed)
        nav.tabBarItem = UITabBarItem(title: "首页", image: UIImage(systemName: "house"), tag: 4)
        other.tabBarItem = UITabBarItem(title: "动态", image: UIImage(systemName: "star"), tag: 7)
        tabs.viewControllers = [other, nav]
        tabs.selectedIndex = 1
        controller.addChild(tabs)
        tabs.view.frame = controller.view.bounds
        controller.view.addSubview(tabs.view)
        tabs.didMove(toParent: controller)
        defer {
            tabs.willMove(toParent: nil)
            tabs.view.removeFromSuperview()
            tabs.removeFromParent()
        }
        nav.pushViewController(detail, animated: false)
        tabs.view.layoutIfNeeded()
        let bar = tabs.tabBar
        let ground = UIView(frame: controller.view.bounds)
        controller.view.addSubview(ground)
        defer { ground.removeFromSuperview() }
        let stage = UIView(frame: ground.bounds), shade = UIView(frame: ground.bounds)
        ground.addSubview(shade)
        ground.addSubview(stage)
        let clip = UIView(frame: stage.bounds)
        clip.backgroundColor = .black
        stage.mask = clip
        let hold = NSObject()
        let prior = CAShapeLayer()
        prior.frame = bar.bounds
        prior.path = UIBezierPath(rect: bar.bounds).cgPath
        prior.fillColor = UIColor.white.cgColor
        bar.layer.mask = prior
        func freeze() {
            let animation = CABasicAnimation(keyPath: "opacity")
            animation.isAdditive = true
            animation.fromValue = -1
            animation.toValue = -1
            animation.duration = 1
            animation.speed = 0
            animation.timeOffset = 0.5
            bar.layer.add(animation, forKey: DockReturn.holdKey)
        }
        var cancelled = false
        func begin(_ destination: UIViewController) -> DockReturn? {
            DockReturn.begin(stage: stage, page: stage, shade: shade, destination: destination, hold: hold) {
                cancelled
            }
        }
        func require(_ success: Bool, _ message: String) throws {
            if !success { throw CheckFailed(description: message) }
        }
        try require(begin(home) == nil, "A transition without the native dock hold was intercepted")
        freeze()
        try require(begin(detail) == nil, "Nested video return acquired the dock")
        tabs.selectedIndex = 0
        try require(begin(feed) == nil, "An unrelated root acquired the Home dock")
        tabs.selectedIndex = 1
        tabs.view.layoutIfNeeded()
        try require(begin(feed) == nil, "A root belonging to a background tab acquired the active dock")
        for ending in ["cancel", "commit", "immediate reopen"] {
            let reverse = ending == "cancel"
            cancelled = false
            ground.addSubview(shade)
            ground.insertSubview(shade, belowSubview: stage)
            clip.frame = stage.bounds
            bar.isHidden = false
            bar.alpha = 0.55
            freeze()
            guard let session = begin(home) else {
                throw CheckFailed(description: "Home at custom tab index 1 did not acquire its own dock")
            }
            try require(bar.layer.animation(forKey: DockReturn.holdKey) == nil && bar.alpha == 1,
                        "The real tab bar still inherits the hold's zero opacity")
            // Sample the composited alpha of the real bar's layer mask in the displayed UIKit scene.
            func alpha(_ point: CGPoint) -> Int {
                guard let mask = bar.layer.mask else { return 255 }
                var rgba = [UInt8](repeating: 0, count: 4)
                rgba.withUnsafeMutableBytes { data in
                    let ctx = CGContext(data: data.baseAddress, width: 1, height: 1, bitsPerComponent: 8,
                                        bytesPerRow: 4, space: CGColorSpaceCreateDeviceRGB(),
                                        bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
                    ctx.translateBy(x: -point.x, y: -point.y)
                    mask.render(in: ctx)
                }
                return Int(rgba[3])
            }
            let left = CGPoint(x: bar.bounds.width * 0.25, y: bar.bounds.midY)
            let right = CGPoint(x: bar.bounds.width * 0.75, y: bar.bounds.midY)
            func expect(_ first: Bool, _ second: Bool, _ phase: String) async throws {
                for _ in 0..<50 {
                    try await Task.sleep(for: .milliseconds(16))
                    session.step()
                    let l = alpha(left), r = alpha(right)
                    if (first ? l > 248 : l < 7) && (second ? r > 248 : r < 7) { return }
                }
                throw CheckFailed(description: "Dock coverage \(phase): left=\(alpha(left)), right=\(alpha(right)), bar=\(bar.frame), clip=\(clip.frame)")
            }
            try await expect(false, false, "full page")
            let dock = bar.convert(bar.bounds, to: stage)
            clip.frame = CGRect(x: dock.midX, y: dock.minY - 8, width: dock.width, height: dock.height + 16)
            try await expect(true, false, "only the exposed side")
            clip.frame = CGRect(x: 12, y: 40, width: 90, height: 82)
            try await expect(true, true, "card above dock")
            if reverse {
                clip.frame = stage.bounds
                try await expect(false, false, "interactive reversal")
                cancelled = true
            }
            shade.removeFromSuperview()
            session.step()
            try require(bar.layer.mask === prior && bar.isUserInteractionEnabled && !bar.accessibilityElementsHidden,
                        "Original dock mask or interaction was lost at completion")
            if ending == "immediate reopen" { freeze() }
            try require(DockReturn.consumeReveal(for: bar) == (ending == "commit"), "Incorrect native completion fade selection")
            try require(!DockReturn.consumeReveal(for: bar), "A later transition inherited the consumed dock reveal")
            if reverse, #available(iOS 18.0, *) {
                try require(tabs.isTabBarHidden, "Cancelled return left dock visible over the player")
                tabs.setTabBarHidden(false, animated: false)
            }
        }
        print("Home dock: real mask pixels covered, uncovered, reversed; other tabs and nested returns passed")
    }
}
