import SwiftUI
import UIKit

@MainActor
private struct PlayerOriginControl: UIViewRepresentable {
    @Environment(\.dismiss) private var dismiss
    @Environment(\.isPresented) private var isPresented
    let shown: Bool

    init(shown: Bool) { self.shown = shown }

    final class Button: UIButton {
        private weak var registeredVideo: UIViewController?
        var closePresentation: (() -> Void)?
        var closeDestination: (() -> Void)?

        override func didMoveToWindow() {
            super.didMoveToWindow()
            registeredVideo = nil
            registerVideoIfNeeded()
        }

        override func layoutSubviews() {
            super.layoutSubviews()
            registerVideoIfNeeded()
        }

        func registerVideoIfNeeded(refresh: Bool = false) {
            if window != nil, refresh || registeredVideo == nil {
                registeredVideo = HomeNavigation.register(containing: self, dismiss: closeDestination)
            }
        }

        @objc func goToSource() {
            HomeNavigation.returnToSource(from: self) { self.closePresentation?() }
        }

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

    func makeUIView(context: Context) -> Button {
        let button = Button(type: .custom)
        let symbol = UIImage.SymbolConfiguration(pointSize: 18, weight: .medium)
        button.setImage(UIImage(systemName: "arrow.uturn.backward", withConfiguration: symbol), for: .normal)
        button.tintColor = .white
        button.imageView?.layer.shadowColor = UIColor.black.cgColor
        button.imageView?.layer.shadowOpacity = 0.35
        button.imageView?.layer.shadowRadius = 2
        button.imageView?.layer.shadowOffset = CGSize(width: 0, height: 1)
        button.imageView?.clipsToBounds = false
        button.accessibilityLabel = "返回来源页"
        button.accessibilityHint = "回到打开第一个视频的位置"
        button.accessibilityIdentifier = "player.returnToSource"
        button.addTarget(button, action: #selector(Button.goToSource), for: .touchUpInside)
        return button
    }

    func updateUIView(_ button: Button, context: Context) {
        let dismiss = self.dismiss
        button.closePresentation = { withAnimation { dismiss() } }
        button.closeDestination = isPresented ? { dismiss() } : nil
        button.registerVideoIfNeeded(refresh: true)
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
            PlayerOriginControl(shown: shown)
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
