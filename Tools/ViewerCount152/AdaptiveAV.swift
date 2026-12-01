import AVFoundation
import Foundation

@MainActor
private final class AdaptiveAVMonitor {
    private static let sessions = NSMapTable<AVPlayer, AdaptiveAVMonitor>.weakToStrongObjects()
    private weak var owner: AnyObject?
    private weak var player: AVPlayer?
    private let assetURL: URL
    private var timer: Any?
    private var status: NSKeyValueObservation?
    private var hasPlayed = false

    private init(owner: AnyObject, player: AVPlayer, assetURL: URL) {
        self.owner = owner
        self.player = player
        self.assetURL = assetURL
    }

    static func track(owner: AnyObject, originalPlayer: AVPlayer, assetURL: URL?) {
        if let old = sessions.object(forKey: originalPlayer), let token = old.timer {
            originalPlayer.removeTimeObserver(token)
            old.timer = nil
            old.status?.invalidate()
        }
        sessions.removeObject(forKey: originalPlayer)
        guard let assetURL else { return }
        let next = AdaptiveAVMonitor(owner: owner, player: originalPlayer, assetURL: assetURL)
        sessions.setObject(next, forKey: originalPlayer)
        next.status = originalPlayer.observe(\.timeControlStatus, options: [.new]) { [weak next] _, _ in
            Task { @MainActor in next?.sample() }
        }
        next.timer = originalPlayer.addPeriodicTimeObserver(forInterval: CMTime(seconds: 1, preferredTimescale: 600),
                                                           queue: .main) { [weak next] _ in
            Task { @MainActor in next?.sample() }
        }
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
    let replacement = AdaptiveDelivery.shared.avURL(owner: owner, originalMaster: original as URL)
    if let player = Mirror(reflecting: owner).descendant("player") as? AVPlayer {
        AdaptiveAVMonitor.track(owner: owner, originalPlayer: player, assetURL: replacement)
    }
    let url = replacement.map { $0 as NSURL } ?? original
    return Unmanaged.passRetained(url).toOpaque()
}
