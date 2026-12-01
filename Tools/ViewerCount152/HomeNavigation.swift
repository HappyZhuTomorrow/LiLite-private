import Foundation

@MainActor
enum HomeNavigation {
    static func returnToHome() {
        // The app's existing root-link handler selects Home and discards the nested stack.
        NotificationCenter.default.post(name: Notification.Name("pili.routes.returnHome"), object: nil)
    }
}
