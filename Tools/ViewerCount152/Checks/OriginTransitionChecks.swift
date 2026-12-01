import UIKit

@MainActor
enum OriginTransitionChecks {
    private struct Failure: Error, CustomStringConvertible { let description: String }

    static func run() async throws {
        let source = UIViewController(), first = UIViewController(), top = UIViewController()
        let navigation = UINavigationController()
        navigation.setViewControllers([source, first, top], animated: false)
        let otherNavigation = UINavigationController()

        func selected(_ from: UIViewController, _ to: UIViewController,
                      _ nav: UINavigationController) -> UIViewController {
            OriginTransition.motionPage(from: from, to: to, in: nav)
        }
        var sawSelection = false
        var checkPreferredDuring: () -> Bool = { true }
        var checkPreferredAfter: () -> Bool = { true }
        if #available(iOS 18, *) {
            let original = UIViewController.Transition.zoom(options: nil) { [weak top] _ in top?.view }
            let borrowed = UIViewController.Transition.zoom(options: nil) { [weak source] _ in source?.view }
            first.preferredTransition = borrowed
            top.preferredTransition = original
            checkPreferredDuring = { top.preferredTransition === borrowed }
            checkPreferredAfter = { top.preferredTransition === original }
        }

        // A SwiftUI dismiss can be a no-op if its destination disappeared.
        // It may not mutate the stack, retain the previous return or keep a
        // different preferredTransition on the live player.
        let accepted = OriginTransition.pop(from: top, first: first, to: source, in: navigation) {
            sawSelection = selected(top, source, navigation) === first && selected(top, first, navigation) === top
                && selected(source, source, navigation) === source && selected(top, source, otherNavigation) === top
                && checkPreferredDuring()
        }
        guard accepted, sawSelection, navigation.topViewController === top else {
            throw Failure(description: "SwiftUI route did not scope its first-video selection to its own pop")
        }
        for _ in 0..<200 {
            if selected(top, source, navigation) === top, checkPreferredAfter() { break }
            try await Task.sleep(for: .milliseconds(20))
        }
        guard selected(top, source, navigation) === top, checkPreferredAfter() else {
            throw Failure(description: "An ineffective dismiss retained the animation or overwrote system zoom")
        }
        var invoked = false
        guard !OriginTransition.pop(from: top, first: first, to: top, in: navigation, perform: { invoked = true }),
              !invoked else { throw Failure(description: "An invalid destination invoked the dismiss action") }
        // In a single-level route SwiftUI still owns the pop.
        guard OriginTransition.pop(from: top, first: top, to: first, in: navigation, perform: { invoked = true }),
              invoked, navigation.topViewController === top else {
            throw Failure(description: "The single video's route bypassed SwiftUI")
        }
        print("Origin animation transaction scoped custom and system selection and restored a no-op dismiss")
    }
}
