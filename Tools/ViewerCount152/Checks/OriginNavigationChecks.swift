import UIKit

@MainActor
enum OriginNavigationChecks {
    private struct Failure: Error, CustomStringConvertible { let description: String }

    private final class Delegate: NSObject, UINavigationControllerDelegate {
        var pops: [(from: UIViewController, to: UIViewController, motion: UIViewController)] = []
        var arrived: UIViewController?

        func navigationController(_ navigationController: UINavigationController,
                                  animationControllerFor operation: UINavigationController.Operation,
                                  from fromVC: UIViewController,
                                  to toVC: UIViewController) -> UIViewControllerAnimatedTransitioning? {
            if operation == .pop {
                let motion = OriginTransition.motionPage(from: fromVC, to: toVC, in: navigationController)
                pops.append((fromVC, toVC, motion))
            }
            return nil
        }

        func navigationController(_ navigationController: UINavigationController, didShow viewController: UIViewController,
                                  animated: Bool) {
            arrived = viewController
        }
    }

    private static func require(_ condition: Bool, _ message: String) throws {
        if !condition { throw Failure(description: message) }
    }

    private static func ready(_ navigation: UINavigationController) async throws {
        for _ in 0..<220 {
            if navigation.viewIfLoaded?.window != nil && navigation.transitionCoordinator == nil { return }
            try await Task.sleep(for: .milliseconds(16))
        }
        throw Failure(description: "The selected tab did not finish becoming visible")
    }

    private static func settle(_ navigation: UINavigationController, delegate: Delegate,
                               on destination: UIViewController) async throws {
        for _ in 0..<220 {
            if delegate.arrived === destination && navigation.transitionCoordinator == nil { return }
            try await Task.sleep(for: .milliseconds(16))
        }
        throw Failure(description: "The animated return did not finish on its original source")
    }

    static func run(in controller: UIViewController) async throws {
        let tabs = UITabBarController()
        let home = UIViewController(), dynamic = UIViewController(), searchTab = UIViewController()
        let homeNav = UINavigationController(rootViewController: home)
        let dynamicNav = UINavigationController(rootViewController: dynamic)
        let searchNav = UINavigationController(rootViewController: searchTab)
        // Reorder tabs, and put search results behind a video on another tab.
        tabs.setViewControllers([dynamicNav, searchNav, homeNav], animated: false)
        controller.addChild(tabs)
        tabs.view.frame = controller.view.bounds
        controller.view.addSubview(tabs.view)
        tabs.didMove(toParent: controller)
        defer {
            tabs.willMove(toParent: nil)
            tabs.view.removeFromSuperview()
            tabs.removeFromParent()
        }

        let searchResults = UIViewController(), priorVideo = UIViewController()
        let otherResults = UIViewController()
        let cases: [(Int, UINavigationController, [UIViewController], Int)] = [
            (2, homeNav, [home], 1),
            (0, dynamicNav, [dynamic], 3),
            (2, homeNav, [home, searchResults], 3),
            (1, searchNav, [searchTab, priorVideo, otherResults], 2)
        ]
        for (index, nav, prefix, depth) in cases {
            tabs.selectedIndex = index
            let destination = prefix.last!
            let pages = (0..<depth).map { _ in UIViewController() }
            nav.setViewControllers(prefix + pages, animated: false)
            OriginNavigation.register(video: priorVideo, in: searchNav)
            for page in pages { OriginNavigation.register(video: page, in: nav) }
            tabs.view.layoutIfNeeded()
            try await ready(nav)

            let navigations: [UINavigationController] = [dynamicNav, searchNav, homeNav]
            let untouched = navigations.filter { $0 !== nav }
            let untouchedStacks = untouched.map { $0.viewControllers.map(ObjectIdentifier.init) }
            let delegate = Delegate()
            nav.delegate = delegate
            let top = pages.last!, first = pages.first!
            try require(!OriginNavigation.returnToSource(from: top, in: untouched[0]),
                        "Request crossed into another tab's navigation controller")
            try require(OriginNavigation.returnToSource(from: top, in: nav), "Origin action rejected")
            try require(!OriginNavigation.returnToSource(from: top, in: nav), "Duplicate tap popped again")
            try await settle(nav, delegate: delegate, on: destination)
            try require(delegate.pops.count == 1, "The video chain displayed intermediate pops")
            let event = delegate.pops[0]
            try require(event.from === top && event.to === destination && event.motion === first,
                        "The animation did not use the first video's opening anchor")
            try require(nav.viewControllers.map(ObjectIdentifier.init) == prefix.map(ObjectIdentifier.init)
                        && tabs.selectedIndex == index, "Origin or tab state was replaced")
            try require(untouched.map { $0.viewControllers.map(ObjectIdentifier.init) } == untouchedStacks,
                        "Another tab's stack changed")
            nav.delegate = nil
        }

        // An ordinary back after opening a new chain must use the *current* card.
        tabs.selectedIndex = 2
        let first = UIViewController(), next = UIViewController()
        homeNav.setViewControllers([home, first, next], animated: false)
        for page in [first, next] { OriginNavigation.register(video: page, in: homeNav) }
        try await ready(homeNav)
        let delegate = Delegate()
        homeNav.delegate = delegate
        defer { homeNav.delegate = nil }
        try require(homeNav.popViewController(animated: true) === next, "Single-level Back rejected")
        try await settle(homeNav, delegate: delegate, on: first)
        try require(delegate.pops.count == 1 && delegate.pops[0].motion === next,
                    "Ordinary Back inherited the previous source-return animation")
        delegate.arrived = nil
        try require(OriginNavigation.returnToSource(from: first, in: homeNav), "Fresh source return rejected")
        try await settle(homeNav, delegate: delegate, on: home)
        try require(delegate.pops.count == 2 && delegate.pops[1].motion === first, "Stale first-video registration")
        print("Origin return: one animated UIKit pop to Home, Dynamics, nested Search and standalone Search; normal Back and tab isolation passed")
    }
}
