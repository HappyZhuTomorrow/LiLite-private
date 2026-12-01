import SwiftUI
import UIKit

// Run the real header action inside SwiftUI's UINavigationController-backed NavigationStack.
// A UIKit stack that looks correct for one frame is insufficient: its bound SwiftUI path
// must also stay at the source on the next update and accept another push.
@MainActor
enum SwiftUIOriginChecks {
    private enum Page: Hashable { case search, video(Int) }

    private final class Journey: ObservableObject {
        @Published var path: [Page] = []
        weak var source: SourceMemory?
        var visibleVideo: Int?
    }

    private final class SourceMemory: ObservableObject {
        @Published var query = ""
    }

    private struct SourceProbe: UIViewRepresentable {
        final class Marker: UIView { weak var memory: SourceMemory? }
        let memory: SourceMemory

        func makeUIView(context: Context) -> Marker { Marker() }
        func updateUIView(_ view: Marker, context: Context) { view.memory = memory }
    }

    private struct Source: View {
        let title: String
        let journey: Journey
        @StateObject private var memory = SourceMemory()

        var body: some View {
            VStack {
                Text(title)
                TextField("Query", text: $memory.query)
                    .background(SourceProbe(memory: memory))
            }
            .onAppear {
                journey.visibleVideo = nil
                journey.source = memory
            }
        }
    }

    private struct Flow: View {
        let title: String
        @ObservedObject var journey: Journey

        var body: some View {
            NavigationStack(path: $journey.path) {
                Source(title: title, journey: journey)
                    .navigationDestination(for: Page.self) { page in
                        switch page {
                        case .search:
                            Source(title: "Search results", journey: journey)
                        case .video(let index):
                            PlayerHomeHeader(back: AnyView(Text("Back")), shown: true, headroom: 0)
                                .onAppear { journey.visibleVideo = index }
                        }
                    }
            }
        }
    }

    private struct Failure: Error, CustomStringConvertible { let description: String }

    private static func button(in view: UIView) -> UIButton? {
        if let button = view as? UIButton, button.accessibilityIdentifier == "player.returnToSource" { return button }
        for child in view.subviews {
            if let found = button(in: child) { return found }
        }
        return nil
    }

    private static func hasSource(_ memory: SourceMemory, in view: UIView?) -> Bool {
        guard let view, view.window != nil else { return false }
        if let marker = view as? SourceProbe.Marker { return marker.memory === memory }
        return view.subviews.contains { hasSource(memory, in: $0) }
    }

    private static func navigation(in controller: UIViewController) -> UINavigationController? {
        if let nav = controller as? UINavigationController { return nav }
        for child in controller.children {
            if let found = navigation(in: child) { return found }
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

    static func run(in parent: UIViewController) async throws {
        for (title, depth) in [("Home", 1), ("Dynamics", 2), ("Search", 3)] {
            let journey = Journey()
            let host = UIHostingController(rootView: Flow(title: title, journey: journey))
            parent.addChild(host)
            host.view.frame = parent.view.bounds
            parent.view.addSubview(host.view)
            host.didMove(toParent: parent)
            defer {
                host.willMove(toParent: nil)
                host.view.removeFromSuperview()
                host.removeFromParent()
            }
            try await wait("\(title) SwiftUI stack did not appear") {
                guard let memory = journey.source, let nav = navigation(in: host) else { return false }
                return nav.transitionCoordinator == nil && hasSource(memory, in: nav.topViewController?.viewIfLoaded)
            }
            guard let nav = navigation(in: host) else { throw Failure(description: "No SwiftUI navigation controller") }
            if title == "Search" {
                let previous = journey.source
                journey.path.append(.search)
                try await wait("Search results did not appear") {
                    guard let memory = journey.source, memory !== previous else { return false }
                    return nav.transitionCoordinator == nil && hasSource(memory, in: nav.topViewController?.viewIfLoaded)
                }
            }
            guard let source = nav.topViewController, let memory = journey.source else {
                throw Failure(description: "\(title) source missing")
            }
            let originalPath = journey.path
            memory.query = "kept-\(title)"
            func push(_ index: Int) async throws {
                let before = nav.topViewController
                journey.path.append(.video(index))
                try await wait("\(title) video \(index) not ready") {
                    guard journey.visibleVideo == index, nav.topViewController !== before,
                          nav.transitionCoordinator == nil, let view = nav.topViewController?.viewIfLoaded else { return false }
                    return button(in: view)?.window != nil
                }
            }

            // Repeat on the same stack after its first return to catch stale page markers.
            for levels in [depth, 1] {
                for index in 1...levels { try await push(index) }
                guard let view = nav.topViewController?.viewIfLoaded, let trigger = button(in: view) else {
                    throw Failure(description: "\(title) source button missing")
                }
                let registered = HomeNavigation.register(containing: trigger)
                let snapshotBefore = nav.viewControllers.map { String(describing: type(of: $0)) }
                trigger.sendActions(for: .touchUpInside)
                func diagnostic() -> String {
                    "\(title) failed to restore its source after \(levels) video(s). "
                    + "path=\(journey.path), sameTop=\(nav.topViewController === source), "
                    + "sameSource=\(hasSource(memory, in: source.viewIfLoaded)), "
                    + "visibleVideo=\(String(describing: journey.visibleVideo)), busy=\(nav.transitionCoordinator != nil), "
                    + "owner=\(String(describing: registered.map { type(of: $0) })), before=\(snapshotBefore), "
                    + "after=\(nav.viewControllers.map { String(describing: type(of: $0)) })"
                }
                try await wait(diagnostic()) {
                    nav.topViewController === source && nav.transitionCoordinator == nil
                        && journey.path == originalPath && hasSource(memory, in: source.viewIfLoaded)
                }
                guard memory.query == "kept-\(title)" else {
                    throw Failure(description: "\(title) source state lost")
                }
            }
        }
        print("SwiftUI Home, Dynamics and nested Search retained their original controller, path and input after a subsequent re-entry.")
    }
}
