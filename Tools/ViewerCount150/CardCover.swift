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

    func interpolated(to end: CGRect, by weight: CGFloat) -> CGRect {
        CGRect(x: minX + (end.minX - minX) * weight, y: minY + (end.minY - minY) * weight,
               width: width + (end.width - width) * weight, height: height + (end.height - height) * weight)
    }

    func coversSameCard(as other: CGRect) -> Bool {
        let overlap = intersection(other)
        guard overlap.usableCoverRect else { return false }
        return overlap.width * overlap.height >= 0.75 * max(width * height, other.width * other.height)
    }
}

@MainActor
private final class TravellingCover: UIView {
    private let hero = UIView()
    private let imageView: UIImageView

    init(image: UIImage) {
        imageView = UIImageView(image: image)
        super.init(frame: .zero)
        isUserInteractionEnabled = false
        accessibilityElementsHidden = true
        clipsToBounds = true
        layer.cornerCurve = .continuous
        hero.clipsToBounds = true
        hero.backgroundColor = .black
        imageView.contentMode = .scaleAspectFill
        imageView.clipsToBounds = true
        hero.addSubview(imageView)
        addSubview(hero)
        alpha = 0
    }

    required init?(coder: NSCoder) { nil }

    func place(clip: CGRect, radius: CGFloat, hero heroFrame: CGRect, picture: CGRect) {
        frame = clip
        layer.cornerRadius = radius
        hero.frame = heroFrame.offsetBy(dx: -clip.minX, dy: -clip.minY)
        imageView.frame = picture.offsetBy(dx: -heroFrame.minX, dy: -heroFrame.minY)
    }
}

// This transparent view belongs to the closing player so a replaced scene can clean itself
// up. The image belongs to the transition container: fading or repainting the player must
// not change an already visible cover. The player's presentation geometry drives both.
@MainActor
private final class ClosingCardCover: UIView {
    private weak var page: UIView?
    private weak var stage: UIView?
    private weak var under: UIView?
    private weak var ground: UIView?
    private weak var dim: UIView?
    private weak var initialWindow: UIWindow?
    private let sheet: TravellingCover
    private let openSize: CGSize
    private let coverSize: CGSize
    private let targetSize: CGSize
    private let cardInList: CGRect
    private let coverInList: CGRect
    private var landingConfirmed = false
    private var cardRadiusInList: CGFloat = 0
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
        self.sheet = TravellingCover(image: image)
        super.init(frame: hero)
        isUserInteractionEnabled = false
        accessibilityElementsHidden = true
        alpha = 0
    }

    required init?(coder: NSCoder) { nil }

    func start() {
        guard let page, let stage, let ground else { return }
        for previous in page.subviews.compactMap({ $0 as? ClosingCardCover }) { previous.finish() }
        page.addSubview(self)
        ground.insertSubview(sheet, aboveSubview: stage)
        let link = CADisplayLink(target: self, selector: #selector(tick))
        self.link = link
        link.add(to: .main, forMode: .common)
    }

    override func didMoveToWindow() {
        super.didMoveToWindow()
        if link != nil, !landingConfirmed, window == nil || window !== initialWindow { finish() }
    }

    private func finish(keepSheet: Bool = false) {
        link?.invalidate()
        link = nil
        if !keepSheet { sheet.removeFromSuperview() }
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

    private func handToList() {
        guard landingConfirmed, let under, let initialWindow, under.window === initialWindow else {
            finish()
            return
        }
        let cover = sheet
        UIView.performWithoutAnimation {
            under.addSubview(cover)
            cover.place(clip: cardInList, radius: cardRadiusInList, hero: coverInList, picture: coverInList)
        }
        finish(keepSheet: true)
        UIView.animate(withDuration: 0.12, delay: 0, options: [.curveEaseIn, .allowUserInteraction]) {
            cover.alpha = 0
        } completion: { _ in cover.removeFromSuperview() }
    }

    @objc private func tick() {
        guard let under, let initialWindow, under.window === initialWindow else { finish(); return }
        guard let ground, dim?.superview === ground else { handToList(); return }
        guard let page, let stage, stage.superview === ground, page === stage || page.isDescendant(of: stage)
        else { if !landingConfirmed { finish() }; return }

        let groundLayer: CALayer, pageLayer: CALayer, stageLayer: CALayer, listLayer: CALayer
        if let g = ground.layer.presentation(), let p = page.layer.presentation(),
           let s = stage.layer.presentation(), let u = under.layer.presentation() {
            (groundLayer, pageLayer, stageLayer, listLayer) = (g, p, s, u)
        } else {
            (groundLayer, pageLayer, stageLayer, listLayer) = (ground.layer, page.layer, stage.layer, under.layer)
        }
        let visible = clip(in: groundLayer, stage: stageLayer, page: pageLayer)
        guard visible.frame.usableCoverRect else { return }
        let amount = CardCoverBlend.opacity(open: openSize, current: visible.frame.size, target: targetSize)
        let imageInHero = CardCoverBlend.imageFrame(hero: bounds.size, cover: coverSize, alpha: amount)
        var hero = pageLayer.convert(frame, to: groundLayer)
        var image = pageLayer.convert(imageInHero.offsetBy(dx: frame.minX, dy: frame.minY), to: groundLayer)
        let destinationCover = listLayer.convert(coverInList, to: groundLayer)
        let fadingOut = stage.alpha <= 0.001
        if fadingOut && !landingConfirmed {
            let target = under.layer.convert(cardInList, to: ground.layer)
            let card = listLayer.convert(cardInList, to: groundLayer)
            var end = clip(in: ground.layer, stage: stage.layer, page: page.layer)
            if stage === page, !end.frame.coversSameCard(as: target), let spring = springLanding(of: stage.layer) {
                end = spring
            }
            if end.frame.coversSameCard(as: target) {
                landingConfirmed = true
                cardRadiusInList = end.radius * cardInList.width / max(1, target.width)
            } else if visible.frame.coversSameCard(as: card)
                        || (amount > 0.8 && image.intersection(visible.frame).coversSameCard(as: destinationCover)) {
                // The thumbnail may be in place while the detail text beneath it is still folding.
                landingConfirmed = true
                cardRadiusInList = visible.radius * cardInList.width / max(1, card.width)
            }
        }
        // Replacing a held transform can briefly present the full-size model. Keep the
        // complete previous pose, including the picture's position, across that sample.
        if landingConfirmed && amount < alpha { return }
        let stageOpacity = CGFloat(stageLayer.opacity)
        if landingConfirmed {
            // Settle onto the list's moving thumbnail as the player loses visibility.
            // At zero player opacity the same sheet is already at the handoff position.
            let weight = (1 - stageOpacity) * amount
            hero = hero.interpolated(to: destinationCover, by: weight)
            image = image.interpolated(to: destinationCover, by: weight)
        }
        UIView.performWithoutAnimation {
            alpha = amount
            // A missing origin recedes without reaching the thumbnail. In that case the
            // image fades with the player and is discarded when the original scene ends.
            sheet.alpha = fadingOut && !landingConfirmed ? amount * stageOpacity : amount
            sheet.place(clip: visible.frame, radius: visible.radius, hero: hero, picture: image)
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
