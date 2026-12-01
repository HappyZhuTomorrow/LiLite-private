import AVFoundation
import Foundation

// Use the Swift field names from the supported official build at the normal capture seam.
private struct Ranges: Decodable { let Initialization: String; let indexRange: String }
private struct Stream {
    let id: Int, bandwidth: Int, width: Int, height: Int
    let codecs: String, baseUrl: String, frameRate = 24.0
    let SegmentBase: Ranges
}
private struct Formats { let isPreview = false; let video: [Stream]; let audio = [Stream]() }
private final class Engine { let core = NSObject() }
private struct NativeTrack { let stream: Stream }
private struct StockBridge { let tracks: [String: NativeTrack]; let decodeRoute = "direct" }
private final class Owner {
    let engine = Engine(), player = AVPlayer()
    let reference = URL(string: "https://www.bilibili.com/video/fixture")!
    let activeVideoOwner = "fixture", activeCID: Int64 = 93030
    var generation = UUID()
    let dash: Formats
    let bridge: StockBridge
    init(_ variants: [Stream]) {
        dash = .init(video: variants)
        bridge = .init(tracks: ["v": .init(stream: variants.last!)])
    }
}

private struct Fixture: Decodable {
    let file: String, quality: Int, width: Int, height: Int, bandwidth: Int
    let codec: String, initialization: String, indexRange: String
}
private struct Failure: Error { let message: String; init(_ message: String) { self.message = message } }

@main @MainActor private enum DeliveryCheck {
    static func get(_ url: URL, range: String? = nil) async throws -> (Data, Int) {
        var request = URLRequest(url: url)
        request.setValue(range, forHTTPHeaderField: "Range")
        let (body, response) = try await URLSession.shared.data(for: request)
        return (body, (response as? HTTPURLResponse)?.statusCode ?? -1)
    }

    static func nativeAVInput(owner: Owner, stock: URL) -> URL {
        let original = Unmanaged.passRetained(stock as NSURL).toOpaque()
        let selected = withExtendedLifetime(owner) {
            adaptiveAVMaster(Unmanaged.passUnretained(owner).toOpaque(), original)
        }
        return Unmanaged<NSURL>.fromOpaque(selected).takeRetainedValue() as URL
    }

    static func checkNativeMore(_ owner: Owner, variants: [Stream]) throws {
        let handle = UnsafeRawPointer(Unmanaged.passUnretained(owner).toOpaque())
        var displayed = [16, 32, 64, 80]
        let originalDisplay = displayed
        withUnsafeMutablePointer(to: &displayed) { source in
            _ = moreVideoQuality(handle, 0, UnsafeMutableRawPointer(source))
        }
        guard originalDisplay == [16, 32, 64, 80], displayed == [-80] + originalDisplay else {
            throw Failure("The native portrait menu did not receive its own automatic row")
        }
        manualVideoQuality(handle, 1)
        guard moreVideoQuality(handle, 1, nil) == 1 else { throw Failure("Native automatic menu action was lost") }
        AdaptivePreference.report(quality: 64, for: owner)
        let title = UnsafeMutablePointer<String>.allocate(capacity: 1)
        defer { title.deallocate() }
        guard moreVideoQuality(handle, 2, UnsafeMutableRawPointer(title)) == 1,
              title.move() == "自动（当前 720P）" else { throw Failure("The More subtitle did not reflect the active tier") }
        let other = Owner(variants)
        manualVideoQuality(Unmanaged.passUnretained(other).toOpaque(), 0)
        guard moreVideoQuality(handle, 1, nil) == 1, !AdaptivePreference.isAutomatic(for: other) else {
            throw Failure("A manual choice in a different window interrupted this video")
        }
        // Future videos should use Automatic again when this user reselects it.
        AdaptivePreference.setAutomatic(true, for: owner)
    }

    static func waitClosed(_ url: URL) async throws {
        for _ in 0..<60 {
            if try await get(url).1 == 404 { return }
            try await Task.sleep(for: .milliseconds(40))
        }
        throw Failure("The adaptive URL was still available after its native player or item disappeared")
    }

    static func main() async throws {
        let args = CommandLine.arguments
        let folder = URL(fileURLWithPath: args[1], isDirectory: true)
        let cdn = URL(string: args[2])!, stock = URL(string: args[3])!
        // Only this standalone CI process talks to the loopback TLS test origin.
        UserDefaults.standard.register(defaults: [ServerCertificatePolicy.key: true])
        let fixtures = try JSONDecoder().decode([Fixture].self, from: Data(contentsOf: folder.appendingPathComponent("fixture.json")))
        let variants = fixtures.map { f in
            Stream(id: f.quality, bandwidth: f.bandwidth, width: f.width, height: f.height,
                   codecs: f.codec, baseUrl: cdn.appendingPathComponent(f.file).absoluteString,
                   SegmentBase: .init(Initialization: f.initialization, indexRange: f.indexRange))
        }
        let owner = Owner(variants), delivery = AdaptiveDelivery.shared
        AdaptivePreference.setAutomatic(false, for: owner)
        guard delivery.canOffer(owner: owner), nativeAVInput(owner: owner, stock: stock) == stock else {
            throw Failure("Manual playback must keep its stock URL")
        }
        try checkNativeMore(owner, variants: variants)
        defer { AdaptivePreference.setAutomatic(false, for: owner) }
        delivery.capture(owner)
        let high = variants.last!
        guard delivery.mpvURL(video: URL(string: high.baseUrl)!, referer: owner.reference.absoluteString,
                              userAgent: "LiLite test", core: NSObject()) == nil,
              let master = delivery.mpvURL(video: URL(string: high.baseUrl)!, referer: owner.reference.absoluteString,
                                           userAgent: "LiLite test", core: owner.engine.core) else {
            throw Failure("The catalog must apply only to the native core that owns it")
        }
        let (manifest, status) = try await get(master)
        guard status == 200, String(decoding: manifest, as: UTF8.self).components(separatedBy: "#EXT-X-STREAM-INF:").count == fixtures.count + 1,
              delivery.tracks(for: master).count == fixtures.count else { throw Failure("Missing playable tiers") }
        let base = master.deletingLastPathComponent()
        for variant in fixtures {
            let initURL = base.appendingPathComponent("v/\(variant.quality)/init.mp4")
            let (all, full) = try await get(initURL)
            let (slice, partial) = try await get(initURL, range: "bytes=1-9")
            let source = try Data(contentsOf: folder.appendingPathComponent(variant.file))
            guard full == 200, all.count > 9, partial == 206, all == source.prefix(all.count),
                  slice == all.subdata(in: 1..<10) else { throw Failure("Per-tier init or partial range mismatch") }
            let mediaURL = base.appendingPathComponent("v/\(variant.quality)/0.m4s")
            let (fragment, code) = try await get(mediaURL)
            guard code == 200, fragment.count > 1000 else { throw Failure("Real fMP4 fragment was not served") }
        }
        owner.generation = UUID()
        let (_, staleStatus) = try await get(base.appendingPathComponent("v/32/0.m4s"))
        guard staleStatus == 403 else { throw Failure("Previous video generation still served fragments") }
        delivery.close(master)

        owner.player.replaceCurrentItem(with: AVPlayerItem(asset: AVMutableComposition()))
        let av = nativeAVInput(owner: owner, stock: stock)
        guard av != stock else { throw Failure("No AV native bridge") }
        defer { owner.player.pause(); owner.player.replaceCurrentItem(with: nil); delivery.close(av) }
        let (data, avStatus) = try await get(av)
        let text = String(decoding: data, as: UTF8.self)
        guard avStatus == 200, text.contains("GROUP-ID=\"sound\""),
              text.contains(stock.deletingLastPathComponent().appendingPathComponent("a/index.m3u8").absoluteString)
        else { throw Failure("Native audio playlist was lost when building the AV master") }
        let item = AVPlayerItem(url: av)
        owner.player.replaceCurrentItem(with: item)
        owner.player.isMuted = true
        owner.player.play()
        for _ in 0..<200 {
            if item.status == .failed { throw item.error ?? Failure("AVPlayer rejected the actual master") }
            if owner.player.currentTime().seconds > 1, item.presentationSize.width > 0 { break }
            try await Task.sleep(for: .milliseconds(100))
        }
        guard owner.player.currentItem === item, owner.player.currentTime().seconds > 1, item.presentationSize.width > 0,
              try await item.asset.loadMediaSelectionGroup(for: .audible)?.options.count == 1
        else { throw Failure("AVPlayer did not decode the adaptive master and its shared audio: \(String(describing: item.error))") }
        owner.player.pause()
        owner.player.replaceCurrentItem(with: AVPlayerItem(asset: AVMutableComposition()))
        try await waitClosed(av)

        var transient: Owner? = Owner(variants)
        weak var weakOwner = transient
        let abandoned = nativeAVInput(owner: transient!, stock: stock)
        guard abandoned != stock, try await get(abandoned).1 == 200 else { throw Failure("No second AV session") }
        transient = nil
        guard weakOwner == nil else { throw Failure("AV observations retained a departed model") }
        try await waitClosed(abandoned)
        print("Native portrait controls, independent preferences, per-core matching, CDN ranges, stale grants, AVPlayer shared audio, item replacement and model teardown passed.")
    }
}
