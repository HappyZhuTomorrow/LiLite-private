import Foundation

// Each checked host build uses the load entry point for its native C signature.
// MPVCore owns the handle and runs load, poll and shutdown on its serial queue.
private typealias MPVRead = @convention(c) (UnsafeMutableRawPointer, UnsafePointer<CChar>,
                                            Int32, UnsafeMutableRawPointer) -> Int32
private typealias MPVWrite = @convention(c) (UnsafeMutableRawPointer, UnsafePointer<CChar>,
                                             Int32, UnsafeRawPointer) -> Int32
private typealias MPVFree = @convention(c) (UnsafeMutableRawPointer) -> Void
private typealias MPVLoad = @convention(c) (UnsafeMutableRawPointer, UnsafePointer<CChar>,
                                             UnsafePointer<CChar>?, UnsafePointer<CChar>,
                                             UnsafePointer<CChar>, Double, Int32) -> Int32

private struct MPVProperties {
    let handle: UnsafeMutableRawPointer
    let get: MPVRead
    let set: MPVWrite
    let freeNode: MPVFree

    func integer(_ name: String) -> Int? {
        var value: Int64 = 0
        guard get(handle, name, 4, &value) >= 0 else { return nil }
        return Int(exactly: value)
    }

    func number(_ name: String) -> Double? {
        var value: Double = 0
        guard get(handle, name, 5, &value) >= 0, value.isFinite else { return nil }
        return value
    }

    func flag(_ name: String) -> Bool {
        var value: Int32 = 0
        return get(handle, name, 3, &value) >= 0 && value != 0
    }

    func string(_ name: String) -> String? {
        // mpv_node's union is 8 bytes, followed by its enum and tail padding.
        var node = (UInt64(0), Int32(0), Int32(0))
        guard get(handle, name, 6, &node) >= 0 else { return nil }
        defer { freeNode(&node) }
        guard node.1 == 1, let text = UnsafePointer<CChar>(bitPattern: UInt(node.0)) else { return nil }
        return String(validatingUTF8: text)
    }

    func selectVideo(_ id: Int) -> Bool {
        var value = Int64(id)
        return set(handle, "vid", 4, &value) >= 0
    }
}

private final class MPVAdaptiveSession {
    let url: URL
    var entryID: Int64?
    var loaded = false
    var nextSample: TimeInterval = 0
    var ids = [Int: Int]() // Authorized quality -> native video stream ID.
    var confirmed: Int?

    init(url: URL) { self.url = url }

    func mapTracks(_ mpv: MPVProperties) -> [Int: Int] {
        guard let count = mpv.integer("track-list/count"), (1...128).contains(count) else { return [:] }
        let delivery = AdaptiveDelivery.shared
        let ladder = delivery.tracks(for: url)
        let rates = delivery.hlsBitrates(for: url)
        var result = [Int: Int]()
        var ambiguous = Set<Int>()
        for i in 0..<count {
            let prefix = "track-list/\(i)/"
            guard mpv.string(prefix + "type") == "video",
                  let id = mpv.integer(prefix + "id"), id > 0 else { continue }
            let rate = mpv.integer(prefix + "hls-bitrate")
            let width = mpv.integer(prefix + "demux-w")
            let height = mpv.integer(prefix + "demux-h")
            // FFmpeg propagates the variant bitrate from the master. If a demuxer
            // omits that tag, a unique pair of positive dimensions can identify it.
            let hasDimensions = (width ?? 0) > 0 && (height ?? 0) > 0
            var candidates = ladder
            if let rate, rate > 0 {
                candidates = candidates.filter { rates[$0.quality] == rate }
            } else if !hasDimensions { continue }
            if hasDimensions, candidates.count > 1 {
                candidates = candidates.filter { $0.width == width && $0.height == height }
            }
            guard candidates.count == 1, let quality = candidates.first?.quality else { continue }
            if result.updateValue(id, forKey: quality) != nil { ambiguous.insert(quality) }
        }
        for quality in ambiguous { result[quality] = nil }
        return result
    }

    func sample(_ mpv: MPVProperties) {
        if ids.isEmpty { ids = mapTracks(mpv) }
        guard !ids.isEmpty, let selected = mpv.integer("current-tracks/video/id") ?? mpv.integer("vid"),
              let actual = ids.first(where: { $0.value == selected })?.key else { return }
        if actual != confirmed {
            AdaptiveDelivery.shared.confirm(actual, for: url)
            confirmed = actual
        }
        let stalled = mpv.flag("paused-for-cache")
        guard !mpv.flag("seeking"), (!mpv.flag("pause") || stalled) else { return }
        let buffer = mpv.number("demuxer-cache-duration")
        let speed = mpv.number("speed") ?? 1
        guard let wanted = AdaptiveDelivery.shared.quality(for: url, buffer: buffer, speed: speed, stalled: stalled),
              let next = ids[wanted], next != selected else { return }
        // Selecting only vid preserves both the audio-files input and its chosen aid.
        _ = mpv.selectVideo(next)
    }
}

private final class MPVSessions: @unchecked Sendable {
    static let shared = MPVSessions()
    private let lock = NSLock()
    private var values = [UInt: MPVAdaptiveSession]()

    func find(_ handle: UnsafeMutableRawPointer) -> MPVAdaptiveSession? {
        lock.lock()
        defer { lock.unlock() }
        return values[UInt(bitPattern: handle)]
    }

    func store(_ session: MPVAdaptiveSession?, for handle: UnsafeMutableRawPointer) {
        lock.lock()
        let key = UInt(bitPattern: handle)
        let old = values[key]
        values[key] = session
        lock.unlock()
        if let old { AdaptiveDelivery.shared.close(old.url) }
    }
}

@MainActor
@_cdecl("LiLite152AdaptiveCapture")
public func captureAdaptivePlayer(_ pointer: UnsafeRawPointer) {
    let owner = Unmanaged<AnyObject>.fromOpaque(pointer).takeUnretainedValue()
    AdaptiveDelivery.shared.capture(owner)
}

@_cdecl("LiLite152AdaptiveLoad")
public func loadAdaptiveMPV(_ handle: UnsafeMutableRawPointer, _ video: UnsafePointer<CChar>,
                            _ audio: UnsafePointer<CChar>?, _ referer: UnsafePointer<CChar>,
                            _ agent: UnsafePointer<CChar>, _ start: Double, _ paused: Int32,
                            _ original: UnsafeRawPointer, _ corePointer: UnsafeRawPointer) -> Int32 {
    let load = unsafeBitCast(original, to: MPVLoad.self)
    let selectedAudio = audio.flatMap { String(validatingUTF8: $0) }
    return openAdaptiveMPV(handle, video, selectedAudio, referer, agent, corePointer) { input in
        load(handle, input, audio, referer, agent, start, paused)
    }
}

// Build 78 attaches external audio separately using the entry ID from loadfile.
// Pass the host's storage through on every attempt, including a fixed-quality retry.
private typealias MPVLoadWithID = @convention(c) (
    UnsafeMutableRawPointer, UnsafePointer<CChar>, UnsafePointer<CChar>, UnsafePointer<CChar>,
    Double, Int32, UnsafeMutablePointer<Int64>
) -> Int32

@_cdecl("LiLite153AdaptiveLoad")
public func loadAdaptiveMPVWithID(_ handle: UnsafeMutableRawPointer, _ video: UnsafePointer<CChar>,
                                  _ referer: UnsafePointer<CChar>, _ agent: UnsafePointer<CChar>,
                                  _ start: Double, _ paused: Int32, _ entryID: UnsafeMutablePointer<Int64>,
                                  _ original: UnsafeRawPointer, _ corePointer: UnsafeRawPointer,
                                  _ audio: UnsafeRawPointer) -> Int32 {
    let load = unsafeBitCast(original, to: MPVLoadWithID.self)
    let selectedAudio = audio.assumingMemoryBound(to: String?.self).pointee
    return openAdaptiveMPV(handle, video, selectedAudio, referer, agent, corePointer) { input in
        load(handle, input, referer, agent, start, paused, entryID)
    }
}

private func openAdaptiveMPV(_ handle: UnsafeMutableRawPointer, _ video: UnsafePointer<CChar>,
                             _ audio: String?, _ referer: UnsafePointer<CChar>,
                             _ agent: UnsafePointer<CChar>, _ corePointer: UnsafeRawPointer,
                             load: (UnsafePointer<CChar>) -> Int32) -> Int32 {
    let sessions = MPVSessions.shared
    sessions.store(nil, for: handle)
    let core = Unmanaged<AnyObject>.fromOpaque(corePointer).takeUnretainedValue()
    guard let text = String(validatingUTF8: video), let selected = URL(string: text),
          selected.scheme?.lowercased() == "https",
          let ref = String(validatingUTF8: referer), let ua = String(validatingUTF8: agent),
          let url = AdaptiveDelivery.shared.mpvURL(video: selected, referer: ref, userAgent: ua,
                         audio: audio.flatMap { $0.isEmpty ? nil : URL(string: $0) },
                         core: core) else {
        return load(video)
    }
    let result = url.absoluteString.withCString(load)
    if result >= 0 {
        sessions.store(MPVAdaptiveSession(url: url), for: handle)
        return result
    }
    AdaptiveDelivery.shared.close(url)
    return load(video)
}

@_cdecl("LiLite152AdaptivePoll")
public func pollAdaptiveMPV(_ handle: UnsafeMutableRawPointer, _ event: UnsafeRawPointer?,
                            _ read: UnsafeRawPointer?, _ write: UnsafeRawPointer?, _ release: UnsafeRawPointer?) {
    let sessions = MPVSessions.shared
    guard let session = sessions.find(handle) else { return }
    guard let read, let write, let release else { sessions.store(nil, for: handle); return }
    guard let event else { return }
    let code = event.load(as: Int32.self)
    let mpv = MPVProperties(handle: handle, get: unsafeBitCast(read, to: MPVRead.self),
                            set: unsafeBitCast(write, to: MPVWrite.self), freeNode: unsafeBitCast(release, to: MPVFree.self))
    // loadfile replace is synchronous with the command, but events from the
    // old video may still be in this client's queue. Bind only its new entry.
    // In libmpv 0.41, mpv_event.data is at +16; start_file and end_file carry
    // the same int64 playlist entry ID at +0 and +8 in that payload.
    switch code {
    case 6: // MPV_EVENT_START_FILE
        guard let data = event.load(fromByteOffset: 16, as: UnsafeRawPointer?.self) else { return }
        let entry = data.load(as: Int64.self)
        if mpv.string("playlist/0/filename") == session.url.absoluteString,
           mpv.integer("playlist/0/id") == Int(exactly: entry) {
            session.entryID = entry
        }
        return
    case 7: // MPV_EVENT_END_FILE
        guard let entry = session.entryID,
              let data = event.load(fromByteOffset: 16, as: UnsafeRawPointer?.self),
              data.load(fromByteOffset: 8, as: Int64.self) == entry else { return }
        sessions.store(nil, for: handle)
        return
    case 8: // MPV_EVENT_FILE_LOADED is ordered after its START_FILE on this client.
        guard session.entryID != nil, mpv.string("path") == session.url.absoluteString else { return }
        session.loaded = true
    default:
        break
    }
    guard session.loaded else { return }
    let now = ProcessInfo.processInfo.systemUptime
    guard now >= session.nextSample else { return }
    session.nextSample = now + 0.8
    session.sample(mpv)
}
