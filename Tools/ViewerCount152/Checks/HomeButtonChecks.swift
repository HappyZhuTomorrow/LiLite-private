import SwiftUI
import UIKit

@MainActor
enum HomeButtonChecks {
    private final class Counts: NSObject {
        var back = 0
        var home = 0

        @objc func receivedHome(_ note: Notification) {
            home += 1
        }
    }

    private struct NativeBack: UIViewRepresentable {
        let counts: Counts

        func makeUIView(context: Context) -> UIButton {
            let button = UIButton(type: .custom)
            button.accessibilityIdentifier = "fixture.nativeBack"
            button.addAction(UIAction { _ in counts.back += 1 }, for: .touchUpInside)
            return button
        }

        func updateUIView(_ view: UIButton, context: Context) {}
    }

    private struct Failure: Error, CustomStringConvertible { let description: String }

    private static func find(_ identifier: String, in view: UIView) -> UIButton? {
        if let button = view as? UIButton, button.accessibilityIdentifier == identifier { return button }
        for child in view.subviews {
            if let button = find(identifier, in: child) { return button }
        }
        return nil
    }

    // Exercise the ownership contract of the same entry used by the packaged host.
    private static func header(shown: Bool, headroom: CGFloat, counts: Counts) -> AnyView {
        let original = UnsafeMutablePointer<AnyView>.allocate(capacity: 1)
        let output = UnsafeMutablePointer<AnyView>.allocate(capacity: 1)
        defer { original.deallocate(); output.deallocate() }
        original.initialize(to: AnyView(NativeBack(counts: counts)
            .frame(width: 40, height: 40).padding(.leading, 4).padding(.top, headroom + 4)
            .opacity(shown ? 1 : 0).allowsHitTesting(shown)))
        writeHomeHeader(original, shown ? 1 : 0, Double(headroom), output)
        return AnyView(output.move().frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading))
    }

    static func run(in controller: UIViewController) async throws {
        let counts = Counts()
        let center = NotificationCenter.default
        center.addObserver(counts, selector: #selector(Counts.receivedHome(_:)),
                           name: Notification.Name("pili.routes.returnHome"), object: nil)
        let host = UIHostingController(rootView: header(shown: true, headroom: 0, counts: counts))
        let source = UIViewController()
        let wrapper = UIViewController()
        let nav = UINavigationController(rootViewController: source)
        nav.setNavigationBarHidden(true, animated: false)
        controller.addChild(nav)
        nav.view.frame = CGRect(x: 0, y: 90, width: 230, height: 200)
        controller.view.addSubview(nav.view)
        nav.didMove(toParent: controller)
        // The actual entry may own a nested SwiftUI host rather than the button directly.
        wrapper.addChild(host)
        host.view.frame = wrapper.view.bounds
        host.view.autoresizingMask = [.flexibleWidth, .flexibleHeight]
        wrapper.view.addSubview(host.view)
        host.didMove(toParent: wrapper)
        nav.pushViewController(wrapper, animated: false)
        defer {
            center.removeObserver(counts)
            nav.willMove(toParent: nil)
            nav.view.removeFromSuperview()
            nav.removeFromParent()
        }
        var firstY: CGFloat?
        for inset: CGFloat in [0, 25] {
            host.rootView = header(shown: true, headroom: inset, counts: counts)
            try await Task.sleep(for: .milliseconds(280))
            host.view.layoutIfNeeded()
            guard let back = find("fixture.nativeBack", in: host.view),
                  let home = find("player.returnToSource", in: host.view) else {
                throw Failure(description: "Native Back or visible source button missing")
            }
            let backRect = back.convert(back.bounds, to: host.view)
            let homeRect = home.convert(home.bounds, to: host.view)
            guard home.isEnabled, home.isUserInteractionEnabled, home.isAccessibilityElement,
                  home.accessibilityLabel == "返回来源页", home.currentImage != nil,
                  abs(homeRect.width - 44) < 1, abs(homeRect.height - 44) < 1,
                  abs(homeRect.minX - backRect.maxX) < 1, abs(homeRect.midY - backRect.midY) < 1 else {
                throw Failure(description: "Incorrect player header layout or accessibility: Back=\(backRect) Home=\(homeRect)")
            }
            if let firstY, abs(homeRect.midY - firstY - inset) >= 1 {
                throw Failure(description: "Home did not follow the real header inset")
            }
            firstY = homeRect.midY
            back.sendActions(for: .touchUpInside)
            guard counts.back == (inset == 0 ? 1 : 2), counts.home == 0,
                  nav.topViewController === wrapper else {
                throw Failure(description: "Original Back no longer has an independent action")
            }

            host.rootView = header(shown: false, headroom: inset, counts: counts)
            try await Task.sleep(for: .milliseconds(260))
            if let hidden = find("player.returnToSource", in: host.view),
               hidden.isEnabled || hidden.isUserInteractionEnabled || hidden.isAccessibilityElement {
                throw Failure(description: "Hidden player Home accepts touch or VoiceOver focus")
            }
        }
        host.rootView = header(shown: true, headroom: 0, counts: counts)
        try await Task.sleep(for: .milliseconds(280))
        guard let shortcut = find("player.returnToSource", in: host.view) else {
            throw Failure(description: "Source shortcut missing after controls return")
        }
        shortcut.sendActions(for: .touchUpInside)
        for _ in 0..<100 {
            if nav.topViewController === source, nav.transitionCoordinator == nil { break }
            try await Task.sleep(for: .milliseconds(16))
        }
        guard nav.topViewController === source, nav.viewControllers.count == 1,
              nav.transitionCoordinator == nil, counts.home == 0, counts.back == 2 else {
            throw Failure(description: "The shortcut did not return to the originating controller")
        }
    }
}
