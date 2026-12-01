import AVFoundation
import Foundation
import ObjectiveC

@MainActor
private final class AdaptiveAVMonitor {
    private static var associationKey: UInt8 = 0
    private weak var owner: AnyObject?
    private weak var player: AVPlayer?
    private let assetURL: URL
    private var timer: Any?
    private var status: NSKeyValueObservation?
    private var itemChanges: NSKeyValueObservation?
    private var hasPlayed = false

    private init(owner: AnyObject, player: AVPlayer, assetURL: URL) {
        self.owner = owner
        self.player = player
        self.assetURL = assetURL
    }

    static func track(owner: AnyObject, originalPlayer: AVPlayer, assetURL: URL?) {
        let old = objc_getAssociatedObject(owner, &associationKey) as? AdaptiveAVMonitor
        old?.stop()
        objc_setAssociatedObject(owner, &associationKey, nil, .OBJC_ASSOCIATION_RETAIN_NONATOMIC)
        guard let assetURL else { return }
        let next = AdaptiveAVMonitor(owner: owner, player: originalPlayer, assetURL: assetURL)
        objc_setAssociatedObject(owner, &associationKey, next, .OBJC_ASSOCIATION_RETAIN_NONATOMIC)
        next.itemChanges = originalPlayer.observe(\.currentItem, options: [.old, .new]) { [weak next] _, change in
            let oldItem = change.oldValue ?? nil
            let newItem = change.newValue ?? nil
            Task { @MainActor in
                guard let next, (oldItem?.asset as? AVURLAsset)?.url == next.assetURL,
                      (newItem?.asset as? AVURLAsset)?.url != next.assetURL else { return }
                next.stop()
            }
        }
        next.status = originalPlayer.observe(\.timeControlStatus, options: [.new]) { [weak next] _, _ in
            Task { @MainActor in next?.sample() }
        }
        next.timer = originalPlayer.addPeriodicTimeObserver(forInterval: CMTime(seconds: 1, preferredTimescale: 600),
                                                           queue: .main) { [weak next] _ in
            Task { @MainActor in next?.sample() }
        }
    }

    private func stop() {
        if let timer { player?.removeTimeObserver(timer) }
        timer = nil
        itemChanges?.invalidate()
        status?.invalidate()
        AdaptiveDelivery.shared.close(assetURL)
    }

    deinit {
        // The model owns this monitor. A player can outlive the model (e.g. PiP).
        if let timer { player?.removeTimeObserver(timer) }
        AdaptiveDelivery.shared.close(assetURL)
    }

    private func sample() {
        guard let owner, let player, let item = player.currentItem,
              (item.asset as? AVURLAsset)?.url == assetURL, AdaptivePreference.isAutomatic(for: owner) else { return }
        let now = item.currentTime().seconds
        guard now.isFinite else { return }
        let buffer = item.loadedTimeRanges.compactMap { range -> Double? in
            let range = range.timeRangeValue
            let end = range.end.seconds
            guard range.start.seconds <= now + 0.05, end >= now && end.isFinite else { return nil }
            return end - now
        }.max()
        if player.timeControlStatus == .playing { hasPlayed = true }
        let stalled = hasPlayed && player.timeControlStatus == .waitingToPlayAtSpecifiedRate && item.isPlaybackBufferEmpty
        let bitrates = AdaptiveDelivery.shared.hlsBitrates(for: assetURL)
        if let target = AdaptiveDelivery.shared.quality(for: assetURL, buffer: buffer,
                                                       speed: player.rate > 0 ? Double(player.rate) : 1, stalled: stalled),
           let bits = bitrates[target], bits > 0, item.preferredPeakBitRate != Double(bits) {
            item.preferredPeakBitRate = Double(bits)
        }
        // The HLS variant's advertised rate identifies what AVPlayer actually
        // selected. A lower requested cap can take effect after buffered media.
        if let indicated = item.accessLog()?.events.last?.indicatedBitrate, indicated > 0,
           let active = bitrates.min(by: { abs(Double($0.value) - indicated) < abs(Double($1.value) - indicated) }),
           abs(Double(active.value) - indicated) <= max(1, 0.02 * indicated) {
            AdaptivePreference.report(quality: active.key, for: owner)
        }
    }
}

@MainActor
@_cdecl("LiLite152AVMaster")
public func adaptiveAVMaster(_ model: UnsafeRawPointer, _ source: UnsafeRawPointer) -> UnsafeMutableRawPointer {
    let owner = Unmanaged<AnyObject>.fromOpaque(model).takeUnretainedValue()
    let original = Unmanaged<NSURL>.fromOpaque(source).takeRetainedValue()
    guard let player = Mirror(reflecting: owner).descendant("player") as? AVPlayer else {
        return Unmanaged.passRetained(original).toOpaque()
    }
    let replacement = AdaptiveDelivery.shared.avURL(owner: owner, originalMaster: original as URL)
    AdaptiveAVMonitor.track(owner: owner, originalPlayer: player, assetURL: replacement)
    let url = replacement.map { $0 as NSURL } ?? original
    return Unmanaged.passRetained(url).toOpaque()
}
