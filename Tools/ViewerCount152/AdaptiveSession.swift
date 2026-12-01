import Foundation

// The server's samples measure completed CDN reads, excluding manifests, loopback traffic,
// init sections and time between requests. AVPlayer and mpv consume the same estimates.
final class AdaptiveSession: @unchecked Sendable {
    let token = UUID().uuidString
    let catalog: AdaptiveCatalog
    let selected: AdaptiveTrack
    let fallback: URL
    let nativeMaster: URL?
    private let referer: String
    private let agent: String
    private let audioRate: Int
    private let transport = RangeTransport()
    private let lock = NSLock()
    private var closed = false
    private var preparation: Task<AdaptiveMedia?, Never>?
    private var prepared: AdaptiveMedia?
    private var controller: AdaptiveRateController?
    private var nativeAudioURI: String?
    private var nativeAudioCodec: String?

    init(catalog: AdaptiveCatalog, selected: AdaptiveTrack, fallback: URL, nativeMaster: URL?,
         referer: String, agent: String, audioRate: Int) {
        self.catalog = catalog
        self.selected = selected
        self.fallback = fallback
        self.nativeMaster = nativeMaster
        self.referer = referer
        self.agent = agent
        self.audioRate = max(0, audioRate)
    }

    func close() {
        let task = lock.withLock { () -> Task<AdaptiveMedia?, Never>? in
            closed = true
            let current = preparation
            preparation = nil
            return current
        }
        task?.cancel()
        transport.close()
    }

    func tracks() -> [AdaptiveTrack] { lock.withLock { prepared?.videos.map(\.track) ?? [] } }

    func bitrates() -> [Int: Int] {
        lock.withLock {
            (prepared?.videos ?? []).reduce(into: [:]) { values, rendition in
                values[rendition.track.quality] = max(rendition.track.bandwidth, rendition.index.peakBitrate)
                    + (nativeAudioURI == nil ? 0 : audioRate)
            }
        }
    }

    func choose(buffer: Double?, speed: Double, stalled: Bool) -> Int? {
        lock.withLock {
            guard !closed else { return nil }
            return controller?.choose(bufferSeconds: buffer, speed: speed, audioBitrate: audioRate, stalled: stalled)
        }
    }

    func permitted() async -> Bool {
        guard !lock.withLock({ closed }), !Task.isCancelled else { return false }
        return await catalog.source.current()
    }

    private static let local: URLSession = {
        let configuration = URLSessionConfiguration.ephemeral
        configuration.httpCookieStorage = nil
        configuration.urlCredentialStorage = nil
        configuration.urlCache = nil
        configuration.timeoutIntervalForRequest = 3
        return URLSession(configuration: configuration)
    }()

    // The native bridge checks its own grant for each request. Use it for continued AV
    // authorization as well as its selected audio and processing (including any filters).
    private func stock(_ master: URL, head: Bool) async throws -> Data {
        var request = URLRequest(url: master)
        request.httpMethod = head ? "HEAD" : "GET"
        let (bytes, response) = try await Self.local.data(for: request)
        guard response.url == master, (response as? HTTPURLResponse)?.statusCode == 200,
              bytes.count <= 64 * 1024 else { throw URLError(.userAuthenticationRequired) }
        return bytes
    }

    private func audioConfiguration(_ master: URL) async throws -> (String?, String?) {
        let text = String(decoding: try await stock(master, head: false), as: UTF8.self)
        let lines = text.components(separatedBy: .newlines)
        guard lines.first == "#EXTM3U", lines.filter({ $0.hasPrefix("#EXT-X-STREAM-INF:") }).count == 1,
              lines.contains("v/index.m3u8") else { throw URLError(.unsupportedURL) }
        let audio = lines.filter { $0.hasPrefix("#EXT-X-MEDIA:") && $0.contains("TYPE=AUDIO") }
        guard !audio.isEmpty else { return (nil, nil) }
        guard audio.count == 1, audio[0].contains("URI=\"a/index.m3u8\"") else { throw URLError(.unsupportedURL) }
        let info = lines.first { $0.hasPrefix("#EXT-X-STREAM-INF:") } ?? ""
        let codecs = info.components(separatedBy: "CODECS=\"").dropFirst().first?
            .prefix(while: { $0 != "\"" }).split(separator: ",")
        let audioCodec = (codecs?.count ?? 0) == 2 ? codecs?.last.map(String.init) : nil
        return (master.deletingLastPathComponent().appendingPathComponent("a/index.m3u8").absoluteString, audioCodec)
    }

    private func read(_ track: AdaptiveTrack, _ range: ClosedRange<Int64>, sample: Bool) async throws -> Data {
        var last: Error = URLError(.cannotConnectToHost)
        for url in track.urls {
            guard await permitted() else { throw CancellationError() }
            var request = URLRequest(url: url)
            request.setValue(referer, forHTTPHeaderField: "Referer")
            if !agent.isEmpty { request.setValue(agent, forHTTPHeaderField: "User-Agent") }
            request.setValue("identity", forHTTPHeaderField: "Accept-Encoding")
            request.setValue("bytes=\(range.lowerBound)-\(range.upperBound)", forHTTPHeaderField: "Range")
            let started = ProcessInfo.processInfo.systemUptime
            do {
                let data = try await transport.read(request, limit: Int(range.upperBound - range.lowerBound + 1))
                let elapsed = ProcessInfo.processInfo.systemUptime - started
                guard await permitted() else { throw CancellationError() }
                if sample { lock.withLock { controller?.record(bytes: data.count, elapsed: elapsed) } }
                return data
            } catch is CancellationError { throw CancellationError() }
            catch { last = error }
        }
        throw last
    }

    private func index(_ track: AdaptiveTrack) async throws -> AdaptiveRendition {
        let bytes = try await read(track, track.indexRange, sample: false)
        return try .init(track: track, index: AdaptiveIndex(data: bytes, beginning: track.indexRange.lowerBound))
    }

    private func prepare() async -> AdaptiveMedia? {
        do {
            let audio: (String?, String?)
            if let nativeMaster { audio = try await audioConfiguration(nativeMaster) }
            else { audio = (nil, nil) }
            var seen: Set<Int> = [selected.quality]
            let alternatives = catalog.video.filter {
                selected.canSwitch(to: $0) && seen.insert($0.quality).inserted
            }
            guard !alternatives.isEmpty else { return nil }
            // Indexes are small but a dead CDN mirror could otherwise delay playback
            // for a full request timeout per mirror. Keep every tier already verified at
            // the deadline, or let the original player take over if fewer than two survived.
            enum IndexResult { case read(AdaptiveRendition?), deadline }
            let tracks = [selected] + alternatives
            let indexed = await withTaskGroup(of: IndexResult.self) { group in
                for track in tracks { group.addTask { .read(try? await self.index(track)) } }
                group.addTask {
                    try? await Task.sleep(for: .seconds(4))
                    return .deadline
                }
                var output = [AdaptiveRendition]()
                var remaining = tracks.count
                while remaining > 0, let result = await group.next() {
                    guard case let .read(rendition) = result else { break }
                    remaining -= 1
                    if let rendition { output.append(rendition) }
                }
                group.cancelAll()
                return output
            }
            guard let first = indexed.first(where: { $0.track == selected }),
                  let media = AdaptiveMedia(selected: first, candidates: indexed, audio: nil),
                  await permitted() else { return nil }
            lock.withLock {
                nativeAudioURI = audio.0
                nativeAudioCodec = audio.1
                prepared = media
                controller = AdaptiveRateController(videos: media.videos.map(\.track), initialQuality: selected.quality)
            }
            return media
        } catch { return nil }
    }

    private func media() async -> AdaptiveMedia? {
        let task = lock.withLock { () -> Task<AdaptiveMedia?, Never>? in
            if closed { return nil }
            if let preparation { return preparation }
            let new = Task { await self.prepare() }
            preparation = new
            return new
        }
        return await task?.value
    }

    func response(path: ArraySlice<String>, range: String?, head: Bool) async -> AdaptiveResponse {
        guard await permitted() else { return .init(code: 403) }
        if path.elementsEqual(["master.m3u8"]) {
            guard let media = await media() else {
                guard await permitted() else { return .init(code: 403) }
                await AdaptiveDelivery.shared.didFallBack(self)
                return .init(code: 307, headers: ["Location": fallback.absoluteString])
            }
            let audio = lock.withLock { (nativeAudioURI, nativeAudioCodec) }
            return .playlist(media.masterPlaylist(externalAudio: audio.0, externalAudioBitrate: audioRate,
                                                  externalAudioCodec: audio.1), head: head)
        }
        guard path.count == 3, path.first == "v", let id = Int(path[path.startIndex + 1]),
              let name = path.last, let media = await media(),
              let tier = media.videos.first(where: { $0.track.quality == id }) else { return .init(code: 404) }
        do {
            if let nativeMaster { _ = try await stock(nativeMaster, head: true) }
            if name == "index.m3u8" { return .playlist(tier.playlist(), head: head) }
            let span: ClosedRange<Int64>
            let sample: Bool
            if name == "init.mp4" { span = tier.track.initialization; sample = false }
            else if name.hasSuffix(".m4s"), let index = Int(name.dropLast(4)),
                    tier.index.fragments.indices.contains(index) {
                span = tier.index.fragments[index].range
                sample = true
            } else { return .init(code: 404) }
            let total = span.upperBound - span.lowerBound + 1
            guard let relative = RelayRange(range, length: total) else {
                return .init(code: 416, headers: ["Content-Range": "bytes */\(total)"])
            }
            let start = span.lowerBound + relative.first, end = span.lowerBound + relative.last
            var headers = ["Accept-Ranges": "bytes"]
            if range != nil { headers["Content-Range"] = "bytes \(relative.first)-\(relative.last)/\(total)" }
            let bytes = head ? Data() : try await read(tier.track, start...end, sample: sample)
            return .init(code: range == nil ? 200 : 206, type: "video/mp4", body: bytes, headers: headers,
                         length: Int(relative.last - relative.first + 1))
        } catch { return .init(code: await permitted() ? 502 : 403) }
    }
}
