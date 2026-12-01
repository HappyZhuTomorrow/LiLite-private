// A separate executable with a controlled catalog and a faithful subset of the libmpv C ABI.
// Compile this fixture with AdaptiveMPV.swift only. Media/decoder tests use the real mpv runtime.
import Foundation
#if canImport(Darwin)
import Darwin
#else
import Glibc
#endif

private typealias Load = @convention(c) (UnsafeMutableRawPointer, UnsafePointer<CChar>, UnsafePointer<CChar>?,
    UnsafePointer<CChar>, UnsafePointer<CChar>, Double, Int32) -> Int32
private typealias LoadWithID = @convention(c) (
    UnsafeMutableRawPointer, UnsafePointer<CChar>, UnsafePointer<CChar>, UnsafePointer<CChar>,
    Double, Int32, UnsafeMutablePointer<Int64>
) -> Int32
private typealias Read = @convention(c) (UnsafeMutableRawPointer, UnsafePointer<CChar>, Int32, UnsafeMutableRawPointer) -> Int32
private typealias Write = @convention(c) (UnsafeMutableRawPointer, UnsafePointer<CChar>, Int32, UnsafeRawPointer) -> Int32
private typealias Release = @convention(c) (UnsafeMutableRawPointer) -> Void

struct Track { let quality: Int, width: Int?, height: Int? }

final class AdaptiveDelivery {
    static let shared = AdaptiveDelivery()
    let original = URL(string: "https://cdn.test/video-a")!
    let audio = URL(string: "https://cdn.test/audio")!
    let core = NSObject()
    var active = false, target = 32
    var generation = 0, confirmed = [Int](), closed = [URL]()
    var url: URL { URL(string: "http://127.0.0.1/\(generation)/master.m3u8")! }

    func capture(_ owner: AnyObject) {}
    func mpvURL(video: URL, referer: String, userAgent: String, audio: URL?, core: AnyObject) -> URL? {
        guard active, video == original, self.audio == audio, self.core === core else { return nil }
        precondition(referer == "referer" && userAgent == "agent")
        generation += 1
        return url
    }
    func close(_ url: URL) { closed.append(url) }
    func tracks(for _: URL) -> [Track] {
        [Track(quality: 32, width: 854, height: 480), Track(quality: 80, width: 1920, height: 1080)]
    }
    func hlsBitrates(for _: URL) -> [Int: Int] { [32: 600000, 80: 3000000] }
    func quality(for _: URL, buffer: Double?, speed: Double, stalled: Bool) -> Int? {
        precondition(buffer == 8 && speed == 1 && !stalled)
        return target
    }
    func confirm(_ quality: Int, for _: URL) { confirmed.append(quality) }
}

private final class Engine {
    var id = 40, current = "", playlist = "", vid = 2
    var requests = [String](), switches = [Int]()
    var failNextMaster = false
    static func from(_ p: UnsafeMutableRawPointer) -> Engine {
        Unmanaged<Engine>.fromOpaque(p).takeUnretainedValue()
    }
}

private let load: Load = { p, url, audio, ref, ua, start, paused in
    let core = Engine.from(p), delivery = AdaptiveDelivery.shared
    precondition(String(cString: audio!) == delivery.audio.absoluteString)
    precondition(String(cString: ref) == "referer" && String(cString: ua) == "agent" && start == 17 && paused == 0)
    core.id += 1
    core.playlist = String(cString: url)
    core.requests.append(core.playlist)
    return 0
}

private let loadWithID: LoadWithID = { p, url, ref, ua, start, paused, entry in
    let core = Engine.from(p)
    let input = String(cString: url)
    precondition(String(cString: ref) == "referer" && String(cString: ua) == "agent" && start == 17 && paused == 1)
    core.requests.append(input)
    entry.pointee = -1
    if core.failNextMaster && input == AdaptiveDelivery.shared.url.absoluteString {
        core.failNextMaster = false
        return -12
    }
    core.id += 1
    entry.pointee = Int64(core.id)
    return 0
}

private let read: Read = { p, name, format, out in
    let core = Engine.from(p), key = String(cString: name)
    switch format {
    case 6:
        let text: String?
        switch key {
        case "playlist/0/filename": text = core.playlist
        case "path": text = core.current
        case "track-list/0/type", "track-list/1/type": text = "video"
        case "track-list/2/type": text = "audio"
        default: text = nil
        }
        guard let text, let copy = strdup(text) else { return -1 }
        out.storeBytes(of: UnsafeMutableRawPointer(copy), as: UnsafeMutableRawPointer.self)
        out.storeBytes(of: Int32(1), toByteOffset: 8, as: Int32.self)
    case 4:
        let value: Int?
        switch key {
        case "playlist/0/id": value = core.id
        case "current-tracks/video/id", "vid": value = core.vid
        case "track-list/count": value = 3
        case "track-list/0/id", "track-list/2/id": value = 1
        case "track-list/1/id": value = 2
        case "track-list/0/hls-bitrate": value = 600000
        case "track-list/1/hls-bitrate": value = 3000000
        default: value = nil
        }
        guard let value else { return -1 }
        out.storeBytes(of: Int64(value), as: Int64.self)
    case 3: out.storeBytes(of: Int32(0), as: Int32.self)
    case 5: out.storeBytes(of: key == "speed" ? 1.0 : 8.0, as: Double.self)
    default: return -1
    }
    return 0
}

private let write: Write = { p, name, format, data in
    precondition(String(cString: name) == "vid" && format == 4)
    let core = Engine.from(p)
    core.vid = Int(data.load(as: Int64.self))
    core.switches.append(core.vid)
    return 0
}
private let release: Release = { node in free(node.load(as: UnsafeMutableRawPointer.self)) }

@main
enum AdaptiveMPVBridgeChecks {
    static func main() {
        let delivery = AdaptiveDelivery.shared, core = Engine()
        let handle = Unmanaged.passUnretained(core).toOpaque()

        func open() {
            precondition(loadAdaptiveMPV(handle, delivery.original.absoluteString, delivery.audio.absoluteString,
                "referer", "agent", 17, 0, unsafeBitCast(load, to: UnsafeRawPointer.self),
                Unmanaged.passUnretained(delivery.core).toOpaque()) == 0)
        }

        let event = UnsafeMutableRawPointer.allocate(byteCount: 24, alignment: 8)
        let payload = UnsafeMutableRawPointer.allocate(byteCount: 16, alignment: 8)
        defer { event.deallocate(); payload.deallocate() }
        func emit(_ code: Int32, _ id: Int = 0) {
            event.storeBytes(of: code, as: Int32.self)
            event.storeBytes(of: payload, toByteOffset: 16, as: UnsafeMutableRawPointer.self)
            payload.storeBytes(of: Int64(id), toByteOffset: code == 7 ? 8 : 0, as: Int64.self)
            pollAdaptiveMPV(handle, event, unsafeBitCast(read, to: UnsafeRawPointer.self),
                    unsafeBitCast(write, to: UnsafeRawPointer.self), unsafeBitCast(release, to: UnsafeRawPointer.self))
        }

        open()
        precondition(core.requests == [delivery.original.absoluteString])
        let fixed = core.id
        delivery.active = true
        open()
        let first = core.id, url1 = delivery.url
        emit(6, fixed); emit(8); emit(7, fixed)
        emit(6, first)
        core.current = url1.absoluteString
        emit(8)
        precondition(core.switches == [1] && delivery.closed.isEmpty && delivery.confirmed == [80])
        delivery.target = 80
        Thread.sleep(forTimeInterval: 0.85)
        emit(0)
        precondition(core.switches == [1, 2] && core.requests.count == 2 && delivery.confirmed == [80, 32])
        open()
        let discarded = core.id, url2 = delivery.url
        open()
        let latest = core.id, url3 = delivery.url
        emit(7, first); emit(6, discarded); emit(8); emit(7, discarded)
        precondition(delivery.closed == [url1, url2])
        emit(6, latest)
        core.current = url3.absoluteString; delivery.target = 32
        emit(8); emit(7, discarded)
        precondition(core.switches == [1, 2, 1] && !delivery.closed.contains(url3))
        emit(7, latest); emit(7, latest)
        precondition(delivery.closed == [url1, url2, url3])
        open()
        let last = delivery.url
        pollAdaptiveMPV(handle, nil, nil, nil, nil)
        precondition(delivery.closed == [url1, url2, url3, last])
        func openWithID(audio: String?) {
            var entry: Int64 = -1
            let result = withUnsafePointer(to: audio) { borrowed in
                loadAdaptiveMPVWithID(handle, delivery.original.absoluteString, "referer", "agent", 17, 1,
                    &entry, unsafeBitCast(loadWithID, to: UnsafeRawPointer.self),
                    Unmanaged.passUnretained(delivery.core).toOpaque(), UnsafeRawPointer(borrowed))
            }
            precondition(result == 0 && entry == Int64(core.id) && entry > 0)
        }

        // Build 78 attaches native audio later by playlist ID. Its selected
        // audio URL must still reach delivery for the bandwidth budget.
        core.requests.removeAll()
        delivery.active = false
        openWithID(audio: delivery.audio.absoluteString)
        precondition(core.requests == [delivery.original.absoluteString])
        delivery.active = true
        openWithID(audio: delivery.audio.absoluteString)
        precondition(core.requests.last == delivery.url.absoluteString)
        core.failNextMaster = true
        openWithID(audio: delivery.audio.absoluteString)
        precondition(Array(core.requests.suffix(2)) == [delivery.url.absoluteString, delivery.original.absoluteString])
        openWithID(audio: nil)
        precondition(core.requests.last == delivery.original.absoluteString)
        print("Verified native load arguments, manual to adaptive replacement, bidirectional video-only changes, stale events and shutdown.")
    }
}
