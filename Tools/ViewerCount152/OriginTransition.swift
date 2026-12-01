import SwiftUI
import UIKit

@MainActor
enum OriginTransition {
    // UIKit owns the from/to pages. Only the host's selection of the close
    // animator needs the first video's original card registration.
    private final class Return {
        let top: UIViewController
        let first: UIViewController
        let source: UIViewController
        var restorePreferredTransition: (() -> Void)?

        init(top: UIViewController, first: UIViewController, source: UIViewController) {
            self.top = top
            self.first = first
            self.source = source
        }
    }

    private static let returns = NSMapTable<UINavigationController, Return>.weakToStrongObjects()

    static func motionPage(from current: UIViewController, to source: UIViewController,
                           in navigation: UINavigationController) -> UIViewController {
        guard let active = returns.object(forKey: navigation),
              active.top === current, active.source === source else { return current }
        return active.first
    }

    @discardableResult
    static func pop(from top: UIViewController, first: UIViewController, to source: UIViewController,
                    in navigation: UINavigationController, perform: (() -> Void)? = nil) -> Bool {
        let stack = navigation.viewControllers
        guard stack.last === top, let index = stack.firstIndex(where: { $0 === first }),
              index > 0, stack[index - 1] === source,
              navigation.transitionCoordinator == nil, returns.object(forKey: navigation) == nil
        else { return false }
        if first === top, perform == nil {
            return navigation.popToViewController(source, animated: true)?.isEmpty == false
        }

        let active = Return(top: top, first: first, source: source)
        returns.setObject(active, forKey: navigation)
        if #available(iOS 18, *) {
            let previous = top.preferredTransition
            let selected = first.preferredTransition
            if previous !== selected {
                top.preferredTransition = selected
                active.restorePreferredTransition = {
                    if top.preferredTransition === selected { top.preferredTransition = previous }
                }
            }
        }

        func finish() {
            guard returns.object(forKey: navigation) === active else { return }
            returns.removeObject(forKey: navigation)
            active.restorePreferredTransition?()
        }

        func joinTransition() -> Bool {
            guard returns.object(forKey: navigation) === active else { return true }
            guard let coordinator = navigation.transitionCoordinator else { return false }
            return coordinator.animate(alongsideTransition: nil) { _ in finish() }
        }

        if let perform {
            // NavigationStack owns this path. Reconcile it in SwiftUI, giving
            // UIKit the original card during any ensuing delegate selection.
            // SwiftUI completes even when an environment dismiss is a no-op.
            var transaction = Transaction(animation: .default)
            transaction.addAnimationCompletion(criteria: .removed) {
                DispatchQueue.main.async {
                    guard returns.object(forKey: navigation) === active else { return }
                    navigation.viewIfLoaded?.layoutIfNeeded()
                    if !joinTransition() { finish() }
                }
            }
            withTransaction(transaction) { perform() }
            _ = joinTransition()
            return true
        }

        guard navigation.popToViewController(source, animated: true)?.isEmpty == false else {
            finish()
            return false
        }
        if !joinTransition() {
            DispatchQueue.main.async { if !joinTransition() { finish() } }
        }
        return true
    }
}

@MainActor
@_cdecl("LiLite152OriginMotionPage")
public func originMotionPage(_ navigationPointer: UnsafeRawPointer, _ currentPointer: UnsafeRawPointer,
                             _ sourcePointer: UnsafeRawPointer) -> UnsafeMutableRawPointer {
    let navigation = Unmanaged<UINavigationController>.fromOpaque(navigationPointer).takeUnretainedValue()
    let current = Unmanaged<UIViewController>.fromOpaque(currentPointer).takeUnretainedValue()
    let source = Unmanaged<UIViewController>.fromOpaque(sourcePointer).takeUnretainedValue()
    let selected = OriginTransition.motionPage(from: current, to: source, in: navigation)
    return Unmanaged.passUnretained(selected).toOpaque()
}
