import UIKit

@MainActor
enum OriginNavigation {
    // A detached player view may be discarded while its hosting controller stays in
    // the navigation stack. Keep the registration for exactly the controller's lifetime.
    private final class Entry {
        weak var navigation: UINavigationController?
        weak var previous: UIViewController?
        var dismiss: (() -> Void)?

        init(navigation: UINavigationController, previous: UIViewController?) {
            self.navigation = navigation
            self.previous = previous
        }
    }

    private static let entries = NSMapTable<UIViewController, Entry>.weakToStrongObjects()
    private static let waiting = NSMapTable<UINavigationController, UIViewController>.weakToWeakObjects()

    static func register(video: UIViewController, in navigation: UINavigationController, dismiss: (() -> Void)? = nil) {
        let stack = navigation.viewControllers
        guard let index = stack.firstIndex(where: { $0 === video }) else { return }
        let previous = index == 0 ? nil : stack[index - 1]
        if let existing = entries.object(forKey: video),
           existing.navigation === navigation, existing.previous === previous {
            if let dismiss { existing.dismiss = dismiss }
        } else {
            let entry = Entry(navigation: navigation, previous: previous)
            entry.dismiss = dismiss
            entries.setObject(entry, forKey: video)
        }
    }

    @discardableResult
    static func returnToSource(from video: UIViewController, in navigation: UINavigationController) -> Bool {
        guard navigation.topViewController === video else { return false }
        register(video: video, in: navigation)

        if let transition = navigation.transitionCoordinator {
            // A tap just after a push still belongs to the arriving player. Recheck
            // the actual stack at completion; a gesture or a new destination supersedes it.
            guard !transition.isInteractive, transition.viewController(forKey: .to) === video,
                  waiting.object(forKey: navigation) == nil else { return false }
            waiting.setObject(video, forKey: navigation)
            let registered = transition.animate(alongsideTransition: nil) { [weak video, weak navigation] context in
                let cancelled = context.isCancelled
                DispatchQueue.main.async {
                    guard let navigation, let video, waiting.object(forKey: navigation) === video else { return }
                    waiting.removeObject(forKey: navigation)
                    guard !cancelled, navigation.transitionCoordinator == nil else { return }
                    _ = pop(from: video, in: navigation)
                }
            }
            if !registered { waiting.removeObject(forKey: navigation) }
            return registered
        }
        return pop(from: video, in: navigation)
    }

    private static func pop(from video: UIViewController, in navigation: UINavigationController) -> Bool {
        let stack = navigation.viewControllers
        guard stack.last === video else { return false }
        var first = stack.count - 1
        while first > 0 {
            let candidate = first - 1
            let previous = candidate == 0 ? nil : stack[candidate - 1]
            guard let entry = entries.object(forKey: stack[candidate]),
                  entry.navigation === navigation, entry.previous === previous else { break }
            first = candidate
        }
        guard first > 0 else { return false }
        // The first destination owns the SwiftUI presentation that introduced
        // this entire chain, including NavigationStack's bound path.
        return OriginTransition.pop(from: video, first: stack[first], to: stack[first - 1], in: navigation,
                                    perform: entries.object(forKey: stack[first])?.dismiss)
    }
}
