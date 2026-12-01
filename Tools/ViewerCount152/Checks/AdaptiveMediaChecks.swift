import Foundation
#if canImport(FoundationNetworking)
import FoundationNetworking
#endif

@main
enum AdaptiveMediaChecks {
    struct Fixture: Decodable {
        let quality: Int, width: Int, height: Int, bandwidth: Int
        let codec: String, file: String, initialization: String, indexRange: String
    }

    static func main() async throws {
        let directory = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
        let server = URL(string: CommandLine.arguments[2])!
        let fixture = try JSONDecoder().decode([Fixture].self, from: Data(contentsOf: directory.appendingPathComponent("fixture.json")))
        var renditions = [AdaptiveRendition]()
        func makeTrack(_ f: Fixture, fps: Double = 24, width: Int? = nil) -> AdaptiveTrack {
            let url = URL(string: "https://fixture.invalid/" + f.file + "?signature=one")!
            return AdaptiveTrack(quality: f.quality, codec: f.codec, bandwidth: f.bandwidth,
                                 width: width ?? f.width, height: f.height, frameRate: fps, urls: [url, url],
                                 initialization: f.initialization, indexRange: f.indexRange)!
        }
        for f in fixture {
            let track = makeTrack(f)
            let bytes = try Data(contentsOf: directory.appendingPathComponent(f.file))
            let indexes = Int(track.indexRange.lowerBound)..<(Int(track.indexRange.upperBound) + 1)
            let data = bytes.subdata(in: indexes)
            let index = try AdaptiveIndex(data: data, beginning: track.indexRange.lowerBound)
            precondition(index.independent && index.fragments.count == 8)
            precondition(track.urls.count == 1 && track.matches(track.urls[0]))
            precondition(!track.matches(URL(string: "https://fixture.invalid/" + f.file + "?signature=other")!))
            for fragment in index.fragments {
                let offset = Int(fragment.range.lowerBound)
                precondition(String(decoding: bytes[(offset + 4)..<(offset + 8)], as: UTF8.self) == "moof")
            }
            renditions.append(AdaptiveRendition(track: track, index: index))
            var badSAP = data
            let firstEntry = data[8] == 0 ? 32 : 40
            badSAP[firstEntry + 8] = 0
            let nonIndependent = try AdaptiveIndex(data: badSAP, beginning: track.indexRange.lowerBound)
            precondition(!nonIndependent.independent && !nonIndependent.aligns(with: index))
            var drift = data
            drift[firstEntry + 6] ^= 0x20
            let shifted = try AdaptiveIndex(data: drift, beginning: track.indexRange.lowerBound)
            precondition(!shifted.aligns(with: index))
        }
        let ordinary = renditions.filter { $0.track.quality >= 32 }
        let selected = ordinary[0]
        let tracks = ordinary.map(\.track)
        let guestTiers = renditions.filter { $0.track.quality <= 32 }
        let guest = AdaptiveMedia(selected: selected, candidates: guestTiers, audio: nil)!
        precondition(guest.videos.map(\.track.quality) == [16, 32])
        precondition(selected.track.startingTier(in: guestTiers.map(\.track)) == selected.track)
        for track in tracks { precondition(track.startingTier(in: tracks) == track) }
        func stock(_ q: Int, _ codec: String = "avc1.640033", _ fps: Double? = 24) -> AdaptiveTrack {
            AdaptiveTrack(quality: q, codec: codec, bandwidth: 8_000_000,
                          width: 3840, height: 2160, frameRate: fps, urls: [URL(string: "https://fixture.invalid/\(q)")!],
                          initialization: "0-510", indexRange: "511-1000")!
        }
        for q in [112, 120] {
            let high = stock(q)
            precondition(high.startingTier(in: tracks + [high])?.quality == 80)
            precondition(high.startingTier(in: [high, tracks[0], tracks[0]]) == nil)
            precondition(high.startingTier(in: tracks) == nil)
        }
        for unsupported in [stock(125), stock(126), stock(116), stock(120, "hvc1.1.6.L150"), stock(120, "avc1.640033", 60)] {
            precondition(unsupported.startingTier(in: tracks + [unsupported]) == nil)
        }
        let hd = fixture.first { $0.quality == 64 }!
        precondition(!selected.track.canSwitch(to: makeTrack(hd, fps: 60)))
        precondition(!selected.track.canSwitch(to: makeTrack(hd, width: 960)))
        precondition(AdaptiveMedia(selected: selected, candidates: [selected], audio: nil) == nil)
        let media = AdaptiveMedia(selected: selected, candidates: ordinary + ordinary, audio: nil)!
        precondition(media.videos.map(\.track.quality) == [32, 64, 80])
        let audio = "http://127.0.0.1:12345/authorized/audio/index.m3u8"
        let master = media.masterPlaylist(externalAudio: audio, externalAudioBitrate: 96_000, externalAudioCodec: "mp4a.40.2")
        precondition(master.components(separatedBy: "#EXT-X-STREAM-INF:").count == 4)
        precondition(master.components(separatedBy: audio).count == 2)
        precondition(!media.masterPlaylist().contains("#EXT-X-MEDIA:TYPE=AUDIO"))
        try media.masterPlaylist().write(to: directory.appendingPathComponent("master.m3u8"), atomically: true, encoding: .utf8)
        for rendition in media.videos {
            precondition(master.contains("v/\(rendition.track.quality)/index.m3u8"))
            precondition(rendition.playlist().contains("#EXT-X-MAP:URI=\"init.mp4\""))
            let q = rendition.track.quality
            let original = try Data(contentsOf: directory.appendingPathComponent("\(q).mp4"))
            let dest = directory.appendingPathComponent("v/\(q)", isDirectory: true)
            try FileManager.default.createDirectory(at: dest, withIntermediateDirectories: true)
            func write(_ range: ClosedRange<Int64>, _ file: String) throws {
                try original.subdata(in: Int(range.lowerBound)..<(Int(range.upperBound) + 1)).write(to: dest.appendingPathComponent(file))
            }
            try rendition.playlist().write(to: dest.appendingPathComponent("index.m3u8"), atomically: true, encoding: .utf8)
            try write(rendition.track.initialization, "init.mp4")
            for (i, part) in rendition.index.fragments.enumerated() { try write(part.range, "\(i).m4s") }
        }

        let configuration = URLSessionConfiguration.ephemeral
        configuration.urlCache = nil
        let session = URLSession(configuration: configuration)
        defer { session.invalidateAndCancel() }
        func drive(_ media: AdaptiveMedia, _ phases: [(String, Int, Int)]) async throws -> AdaptiveRateController {
          var selector = AdaptiveRateController(videos: media.videos.map(\.track), initialQuality: 32)
          var buffer = 12.0, cursor = 0
          for (mode, wanted, maximum) in phases {
            var trace = [selector.quality]
            for _ in 0..<maximum {
                let rendition = media.videos.first { $0.track.quality == selector.quality }!
                let fragment = rendition.index.fragments[cursor % rendition.index.fragments.count]
                cursor += 1
                let file = "\(rendition.track.quality).mp4"
                let url = URL(string: "\(file)?\(mode)", relativeTo: server)!
                var request = URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData)
                request.setValue("bytes=\(fragment.range.lowerBound)-\(fragment.range.upperBound)", forHTTPHeaderField: "Range")
                let start = ProcessInfo.processInfo.systemUptime
                let (data, response) = try await session.data(for: request)
                let elapsed = ProcessInfo.processInfo.systemUptime - start
                precondition((response as? HTTPURLResponse)?.statusCode == 206)
                let reference = try Data(contentsOf: directory.appendingPathComponent(file))
                precondition(data == reference.subdata(in: Int(fragment.range.lowerBound)..<(Int(fragment.range.upperBound) + 1)))
                let stalled = elapsed > buffer
                buffer = min(14, max(0, buffer - elapsed) + fragment.seconds)
                selector.record(bytes: data.count, elapsed: elapsed)
                let q = selector.choose(bufferSeconds: buffer, speed: 1, audioBitrate: 96_000, stalled: stalled)
                if q != trace.last { trace.append(q) }
                if q == wanted { break }
            }
            precondition(selector.quality == wanted, "Timed HTTP \(mode) failed to reach \(wanted): \(trace)")
            print("Timed HTTP \(mode) -> QN \(trace) with real H.264 fragments")
          }
          return selector
        }
        var selector = try await drive(media, [("fast", 80, 25), ("slow", 32, 30), ("fast", 80, 90)])
        _ = try await drive(guest, [("guest-slow", 16, 16), ("fast", 32, 90)])
        for _ in 0..<10 {
            selector.record(bytes: 0, elapsed: 1)
            precondition(selector.choose(bufferSeconds: 14, speed: 1, audioBitrate: 96_000, stalled: false) == 80)
        }
        var fastForward = AdaptiveRateController(videos: media.videos.map(\.track), initialQuality: 80)
        fastForward.record(bytes: 525_000, elapsed: 1)
        precondition(fastForward.choose(bufferSeconds: 10, speed: 2, audioBitrate: 96_000, stalled: false) == 64)
        print("Independent keyframes, all timeline edges, separate init segments, shared audio, mirror identity, cache idle and playback-rate checks passed")
    }
}
