import SwiftUI
import UIKit

@MainActor
private struct PlayerHomeControl: UIViewRepresentable {
    let shown: Bool

    final class Button: UIButton {
        override var isHighlighted: Bool {
            didSet {
                guard isHighlighted != oldValue else { return }
                UIView.animate(withDuration: 0.20, delay: 0, usingSpringWithDamping: 0.7,
                               initialSpringVelocity: 0, options: [.allowUserInteraction, .beginFromCurrentState]) {
                    self.transform = self.isHighlighted ? CGAffineTransform(scaleX: 0.86, y: 0.86) : .identity
                    self.alpha = self.isHighlighted ? 0.6 : 1
                }
            }
        }
    }

    func makeUIView(context: Context) -> UIButton {
        let button = Button(type: .custom)
        let symbol = UIImage.SymbolConfiguration(pointSize: 18, weight: .medium)
        button.setImage(UIImage(systemName: "house", withConfiguration: symbol), for: .normal)
        button.tintColor = .white
        button.imageView?.layer.shadowColor = UIColor.black.cgColor
        button.imageView?.layer.shadowOpacity = 0.35
        button.imageView?.layer.shadowRadius = 2
        button.imageView?.layer.shadowOffset = CGSize(width: 0, height: 1)
        button.imageView?.clipsToBounds = false
        button.accessibilityLabel = "返回首页"
        button.accessibilityIdentifier = "player.returnHome"
        button.addAction(UIAction { _ in HomeNavigation.returnToHome() }, for: .touchUpInside)
        return button
    }

    func updateUIView(_ button: UIButton, context: Context) {
        button.isEnabled = shown
        button.isUserInteractionEnabled = shown
        button.isAccessibilityElement = shown
        button.accessibilityElementsHidden = !shown
    }
}

// The stock Back already includes its own leading/top inset, press style and dismiss
// action. Only the new control needs the corresponding vertical alignment and animation.
struct PlayerHomeHeader: View {
    let back: AnyView
    let shown: Bool
    let headroom: CGFloat

    var body: some View {
        HStack(alignment: .top, spacing: 0) {
            back
            PlayerHomeControl(shown: shown)
                .frame(width: 44, height: 44)
                .padding(.top, headroom + 2)
                .opacity(shown ? 1 : 0)
                .offset(y: shown ? 0 : -12)
                .allowsHitTesting(shown)
                .accessibilityHidden(!shown)
                .animation(.timingCurve(0.68, 0.8, 0.42, 0.99, duration: shown ? 0.20 : 0.15),
                           value: shown)
        }
    }
}

@MainActor
@_cdecl("LiLite152WriteHomeHeader")
public func writeHomeHeader(_ nativeBack: UnsafeMutableRawPointer, _ shown: Int32,
                            _ headroom: Double, _ result: UnsafeMutableRawPointer) {
    let back = nativeBack.assumingMemoryBound(to: AnyView.self).move()
    let view = PlayerHomeHeader(back: back, shown: shown != 0, headroom: CGFloat(headroom))
    result.assumingMemoryBound(to: AnyView.self).initialize(to: AnyView(view))
}
