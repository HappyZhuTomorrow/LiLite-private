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
                    in navigation: UINavigationController) -> Bool {
        let stack = navigation.viewControllers
        guard stack.last === top, let index = stack.firstIndex(where: { $0 === first }),
              index > 0, stack[index - 1] === source,
              navigation.transitionCoordinator == nil, returns.object(forKey: navigation) == nil
        else { return false }
        if first === top {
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

        guard navigation.popToViewController(source, animated: true)?.isEmpty == false else {
            finish()
            return false
        }

        // SwiftUI can lay out the navigation host after popToViewController
        // returns. Keep the first page alive through that selection. The same
        // completion handles a finished pop and an interrupted/cancelled one.
        func joinTransition() -> Bool {
            guard let coordinator = navigation.transitionCoordinator else { return false }
            return coordinator.animate(alongsideTransition: nil) { _ in finish() }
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
