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

    func coversSameCard(as other: CGRect) -> Bool {
        let overlap = intersection(other)
        guard overlap.usableCoverRect else { return false }
        return overlap.width * overlap.height >= 0.75 * max(width * height, other.width * other.height)
    }
}

@MainActor
private final class CardCoverBacking: UIView {
    private let card = UIView()
    private let imageView: UIImageView

    init(image: UIImage) {
        imageView = UIImageView(image: image)
        super.init(frame: .zero)
        isUserInteractionEnabled = false
        accessibilityElementsHidden = true
        clipsToBounds = true
        layer.cornerCurve = .continuous
        card.clipsToBounds = true
        card.layer.cornerCurve = .continuous
        imageView.clipsToBounds = true
        imageView.contentMode = .scaleAspectFill
        card.addSubview(imageView)
        addSubview(card)
    }

    required init?(coder: NSCoder) { nil }

    func place(clip: CGRect, radius: CGFloat, cardFrame: CGRect, cardRadius: CGFloat, cover: CGRect) {
        frame = clip
        layer.cornerRadius = radius
        card.frame = cardFrame.offsetBy(dx: -clip.minX, dy: -clip.minY)
        card.layer.cornerRadius = cardRadius
        imageView.frame = cover.offsetBy(dx: -cardFrame.minX, dy: -cardFrame.minY)
    }
}

@MainActor
private final class ClosingCardCover: UIView {
    private weak var page: UIView?
    private weak var stage: UIView?
    private weak var under: UIView?
    private weak var ground: UIView?
    private weak var dim: UIView?
    private weak var initialWindow: UIWindow?
    private let picture: UIImageView
    private let openSize: CGSize
    private let coverSize: CGSize
    private let targetSize: CGSize
    private let cardInList: CGRect
    private let coverInList: CGRect
    private let initialStageAlpha: CGFloat
    private var backing: CardCoverBacking?
    private var cardRadiusInList: CGFloat = 0
    private var previousClip: (frame: CGRect, radius: CGFloat)?
    private var link: CADisplayLink?

    init(page: UIView, stage: UIView, under: UIView, ground: UIView, dim: UIView, hero: CGRect,
         open: CGSize, target: CGRect, cover: CGRect, image: UIImage) {
        self.page = page
        self.stage = stage
        self.under = under
        self.ground = ground
        self.dim = dim
        self.initialWindow = ground.window
        self.openSize = open
        self.targetSize = target.size
        self.coverSize = cover.size
        self.cardInList = under.convert(target, from: ground)
        self.coverInList = under.convert(cover, from: ground)
        self.initialStageAlpha = stage.alpha
        self.picture = UIImageView(image: image)
        super.init(frame: hero)
        isUserInteractionEnabled = false
        accessibilityElementsHidden = true
        clipsToBounds = true
        backgroundColor = .black
        alpha = 0
        picture.clipsToBounds = true
        picture.contentMode = .scaleAspectFill
        picture.frame = CardCoverBlend.imageFrame(hero: bounds.size, cover: cover.size, alpha: 0)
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
        // On a completed pop the host removes the player before it reveals the list.
        if link != nil, backing == nil, window == nil || window !== initialWindow { finish() }
    }

    private func finish() {
        link?.invalidate()
        link = nil
        backing?.removeFromSuperview()
        backing = nil
        if superview != nil { removeFromSuperview() }
    }

    private func clip(in ground: CALayer, stage: CALayer, page: CALayer) -> (frame: CGRect, radius: CGFloat) {
        let source = stage.mask == nil ? page : stage
        let local = source.mask?.frame ?? source.bounds
        let frame = source.convert(local, to: ground)
        let radius = source.mask?.cornerRadius ?? source.cornerRadius
        return (frame, radius * frame.width / max(1, local.width))
    }

    // The shared stage is a direct child of ground. Its model mask already contains the
    // final rectangle in page-local coordinates, but an explicit CA spring owns the page
    // transform. Apply that spring's real endpoint about the layer's anchor to read the
    // destination without waiting for the presentation to reach it.
    private func springLanding(of stage: CALayer) -> (frame: CGRect, radius: CGFloat)? {
        guard let mask = stage.mask, mask.frame.usableCoverRect else { return nil }
        for key in (stage.animationKeys() ?? []).reversed() {
            guard let spring = stage.animation(forKey: key) as? CABasicAnimation,
                  spring.keyPath == "transform", let end = spring.toValue as? NSValue,
                  String(cString: end.objCType).hasPrefix("{CATransform3D=") else { continue }
            let transform = end.caTransform3DValue
            guard CATransform3DIsAffine(transform) else { continue }
            let anchorX = stage.bounds.minX + stage.anchorPoint.x * stage.bounds.width
            let anchorY = stage.bounds.minY + stage.anchorPoint.y * stage.bounds.height
            let frame = mask.frame.offsetBy(dx: -anchorX, dy: -anchorY)
                .applying(CATransform3DGetAffineTransform(transform))
                .offsetBy(dx: stage.position.x, dy: stage.position.y)
            return (frame, mask.cornerRadius * frame.width / mask.frame.width)
        }
        return nil
    }

    // Put an opaque copy at the destination, underneath the fading player but above its shadow.
    // Only the intersection with the travelling clip is visible. The original cover remains
    // attached to the video and UIKit blends the two as the travelling stage loses opacity.
    private func supportLanding(stage: UIView, page: UIView, under: UIView, ground: UIView,
                                underLayer: CALayer, groundLayer: CALayer, clipFrame: CGRect, radius: CGFloat) {
        guard stage.alpha < initialStageAlpha - 0.001 else {
            backing?.removeFromSuperview()
            backing = nil
            return
        }
        let card = underLayer.convert(cardInList, to: groundLayer)
        let cover = underLayer.convert(coverInList, to: groundLayer)
        var landing = clip(in: ground.layer, stage: stage.layer, page: page.layer)
        let target = under.layer.convert(cardInList, to: ground.layer)
        // When page is its own stage the host can animate its transform with an explicit
        // CA animation. The mask's model frame is then expressed in the *ending* page's
        // coordinates even though the page's model transform still describes the start.
        // Accept the actual on-screen landing as well. A receding, off-target page fails both.
        if stage === page, !landing.frame.coversSameCard(as: target), let end = springLanding(of: stage.layer) {
            landing = end
        }
        let modelMatches = landing.frame.coversSameCard(as: target)
        guard modelMatches || clipFrame.coversSameCard(as: card),
              clipFrame.intersects(cover), let image = picture.image else {
            backing?.removeFromSuperview()
            backing = nil
            return
        }
        let sheet = backing ?? CardCoverBacking(image: image)
        if backing == nil {
            backing = sheet
            ground.insertSubview(sheet, belowSubview: stage)
        }
        cardRadiusInList = modelMatches
            ? landing.radius * cardInList.width / max(1, target.width)
            : radius * cardInList.width / max(1, card.width)
        let cardRadius = cardRadiusInList * card.width / max(1, cardInList.width)
        sheet.place(clip: clipFrame, radius: radius, cardFrame: card, cardRadius: cardRadius, cover: cover)
    }

    private func handToList() {
        guard let sheet = backing, let under, let initialWindow, under.window === initialWindow else {
            finish()
            return
        }
        backing = nil
        // Keep the last frame in the returning list's own coordinates across the host's
        // teardown transaction. Reveal its live thumbnail and badges without a luminance cut.
        UIView.performWithoutAnimation {
            under.addSubview(sheet)
            sheet.place(clip: cardInList, radius: cardRadiusInList, cardFrame: cardInList,
                        cardRadius: cardRadiusInList, cover: coverInList)
        }
        finish()
        UIView.animate(withDuration: 0.12, delay: 0, options: [.curveEaseIn, .allowUserInteraction]) {
            sheet.alpha = 0
        } completion: { _ in sheet.removeFromSuperview() }
    }

    @objc private func tick() {
        guard let under, let initialWindow, under.window === initialWindow else { finish(); return }
        guard let ground, dim?.superview === ground else { handToList(); return }
        guard let page, let stage, stage.superview === ground, page === stage || page.isDescendant(of: stage)
        else { if backing == nil { finish() }; return }

        // In one host layout the page is its own stage. Its mask then lives in the
        // transformed page's local coordinates. During a drag there may be no mask yet.
        let groundLayer: CALayer, pageLayer: CALayer, stageLayer: CALayer, underLayer: CALayer
        if let g = ground.layer.presentation(), let p = page.layer.presentation(),
           let s = stage.layer.presentation(), let u = under.layer.presentation() {
            (groundLayer, pageLayer, stageLayer, underLayer) = (g, p, s, u)
        } else {
            // A newly mounted subtree may not have a presentation yet. Conversions must
            // stay within a single tree even for that first frame.
            (groundLayer, pageLayer, stageLayer, underLayer) = (ground.layer, page.layer, stage.layer, under.layer)
        }
        var visible = clip(in: groundLayer, stage: stageLayer, page: pageLayer)
        guard visible.frame.usableCoverRect else { return }
        var amount = CardCoverBlend.opacity(open: openSize, current: visible.frame.size, target: targetSize)
        // Replacing the page's held CA transform with its closing spring can expose its
        // full-size model for one display tick. After the host commits the fade, keep the
        // cover already on screen through that gap. A drag before commitment is reversible.
        if stage.alpha < initialStageAlpha - 0.001, amount < alpha, let previousClip {
            amount = alpha
            visible = previousClip
        }
        previousClip = visible
        UIView.performWithoutAnimation {
            if alpha != amount {
                alpha = amount
                picture.frame = CardCoverBlend.imageFrame(hero: bounds.size, cover: coverSize, alpha: amount)
            }
            supportLanding(stage: stage, page: page, under: under, ground: ground, underLayer: underLayer,
                           groundLayer: groundLayer, clipFrame: visible.frame, radius: visible.radius)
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
    ClosingCardCover(page: page, stage: stage, under: under, ground: ground, dim: dim, hero: hero, open: open.size,
                     target: target, cover: cover, image: coverImage).start()
}
#endif
