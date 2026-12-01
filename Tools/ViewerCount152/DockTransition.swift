import UIKit

// A card travelling inside the navigation controller can sit below the tab
// controller's chrome in UIKit's view hierarchy. Reveal the live bar where
// the card no longer covers it, without moving it out of its owning controller.
@MainActor
final class DockReturn: NSObject {
    static let holdKey = "LiLite.cardZoom.tabBar"
    private static let current = NSMapTable<UITabBar, DockReturn>.weakToWeakObjects()
    private static let revealedBy = NSMapTable<UITabBar, AnyObject>.weakToWeakObjects()

    private weak var stage: UIView?
    private weak var page: UIView?
    private weak var shade: UIView?
    private weak var ground: UIView?
    private weak var tabs: UITabBarController?
    private weak var root: UIViewController?
    private weak var hold: AnyObject?
    private let cancelled: () -> Bool
    private let bar: UITabBar
    private let maskLayer = CALayer()
    private let outside = CAShapeLayer()
    private let inside = CAShapeLayer()
    private let priorMask: CALayer?
    private let priorHidden: Bool
    private let priorAlpha: CGFloat
    private let priorInteraction: Bool
    private let priorAccessibility: Bool
    private let priorControllerHidden: Bool
    private var link: CADisplayLink?

    static func isHome(_ tabs: UITabBarController) -> Bool {
        let items = [tabs.tabBar.selectedItem, tabs.selectedViewController?.tabBarItem]
        var names = items.compactMap { $0?.title } + items.compactMap { $0?.accessibilityLabel }
        if #available(iOS 18.0, *), let selected = tabs.selectedTab {
            names += [selected.identifier, selected.title]
        }
        return names.contains { ["home", "discover", "首页", "发现"].contains($0.lowercased()) }
    }

    private static func isSelected(_ nav: UINavigationController, in tabs: UITabBarController) -> Bool {
        guard let selected = tabs.selectedViewController else { return false }
        var branch: UIViewController? = nav
        while let controller = branch {
            if controller === selected { return true }
            branch = controller.parent
        }
        return false
    }

    // The host reconciles controller visibility first and then normally adds an
    // additive opacity ramp. Consume only a return whose own freeze was removed.
    // A fresh opening/closing hold installs its own animation under holdKey.
    static func consumeReveal(for bar: UITabBar) -> Bool {
        guard revealedBy.object(forKey: bar) != nil else { return false }
        revealedBy.removeObject(forKey: bar)
        return bar.layer.animation(forKey: holdKey) == nil
    }

    @discardableResult
    static func begin(stage: UIView, page: UIView, shade: UIView, destination: UIViewController,
                      hold: AnyObject, cancelled: @escaping () -> Bool) -> DockReturn? {
        guard let nav = destination.navigationController, nav.viewControllers.first === destination,
              let tabs = nav.tabBarController, isHome(tabs), isSelected(nav, in: tabs), let ground = stage.superview,
              shade.superview === ground, let window = ground.window, tabs.viewIfLoaded?.window === window,
              stage === page || page.isDescendant(of: stage),
              tabs.tabBar.layer.animation(forKey: holdKey) != nil else { return nil }
        current.object(forKey: tabs.tabBar)?.end(superseded: true)
        let session = DockReturn(stage: stage, page: page, shade: shade, ground: ground,
                                 tabs: tabs, root: destination, hold: hold, cancelled: cancelled)
        current.setObject(session, forKey: session.bar)
        revealedBy.setObject(hold, forKey: session.bar)
        session.start()
        return session
    }

    private init(stage: UIView, page: UIView, shade: UIView, ground: UIView, tabs: UITabBarController,
                 root: UIViewController, hold: AnyObject, cancelled: @escaping () -> Bool) {
        self.stage = stage
        self.page = page
        self.shade = shade
        self.ground = ground
        self.tabs = tabs
        self.root = root
        self.hold = hold
        self.cancelled = cancelled
        bar = tabs.tabBar
        priorMask = bar.layer.mask
        priorHidden = bar.isHidden
        priorAlpha = bar.alpha
        priorInteraction = bar.isUserInteractionEnabled
        priorAccessibility = bar.accessibilityElementsHidden
        if #available(iOS 18.0, *) { priorControllerHidden = tabs.isTabBarHidden }
        else { priorControllerHidden = false }
        super.init()
    }

    private func start() {
        guard let tabs else { return }
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        // An empty mask does not expose the dock for a frame while UIKit lays it out.
        outside.fillRule = .evenOdd
        outside.fillColor = UIColor.white.cgColor
        inside.fillColor = UIColor.white.cgColor
        maskLayer.addSublayer(outside)
        maskLayer.addSublayer(inside)
        bar.layer.mask = maskLayer
        maskLayer.mask = priorMask
        UIView.performWithoutAnimation {
            bar.layer.removeAnimation(forKey: Self.holdKey)
            bar.isUserInteractionEnabled = false
            bar.accessibilityElementsHidden = true
            if #available(iOS 18.0, *), tabs.isTabBarHidden { tabs.setTabBarHidden(false, animated: false) }
            bar.isHidden = false
            bar.alpha = 1
            tabs.view.layoutIfNeeded()
        }
        updateMask()
        CATransaction.commit()
        let display = CADisplayLink(target: self, selector: #selector(step))
        link = display
        display.add(to: .main, forMode: .common)
    }

    @objc func step() {
        guard let ground, ground.window != nil, stage?.superview === ground,
              shade?.superview === ground, tabs?.viewIfLoaded?.window === ground.window else {
            end(superseded: false)
            return
        }
        // SwiftUI can update its toolbar preference while the transition is in
        // flight. Only reconcile it while our hold still belongs to this dock.
        guard let tabs, Self.isHome(tabs), root?.navigationController?.tabBarController === tabs,
              bar.layer.mask === maskLayer, bar.layer.animation(forKey: Self.holdKey) == nil else {
            end(superseded: true)
            return
        }
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        if bar.isHidden || bar.alpha != 1 {
            UIView.performWithoutAnimation { bar.isHidden = false; bar.alpha = 1 }
        }
        if #available(iOS 18.0, *), tabs.isTabBarHidden {
            UIView.performWithoutAnimation {
                tabs.setTabBarHidden(false, animated: false)
                tabs.view.layoutIfNeeded()
            }
        }
        updateMask()
        CATransaction.commit()
    }

    private func updateMask() {
        guard let stage, let page, let window = stage.window, bar.window === window else { return }
        let stageLayer: CALayer, pageLayer: CALayer, dockLayer: CALayer
        if let s = stage.layer.presentation(), let p = page.layer.presentation(), let d = bar.layer.presentation() {
            (stageLayer, pageLayer, dockLayer) = (s, p, d)
        } else {
            (stageLayer, pageLayer, dockLayer) = (stage.layer, page.layer, bar.layer)
        }
        let source = stageLayer.mask == nil ? pageLayer : stageLayer
        let local = source.mask?.frame ?? source.bounds
        guard local.width > 0 && local.height > 0 else { return }
        let region = source.convert(local, to: dockLayer)
        let radius = (source.mask?.cornerRadius ?? source.cornerRadius) * region.width / local.width
        let cutout = UIBezierPath(roundedRect: region, cornerRadius: max(0, radius))
        let remaining = UIBezierPath(rect: bar.bounds)
        remaining.append(cutout)
        maskLayer.frame = bar.bounds
        outside.frame = maskLayer.bounds
        inside.frame = maskLayer.bounds
        outside.path = remaining.cgPath
        inside.path = cutout.cgPath
        inside.opacity = max(0, min(1, 1 - stageLayer.opacity))
    }

    private func end(superseded: Bool) {
        link?.invalidate()
        link = nil
        guard Self.current.object(forKey: bar) === self else { return }
        Self.current.removeObject(forKey: bar)
        let reversed = !superseded && bar.layer.animation(forKey: Self.holdKey) == nil && cancelled()
        if reversed || superseded, Self.revealedBy.object(forKey: bar) === hold {
            Self.revealedBy.removeObject(forKey: bar)
        }
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        UIView.performWithoutAnimation {
            if reversed {
                bar.isHidden = priorHidden
                bar.alpha = priorAlpha
                let backOnDetail = root?.navigationController?.topViewController !== root
                if #available(iOS 18.0, *), let tabs {
                    let hidden = priorControllerHidden || backOnDetail
                    if tabs.isTabBarHidden != hidden { tabs.setTabBarHidden(hidden, animated: false) }
                } else if backOnDetail {
                    bar.alpha = 0
                }
            }
            bar.isUserInteractionEnabled = priorInteraction
            bar.accessibilityElementsHidden = priorAccessibility
            if bar.layer.mask === maskLayer {
                maskLayer.mask = nil
                bar.layer.mask = priorMask
            }
        }
        CATransaction.commit()
    }
}

@MainActor
@_cdecl("LiLite152BeginDockReturn")
public func beginDockReturn(_ stagePointer: UnsafeRawPointer, _ shadePointer: UnsafeRawPointer,
                            _ contextPointer: UnsafeRawPointer, _ holdPointer: UnsafeRawPointer,
                            _ pagePointer: UnsafeRawPointer) {
    guard let context = Unmanaged<AnyObject>.fromOpaque(contextPointer).takeUnretainedValue()
            as? UIViewControllerContextTransitioning,
          let to = context.viewController(forKey: .to) else { return }
    let stage = Unmanaged<UIView>.fromOpaque(stagePointer).takeUnretainedValue()
    let from = Unmanaged<UIView>.fromOpaque(pagePointer).takeUnretainedValue()
    let shade = Unmanaged<UIView>.fromOpaque(shadePointer).takeUnretainedValue()
    let hold = Unmanaged<AnyObject>.fromOpaque(holdPointer).takeUnretainedValue()
    DockReturn.begin(stage: stage, page: from, shade: shade, destination: to, hold: hold) {
        context.transitionWasCancelled
    }
}

@MainActor
@_cdecl("LiLite152DockAlreadyRevealed")
public func dockAlreadyRevealed(_ barPointer: UnsafeRawPointer) -> Int32 {
    let bar = Unmanaged<UITabBar>.fromOpaque(barPointer).takeUnretainedValue()
    return DockReturn.consumeReveal(for: bar) ? 1 : 0
}
