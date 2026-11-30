import CoreGraphics
import Foundation

enum CardCoverBlend {
    // Project the on-screen clip size onto the path from full page to card. A full-width
    // destination still folds vertically, and dragging back retraces the same blend.
    static func opacity(open: CGSize, current: CGSize, target: CGSize) -> CGFloat {
        let dw = open.width - target.width, dh = open.height - target.height
        let span = dw * dw + dh * dh
        guard span > 4 else { return 0 }
        let progress = ((open.width - current.width) * dw + (open.height - current.height) * dh) / span
        let t = min(1, max(0, (progress - 0.015) / 0.88))
        return t + t * t * (1 - t)
    }

    // Initially the card picture fills the moving player. At landing its visible crop must
    // be identical to the list's cover, including when a portrait player closes into a row.
    static func imageFrame(hero: CGSize, cover: CGSize, alpha: CGFloat) -> CGRect {
        let fill = max(hero.width / cover.width, hero.height / cover.height)
        // The host clamps its closing page transform to 0.05...1.5.
        let landingScale = min(1.5, max(0.05, max(cover.width / hero.width, cover.height / hero.height)))
        let scale = fill + (1 / landingScale - fill) * alpha
        let size = CGSize(width: cover.width * scale, height: cover.height * scale)
        let x: CGFloat = (hero.width - size.width) * 0.5
        let y: CGFloat = (hero.height - size.height) * 0.5
        return CGRect(origin: CGPoint(x: x, y: y), size: size)
    }
}

#if os(iOS)
import UIKit

private extension CGRect {
    var usableCoverRect: Bool {
        origin.x.isFinite && origin.y.isFinite && width.isFinite && height.isFinite && width > 1 && height > 1
    }
}

@MainActor
private final class ClosingCardCover: UIView {
    private weak var page: UIView?
    private weak var stage: UIView?
    private weak var ground: UIView?
    private weak var dim: UIView?
    private weak var initialWindow: UIWindow?
    private let picture: UIImageView
    private let openSize: CGSize
    private let coverSize: CGSize
    private let targetSize: CGSize
    private var link: CADisplayLink?

    init(page: UIView, stage: UIView, ground: UIView, dim: UIView, hero: CGRect, open: CGSize,
         target: CGSize, cover: CGSize, image: UIImage) {
        self.page = page
        self.stage = stage
        self.ground = ground
        self.dim = dim
        self.initialWindow = ground.window
        self.openSize = open
        self.targetSize = target
        self.coverSize = cover
        self.picture = UIImageView(image: image)
        super.init(frame: hero)
        isUserInteractionEnabled = false
        accessibilityElementsHidden = true
        clipsToBounds = true
        backgroundColor = .black
        alpha = 0
        picture.clipsToBounds = true
        picture.contentMode = .scaleAspectFill
        picture.frame = CardCoverBlend.imageFrame(hero: bounds.size, cover: cover, alpha: 0)
        addSubview(picture)
    }

    required init?(coder: NSCoder) { return nil }

    func start() {
        guard let page else { return }
        for previous in page.subviews.compactMap({ $0 as? ClosingCardCover }) { previous.finish() }
        page.addSubview(self)
        let link = CADisplayLink(target: self, selector: #selector(tick))
        self.link = link
        link.add(to: .main, forMode: .common)
    }

    override func didMoveToWindow() {
        super.didMoveToWindow()
        if link != nil, window == nil || window !== initialWindow { finish() }
    }

    private func finish() {
        link?.invalidate()
        link = nil
        if superview != nil { removeFromSuperview() }
    }

    @objc private func tick() {
        guard let page, let stage, let ground, dim?.superview === ground,
              stage.superview === ground, page === stage || page.isDescendant(of: stage),
              let initialWindow, window === initialWindow else { finish(); return }

        // In one host layout the page is its own stage. Its mask then lives in the
        // transformed page's local coordinates. During a drag there may be no mask yet.
        let source = stage.layer.mask != nil ? stage : page
        let current: CGRect
        if let presented = source.layer.presentation(), let parent = ground.layer.presentation() {
            current = presented.convert(presented.mask?.frame ?? presented.bounds, to: parent)
        } else {
            current = source.layer.convert(source.layer.mask?.frame ?? source.bounds, to: ground.layer)
        }
        guard current.usableCoverRect else { return }
        let amount = CardCoverBlend.opacity(open: openSize, current: current.size, target: targetSize)
        guard alpha != amount else { return }
        UIView.performWithoutAnimation {
            alpha = amount
            picture.frame = CardCoverBlend.imageFrame(hero: bounds.size, cover: coverSize, alpha: amount)
        }
    }
}

// Some list layouts supply a marker rather than a decoded cover. The marker is only a
// transparent location label. Capture the underlying list, cropped to the verified label.
@MainActor
private func snapshotCover(under: UIView, marker: UIView?, in ground: UIView, cover: CGRect) -> UIImage? {
    guard let marker, marker.window === ground.window, marker.isDescendant(of: under), !marker.isHidden else { return nil }
    let actual = marker.convert(marker.bounds, to: ground)
    guard abs(actual.minX - cover.minX) < 2, abs(actual.minY - cover.minY) < 2,
          abs(actual.width - cover.width) < 2, abs(actual.height - cover.height) < 2 else { return nil }
    let rect = under.convert(cover, from: ground)
    guard rect.usableCoverRect, under.bounds.insetBy(dx: -1, dy: -1).contains(rect) else { return nil }
    let format = UIGraphicsImageRendererFormat(for: under.traitCollection)
    var complete = false
    let image = UIGraphicsImageRenderer(size: rect.size, format: format).image { renderer in
        renderer.cgContext.translateBy(x: -rect.minX, y: -rect.minY)
        complete = under.drawHierarchy(in: under.bounds, afterScreenUpdates: true)
    }
    return complete ? image : nil
}

// Called on the main thread after the official custom close has laid out its destination
// but before either list or player is transformed. Geometry is in the transition container.
@MainActor
@_cdecl("LiLite150BeginCardCover")
public func beginCardCover(_ pagePointer: UnsafeRawPointer, _ underPointer: UnsafeRawPointer,
                           _ stagePointer: UnsafeRawPointer, _ coverPointer: UnsafeRawPointer,
                           _ heroPointer: UnsafeRawPointer, _ targetPointer: UnsafeRawPointer,
                           _ imagePointer: UnsafeRawPointer?, _ markerPointer: UnsafeRawPointer?,
                           _ dimPointer: UnsafeRawPointer) {
    let page = Unmanaged<UIView>.fromOpaque(pagePointer).takeUnretainedValue()
    let under = Unmanaged<UIView>.fromOpaque(underPointer).takeUnretainedValue()
    let stage = Unmanaged<UIView>.fromOpaque(stagePointer).takeUnretainedValue()
    let dim = Unmanaged<UIView>.fromOpaque(dimPointer).takeUnretainedValue()
    guard let ground = stage.superview, let window = ground.window, under.window === window,
          dim.superview === ground, page === stage || page.isDescendant(of: stage) else { return }
    let cover = coverPointer.load(as: CGRect.self)
    let hero = page.convert(heroPointer.load(as: CGRect.self), from: ground)
    let target = targetPointer.load(as: CGRect.self)
    let open = page.convert(page.bounds, to: ground)
    guard cover.usableCoverRect, hero.usableCoverRect, target.usableCoverRect, open.usableCoverRect,
          hero.intersects(page.bounds), cover.intersects(target), target.intersects(ground.bounds) else { return }
    let image = imagePointer.map { Unmanaged<UIImage>.fromOpaque($0).takeUnretainedValue() }
    let marker = markerPointer.map { Unmanaged<UIView>.fromOpaque($0).takeUnretainedValue() }
    guard let coverImage = image ?? snapshotCover(under: under, marker: marker, in: ground, cover: cover),
          coverImage.size.width > 0, coverImage.size.height > 0 else { return }
    ClosingCardCover(page: page, stage: stage, ground: ground, dim: dim, hero: hero, open: open.size,
                     target: target.size, cover: cover.size, image: coverImage).start()
}
#endif
