import SwiftUI
import UIKit

@MainActor
enum ItemOriginChecks {
    private final class Selection: ObservableObject {
        @Published var video: Int?
    }

    // Each page owns the item binding for the video opened from that page.
    // The attached marker lets the check access the currently displayed page's state.
    private struct Probe: UIViewRepresentable {
        final class Marker: UIView {
            weak var selection: Selection?
            var video: Int?
        }

        let selection: Selection
        let video: Int?

        func makeUIView(context: Context) -> Marker { Marker() }
        func updateUIView(_ marker: Marker, context: Context) {
            marker.selection = selection
            marker.video = video
        }
    }

    private struct Page: View {
        let video: Int?
        @StateObject private var selection = Selection()

        var body: some View {
            VStack {
                if let video {
                    Text("Video \(video)")
                    PlayerHomeHeader(back: AnyView(Text("Back")), shown: true, headroom: 0)
                } else {
                    Text("Dynamics")
                }
            }
            .background(Probe(selection: selection, video: video))
            .navigationDestination(item: $selection.video) { next in Page(video: next) }
        }
    }

    private struct Failure: Error, CustomStringConvertible { let description: String }

    private static func find<T: UIView>(_ type: T.Type, in view: UIView?,
                                        matching: (T) -> Bool) -> T? {
        guard let view, view.window != nil else { return nil }
        if let result = view as? T, matching(result) { return result }
        for child in view.subviews {
            if let result = find(type, in: child, matching: matching) { return result }
        }
        return nil
    }

    private static func navigation(in controller: UIViewController) -> UINavigationController? {
        if let nav = controller as? UINavigationController { return nav }
        for child in controller.children {
            if let nav = navigation(in: child) { return nav }
        }
        return nil
    }

    private static func wait(_ message: @autoclosure () -> String, until ready: () -> Bool) async throws {
        for _ in 0..<200 {
            if ready() { return }
            try await Task.sleep(for: .milliseconds(25))
        }
        throw Failure(description: message())
    }

    static func run(in controller: UIViewController) async throws {
        let host = UIHostingController(rootView: NavigationStack { Page(video: nil) })
        controller.addChild(host)
        host.view.frame = controller.view.bounds
        controller.view.addSubview(host.view)
        host.didMove(toParent: controller)
        defer {
            host.willMove(toParent: nil)
            host.view.removeFromSuperview()
            host.removeFromParent()
        }
        func marker(_ video: Int?, in nav: UINavigationController?) -> Probe.Marker? {
            find(Probe.Marker.self, in: nav?.topViewController?.viewIfLoaded) { $0.video == video }
        }
        try await wait("Item route's Dynamics page did not appear") {
            marker(nil, in: navigation(in: host))?.selection != nil
        }
        guard let nav = navigation(in: host), let source = nav.topViewController,
              let rootSelection = marker(nil, in: nav)?.selection else {
            throw Failure(description: "Item route has no Dynamics source controller")
        }
        let originalCount = nav.viewControllers.count
        for ids in [[1, 2, 3], [4]] {
            var selection = rootSelection
            for id in ids {
                let previous = nav.topViewController
                selection.video = id
                try await wait("Item route: video \(id) missing, stack count=\(nav.viewControllers.count)") {
                    nav.topViewController !== previous && nav.transitionCoordinator == nil
                        && marker(id, in: nav)?.selection != nil
                        && find(UIButton.self, in: nav.topViewController?.viewIfLoaded) {
                            $0.accessibilityIdentifier == "player.returnToSource"
                        } != nil
                }
                guard let next = marker(id, in: nav)?.selection else {
                    throw Failure(description: "Item route lost the active video binding")
                }
                selection = next
            }
            guard rootSelection.video == ids.first, nav.viewControllers.count == originalCount + ids.count,
                  let shortcut = find(UIButton.self, in: nav.topViewController?.viewIfLoaded, matching: {
                      $0.accessibilityIdentifier == "player.returnToSource"
                  }) else { throw Failure(description: "Item route did not create the expected video chain \(ids)") }
            shortcut.sendActions(for: .touchUpInside)
            try await wait("Item route did not restore Dynamics after \(ids): root item=\(String(describing: rootSelection.video)), same top=\(nav.topViewController === source), count=\(nav.viewControllers.count)") {
                nav.topViewController === source && nav.viewControllers.count == originalCount
                    && nav.transitionCoordinator == nil && rootSelection.video == nil
                    && marker(nil, in: nav)?.selection === rootSelection
            }
        }
        print("SwiftUI item-bound Dynamics returned from three videos, cleared its item and opened a fresh video.")
    }
}
