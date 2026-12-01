import Foundation

/// A single, already-authorized DASH representation supplied by the host.
/// CDN mirrors all belong to this representation; another mirror is never a quality tier.
struct AdaptiveTrack: Sendable, Equatable {
    let quality: Int
    let codec: String
    let bandwidth: Int
    let width: Int?
    let height: Int?
    let frameRate: Double?
    let urls: [URL]
    let initialization: ClosedRange<Int64>
    let indexRange: ClosedRange<Int64>

    init?(quality: Int, codec: String, bandwidth: Int, width: Int?, height: Int?, frameRate: Double?,
          urls: [URL], initialization: String, indexRange: String) {
        guard quality > 0, (1...2_000_000_000).contains(bandwidth),
              !codec.isEmpty, codec.utf8.count <= 128,
              codec.utf8.allSatisfy({ (65...90).contains($0) || (97...122).contains($0)
                  || (48...57).contains($0) || $0 == 46 || $0 == 45 }),
              let prefix = ByteSpan(initialization), prefix.count <= 4 * 1024 * 1024,
              let index = ByteSpan(indexRange), index.count <= 1024 * 1024,
              prefix.upper < index.lower else { return nil }
        var seen = Set<URL>()
        let routes = urls.filter { url in
            url.scheme?.lowercased() == "https" && url.host?.isEmpty == false
                && url.user == nil && url.password == nil && seen.insert(url).inserted
        }
        guard !routes.isEmpty else { return nil }
        self.quality = quality
        self.codec = codec
        self.bandwidth = bandwidth
        self.width = width.flatMap { (1...32768).contains($0) ? $0 : nil }
        self.height = height.flatMap { (1...32768).contains($0) ? $0 : nil }
        self.frameRate = frameRate.flatMap { $0.isFinite && (0.1...480).contains($0) ? $0 : nil }
        self.urls = routes
        self.initialization = prefix.lower...prefix.upper
        self.indexRange = index.lower...index.upper
    }

    func matches(_ url: URL) -> Bool { urls.contains(url) }

    private var codecFamily: Substring { codec.lowercased().split(separator: ".").first ?? "" }
    private var standardTier: Bool { [16, 32, 64, 80].contains(quality) }

    /// Standard SDR VOD only. HDR, 60-fps and device-transcoded sources keep the
    /// original player route. Every variant gets its own codec configuration through EXT-X-MAP.
    func canSwitch(to other: AdaptiveTrack) -> Bool {
        standardTier && other.standardTier && matchesPictureFormat(of: other)
    }

    /// Some stock preferences start at SDR 1080p+ or 4K. For those inputs choose
    /// the highest permitted regular tier only when another compatible tier is available.
    func startingTier(in tracks: [AdaptiveTrack]) -> AdaptiveTrack? {
        guard standardTier || quality == 112 || quality == 120,
              tracks.contains(where: { $0.quality == quality && !Set($0.urls).isDisjoint(with: urls) }) else { return nil }
        if !standardTier && frameRate == nil { return nil }
        let compatible = tracks.filter {
            $0.standardTier && (standardTier || $0.frameRate != nil) && matchesPictureFormat(of: $0)
        }
        guard Set(compatible.map(\.quality)).count >= 2 else { return nil }
        return standardTier ? self : compatible.max { $0.quality < $1.quality }
    }

    private func matchesPictureFormat(of other: AdaptiveTrack) -> Bool {
        guard ["avc1", "hvc1", "hev1", "av01"].contains(codecFamily), codecFamily == other.codecFamily,
              let width, let height, let nextWidth = other.width, let nextHeight = other.height else { return false }
        let ratio = (Double(width) / Double(height)) / (Double(nextWidth) / Double(nextHeight))
        guard abs(1 - ratio) <= 0.02 else { return false }
        if (frameRate ?? 0) >= 50 || (other.frameRate ?? 0) >= 50 { return false }
        if let current = frameRate, let next = other.frameRate {
            guard abs(current - next) <= 0.1 else { return false }
        }
        return true
    }
}

struct AdaptiveIndex: Sendable {
    struct Fragment: Sendable {
        let range: ClosedRange<Int64>
        let seconds: Double
    }
    let fragments: [Fragment]
    let start: Double
    let independent: Bool
    let duration: Double
    let peakBitrate: Int
    let averageBitrate: Int

    init(data: Data, beginning: Int64) throws {
        var independent = true
        let index = try SegmentIndex.timeline(data, beginning: beginning) { independent = independent && $0 }
        self.independent = independent
        self.start = index.start
        var fragments = [Fragment]()
        var duration = 0.0, bits = 0.0, peak = 0.0
        for segment in index.segments {
            // The IP player uses a bounded per-fragment HTTP response. Reject unsupported
            // ranges during preparation, before replacing the host's working URL.
            guard segment.bytes.count <= 48 * 1024 * 1024, segment.seconds <= 120 else {
                throw SegmentIndex.Invalid.malformed
            }
            let size = Double(segment.bytes.count) * 8
            peak = max(peak, size / segment.seconds)
            duration += segment.seconds
            bits += size
            fragments.append(.init(range: segment.bytes.lower...segment.bytes.upper, seconds: segment.seconds))
        }
        guard !fragments.isEmpty, index.start.isFinite, duration.isFinite, duration > 0,
              peak.isFinite, peak < Double(Int32.max) else { throw SegmentIndex.Invalid.malformed }
        self.fragments = fragments
        self.duration = duration
        self.averageBitrate = max(1, Int(ceil(bits / duration)))
        self.peakBitrate = max(1, Int(ceil(peak)))
    }

    func aligns(with other: Self) -> Bool {
        guard independent, other.independent, fragments.count == other.fragments.count else { return false }
        var delta = start - other.start
        guard abs(delta) <= 0.001 else { return false }
        // Compare cumulative presentation times; nominally equal segment lengths alone
        // can hide slow drift or different earliest_presentation_time values.
        for (lhs, rhs) in zip(fragments, other.fragments) {
            delta += lhs.seconds - rhs.seconds
            if abs(delta) > 0.001 { return false }
        }
        return true
    }
}

struct AdaptiveRendition: Sendable {
    let track: AdaptiveTrack
    let index: AdaptiveIndex

    func playlist() -> String {
        let longest = index.fragments.map(\.seconds).max() ?? 1
        var lines = ["#EXTM3U", "#EXT-X-VERSION:7", "#EXT-X-PLAYLIST-TYPE:VOD",
                     "#EXT-X-TARGETDURATION:\(max(1, Int(ceil(longest))))", "#EXT-X-MEDIA-SEQUENCE:0",
                     "#EXT-X-MAP:URI=\"init.mp4\""]
        if index.independent { lines.append("#EXT-X-INDEPENDENT-SEGMENTS") }
        for (i, segment) in index.fragments.enumerated() {
            let duration = String(format: "%.8f", locale: Locale(identifier: "en_US_POSIX"), segment.seconds)
            lines.append("#EXTINF:\(duration),")
            lines.append("\(i).m4s")
        }
        lines.append("#EXT-X-ENDLIST")
        return lines.joined(separator: "\n") + "\n"
    }
}

struct AdaptiveMedia: Sendable {
    let videos: [AdaptiveRendition]
    let audio: AdaptiveRendition?

    init?(selected: AdaptiveRendition, candidates: [AdaptiveRendition], audio: AdaptiveRendition?) {
        guard selected.track.canSwitch(to: selected.track), selected.index.independent else { return nil }
        var seen = Set([selected.track.quality])
        var videos = [selected]
        for rendition in candidates where selected.track.canSwitch(to: rendition.track)
            && selected.index.aligns(with: rendition.index) && seen.insert(rendition.track.quality).inserted {
            videos.append(rendition)
        }
        guard videos.count >= 2 else { return nil }
        if let audio {
            guard abs(audio.index.start - selected.index.start) < 0.5,
                  abs(audio.index.duration + audio.index.start - selected.index.duration - selected.index.start) < 0.5
            else { return nil }
        }
        self.videos = videos.sorted { $0.track.bandwidth < $1.track.bandwidth }
        self.audio = audio
    }

    func masterPlaylist(externalAudio: String? = nil, externalAudioBitrate: Int = 0,
                        externalAudioCodec: String? = nil) -> String {
        // externalAudio is the original, authorized audio playlist (e.g. the stock
        // bridge's /a/index.m3u8, retaining any active audio processing).
        let audioURI = externalAudio ?? (audio == nil ? nil : "a/index.m3u8")
        let audioRate = max(0, min(externalAudio == nil ? audio?.index.peakBitrate ?? 0 : externalAudioBitrate, 200_000_000))
        let audioCodec = externalAudio == nil ? audio?.track.codec : externalAudioCodec
        let validAudioCodec = audioCodec?.utf8.allSatisfy { (65...90).contains($0) || (97...122).contains($0)
            || (48...57).contains($0) || $0 == 46 || $0 == 45 } == true && audioCodec?.isEmpty == false
        var lines = ["#EXTM3U", "#EXT-X-VERSION:7"]
        if let audioURI {
            // The URI is placed inside a quoted HLS attribute.
            guard !audioURI.isEmpty, !audioURI.contains("\""), !audioURI.contains("\r"), !audioURI.contains("\n")
            else { return "" }
            lines.append("#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID=\"sound\",NAME=\"Original\",DEFAULT=YES,AUTOSELECT=YES,URI=\"\(audioURI)\"")
        }
        for rendition in videos {
            let t = rendition.track
            let peak = max(t.bandwidth, rendition.index.peakBitrate)
            let average = rendition.index.averageBitrate
            var fields = ["BANDWIDTH=\(peak + audioRate)", "AVERAGE-BANDWIDTH=\(average + audioRate)"]
            if audioURI == nil { fields.append("CODECS=\"\(t.codec)\"") }
            else if validAudioCodec, let audioCodec { fields.append("CODECS=\"\(t.codec),\(audioCodec)\"") }
            if let w = t.width, let h = t.height { fields.append("RESOLUTION=\(w)x\(h)") }
            if let fps = t.frameRate {
                fields.append("FRAME-RATE=" + String(format: "%.3f", locale: Locale(identifier: "en_US_POSIX"), fps))
            }
            if audioURI != nil { fields.append("AUDIO=\"sound\"") }
            lines.append("#EXT-X-STREAM-INF:" + fields.joined(separator: ","))
            lines.append("v/\(t.quality)/index.m3u8")
        }
        return lines.joined(separator: "\n") + "\n"
    }
}

/// Call record only for completed, real CDN media data transfers. Time spent idle
/// with a full cache, initialization loads, localhost hits and seeks provide no samples.
struct AdaptiveRateController: Sendable {
    private let videos: [AdaptiveTrack]
    private(set) var quality: Int
    private var fast: Double?, slow: Double?
    private var samples = 0, lastDecision = 0, upgradeSamples = 0

    init(videos: [AdaptiveTrack], initialQuality: Int) {
        self.videos = videos.sorted { $0.bandwidth < $1.bandwidth }
        self.quality = videos.contains { $0.quality == initialQuality } ? initialQuality : self.videos.first?.quality ?? 0
    }

    mutating func record(bytes: Int, elapsed: Double) {
        guard bytes >= 16 * 1024, elapsed.isFinite, elapsed > 0 else { return }
        let value = Double(bytes) * 8 / elapsed
        guard value.isFinite, value > 0 else { return }
        // Short transfers have less influence. The smaller of the fast and slow
        // estimates reacts to a bad link promptly and recovers conservatively.
        let weight = min(elapsed, 6)
        func average(_ previous: Double?, halfLife: Double) -> Double {
            guard let previous else { return value }
            return value + (previous - value) * pow(0.5, weight / halfLife)
        }
        fast = average(fast, halfLife: 1.5)
        slow = average(slow, halfLife: 5)
        samples += 1
    }

    mutating func choose(bufferSeconds: Double?, speed: Double, audioBitrate: Int, stalled: Bool) -> Int {
        guard let current = videos.firstIndex(where: { $0.quality == quality }), let lowest = videos.first else { return quality }
        let pace = speed.isFinite && speed > 0 ? speed : 1
        let buffer = bufferSeconds.flatMap { $0.isFinite && $0 >= 0 ? $0 / pace : nil }
        if stalled || (buffer.map { $0 < 1.5 } == true && samples > 0) {
            quality = lowest.quality
            upgradeSamples = 0
            lastDecision = samples
            return quality
        }
        guard let fast, let slow, lastDecision != samples else { return quality }
        lastDecision = samples
        let budget = min(fast, slow) * 0.78 / pace - Double(max(0, audioBitrate))
        let target = videos.lastIndex { Double($0.bandwidth) <= budget } ?? 0
        if target < current {
            quality = videos[target].quality
            upgradeSamples = 0
        } else if target > current, let buffer, buffer >= 8 {
            upgradeSamples += 1
            if upgradeSamples >= 3 {
                quality = videos[current + 1].quality
                upgradeSamples = 0
            }
        } else {
            upgradeSamples = 0
        }
        return quality
    }
}
