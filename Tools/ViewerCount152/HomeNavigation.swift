import UIKit

@MainActor
enum HomeNavigation {
    // SwiftUI can put its player inside a child hosting controller. Walk the
    // tapped control's own containment chain to the actual entry in that stack.
    private static func location(of view: UIView) -> (video: UIViewController, nav: UINavigationController)? {
        guard let window = view.window else { return nil }
        var responder: UIResponder? = view.next
        while let current = responder, !(current is UIViewController) {
            responder = current.next
        }
        var controller = responder as? UIViewController
        while let candidate = controller {
            if let nav = candidate.navigationController, nav.viewIfLoaded?.window === window,
               nav.viewControllers.contains(where: { $0 === candidate }) {
                return (candidate, nav)
            }
            controller = candidate.parent
        }
        return nil
    }

    static func register(containing view: UIView, dismiss: (() -> Void)? = nil) -> UIViewController? {
        guard let page = location(of: view) else { return nil }
        OriginNavigation.register(video: page.video, in: page.nav, dismiss: dismiss)
        return page.video
    }

    static func returnToSource(from view: UIView, dismiss: () -> Void) {
        guard view.window != nil else { return }
        guard let page = location(of: view) else {
            // Standalone presented players close through their own SwiftUI environment.
            dismiss()
            return
        }
        guard page.nav.topViewController === page.video else { return }
        if page.nav.viewControllers.first === page.video {
            if page.nav.presentingViewController != nil { dismiss() }
            return
        }
        OriginNavigation.register(video: page.video, in: page.nav)
        OriginNavigation.returnToSource(from: page.video, in: page.nav)
    }
}
