import Combine
import Foundation
import SwiftUI

/// Playback choice is remembered across videos. Eligibility and the actually
/// decoded quality are scoped to a single model generation.
@MainActor
final class AdaptivePreference: ObservableObject {
    static let shared = AdaptivePreference()
    let objectWillChange = ObservableObjectPublisher()

    private final class Session {
        var generation: UUID?
        var enabled = false
        var fallback = false
        var current: Int?
    }

    private let sessions = NSMapTable<AnyObject, Session>(
        keyOptions: [.weakMemory, .objectPointerPersonality], valueOptions: .strongMemory)
    private static let key = "LiLite.adaptiveQuality.v1"
    private var enabled: Bool {
        get { UserDefaults.standard.bool(forKey: Self.key) }
        set { UserDefaults.standard.set(newValue, forKey: Self.key) }
    }

    private func session(_ owner: AnyObject) -> Session {
        let generation = Mirror(reflecting: owner).descendant("generation") as? UUID
        if let previous = sessions.object(forKey: owner), previous.generation == generation { return previous }
        let entry = Session()
        entry.generation = generation
        entry.enabled = enabled
        sessions.setObject(entry, forKey: owner)
        return entry
    }

    static func isAutomatic(for owner: AnyObject) -> Bool {
        let entry = shared.session(owner)
        return entry.enabled && !entry.fallback
    }

    static func setAutomatic(_ enabled: Bool, for owner: AnyObject) {
        let entry = shared.session(owner)
        if Mirror(reflecting: owner).descendant("preferences", "temporary") as? Bool != true {
            if shared.enabled != enabled { shared.enabled = enabled }
        }
        guard entry.enabled != enabled || entry.fallback || entry.current != nil else { return }
        shared.objectWillChange.send()
        entry.enabled = enabled
        entry.fallback = false
        entry.current = nil
    }

    static func report(quality: Int, for owner: AnyObject) {
        guard isAutomatic(for: owner), [16, 32, 64, 80].contains(quality) else { return }
        let entry = shared.session(owner)
        if entry.current != quality {
            shared.objectWillChange.send()
            entry.current = quality
        }
    }

    static func unavailable(for owner: AnyObject) {
        let entry = shared.session(owner)
        guard entry.enabled && !entry.fallback else { return }
        shared.objectWillChange.send()
        entry.fallback = true
        entry.current = nil
    }

    fileprivate func actual(_ owner: AnyObject) -> Int? { session(owner).current }
}

typealias ApplyNativeQuality = @convention(c) (UnsafeRawPointer, UInt, Int) -> Void

@MainActor
private struct AdaptiveQualityMenu: View {
    let owner: AnyObject
    let choices: [Int]
    let nativeSelection: Int
    let switching: Bool
    let identity: UInt
    let nativePanel: AnyView?
    let apply: ApplyNativeQuality
    @ObservedObject private var preference = AdaptivePreference.shared

    init(owner: AnyObject, choices: [Int], nativeSelection: Int, switching: Bool,
         identity: UInt, nativePanel: AnyView?, apply: @escaping ApplyNativeQuality) {
        self.owner = owner
        self.choices = choices
        self.nativeSelection = nativeSelection
        self.switching = switching
        self.identity = identity
        self.nativePanel = nativePanel
        self.apply = apply
    }

    private func request(_ quality: Int) {
        apply(UnsafeRawPointer(Unmanaged.passUnretained(owner).toOpaque()), identity, quality)
    }

    private var automatic: Bool { AdaptivePreference.isAutomatic(for: owner) }
    private var current: String {
        if automatic {
            return preference.actual(owner).map { "自动（" + Self.name($0) + "）" } ?? "自动"
        }
        return Self.name(nativeSelection)
    }

    fileprivate static func name(_ quality: Int) -> String {
        [129: "HDR Vivid", 127: "8K", 126: "杜比视界", 125: "HDR", 120: "4K",
         116: "1080P60", 112: "1080P 高码率", 100: "智能修复", 80: "1080P",
         74: "720P60", 64: "720P", 32: "480P", 16: "360P", 6: "240P"][quality] ?? String(quality)
    }

    private func startAutomatic() {
        guard !switching, let initial = [80, 64, 32, 16].first(where: choices.contains) else { return }
        AdaptivePreference.setAutomatic(true, for: owner)
        request(-initial)
    }

    var body: some View {
        if let nativePanel {
            VStack(alignment: .leading, spacing: 8) {
                if automatic {
                    HStack { Text("当前画质"); pickerMenu }
                } else {
                    Button("自动画质", action: startAutomatic).disabled(switching)
                    nativePanel
                }
            }
        } else { pickerMenu }
    }

    private var pickerMenu: some View {
        Menu {
            Picker("画质", selection: Binding(get: { automatic ? -1 : nativeSelection }, set: { value in
                guard !switching else { return }
                if value == -1 {
                    startAutomatic()
                } else if choices.contains(value) {
                    let wasAutomatic = automatic
                    AdaptivePreference.setAutomatic(false, for: owner)
                    if wasAutomatic || value != nativeSelection {
                        request(wasAutomatic ? value | 0x40000000 : value)
                    }
                }
            })) {
                Text("自动").tag(-1)
                ForEach(choices, id: \.self) { q in Text(Self.name(q)).tag(q) }
            }
        } label: {
            Text(switching ? "切换中" : current)
                .font(.system(size: 13, weight: .semibold)).monospacedDigit()
                .lineLimit(1).padding(.horizontal, 8).frame(minWidth: 40, minHeight: 40)
                .contentShape(Rectangle()).foregroundStyle(.white)
                .shadow(color: .black.opacity(0.35), radius: 2, y: 1)
        }
        .menuOrder(.fixed)
        .accessibilityLabel("画质").accessibilityValue(current)
    }
}

@MainActor
private func publishedValue<T>(_ name: String, from mirror: Mirror, as type: T.Type) -> T? {
    guard var property = mirror.descendant(name) as? Published<T> else { return nil }
    // A Published publisher emits its current value synchronously on subscription.
    var value: T?
    let observation = property.projectedValue.sink { value = $0 }
    observation.cancel()
    return value
}

@MainActor
@_cdecl("LiLite152WriteQualityMenu")
public func writeAdaptiveQualityMenu(_ stockView: UnsafeMutableRawPointer, _ object: UnsafeRawPointer,
                                     _ identity: UInt, _ nativeAction: UnsafeRawPointer,
                                     _ result: UnsafeMutableRawPointer, _ panel: UInt32) {
    let native = stockView.assumingMemoryBound(to: AnyView.self).move()
    let owner = Unmanaged<AnyObject>.fromOpaque(object).takeUnretainedValue()
    let mirror = Mirror(reflecting: owner)
    let output = result.assumingMemoryBound(to: AnyView.self)
    guard AdaptiveDelivery.shared.canOffer(owner: owner),
          let choices = publishedValue("_availableQualities", from: mirror, as: [Int].self),
          let quality = publishedValue("_quality", from: mirror, as: Int.self),
          let switching = publishedValue("_switching", from: mirror, as: Bool.self),
          choices.count > 1 else {
        output.initialize(to: native)
        return
    }
    let apply = unsafeBitCast(nativeAction, to: ApplyNativeQuality.self)
    output.initialize(to: AnyView(AdaptiveQualityMenu(owner: owner, choices: choices, nativeSelection: quality,
                                                     switching: switching, identity: identity,
                                                     nativePanel: panel == 0 ? nil : native, apply: apply)))
}

@MainActor
@_cdecl("LiLite152ManualQuality")
public func manualVideoQuality(_ object: UnsafeRawPointer, _ automatic: Int32) {
    AdaptivePreference.setAutomatic(automatic != 0, for: Unmanaged<AnyObject>.fromOpaque(object).takeUnretainedValue())
}

@MainActor
@_cdecl("LiLite152MoreQuality")
public func moreVideoQuality(_ object: UnsafeRawPointer, _ operation: Int32,
                             _ value: UnsafeMutableRawPointer?) -> Int32 {
    let owner = Unmanaged<AnyObject>.fromOpaque(object).takeUnretainedValue()
    switch operation {
    case 0:
        guard let value, AdaptiveDelivery.shared.canOffer(owner: owner) else { return 0 }
        let displayed = value.assumingMemoryBound(to: [Int].self)
        if let initial = [80, 64, 32, 16].first(where: displayed.pointee.contains) {
            displayed.pointee.insert(-initial, at: 0)
        }
        return 0
    case 1:
        return AdaptivePreference.isAutomatic(for: owner) && AdaptiveDelivery.shared.canOffer(owner: owner) ? 1 : 0
    case 2:
        guard let value, AdaptivePreference.isAutomatic(for: owner),
              AdaptiveDelivery.shared.canOffer(owner: owner) else { return 0 }
        let current = AdaptivePreference.shared.actual(owner).map {
            "自动（当前 " + AdaptiveQualityMenu.name($0) + "）"
        } ?? "自动"
        value.assumingMemoryBound(to: String.self).initialize(to: current)
        return 1
    default:
        return 0
    }
}
