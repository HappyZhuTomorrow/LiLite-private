import Foundation

final class AdaptiveDelivery: @unchecked Sendable {
    static let shared = AdaptiveDelivery()
    private static let server = AdaptiveLoopback { path, range, head in
        guard let token = path.first, let session = shared.session(token: token) else { return .init(code: 404) }
        return await session.response(path: path.dropFirst(), range: range, head: head)
    }

    private struct Offer {
        let catalog: AdaptiveCatalog
        let core: ObjectIdentifier?
    }

    private let lock = NSLock()
    private var offers = [ObjectIdentifier: Offer]()
    private var sessions = [String: AdaptiveSession]()
    private var invalidation: NSObjectProtocol?

    private init() {
        invalidation = NotificationCenter.default.addObserver(
            forName: Notification.Name("PiliNative.webSessionInvalidated"), object: nil, queue: nil
        ) { [weak self] note in self?.invalidate(account: note.object as? String) }
    }

    private func invalidate(account: String?) {
        let retired = lock.withLock { () -> [AdaptiveSession] in
            offers = offers.filter { account != nil && $0.value.catalog.source.account != account }
            let obsolete = sessions.filter { account == nil || $0.value.catalog.source.account == account }
            for key in obsolete.keys { sessions.removeValue(forKey: key) }
            return Array(obsolete.values)
        }
        retired.forEach { $0.close() }
    }

    @MainActor func canOffer(owner: AnyObject) -> Bool {
        guard let catalog = AdaptiveCatalog(owner) else { return false }
        return catalog.video.contains { first in
            catalog.video.contains { $0.quality != first.quality && first.canSwitch(to: $0) }
        }
    }

    @MainActor func capture(_ owner: AnyObject) {
        let offer: Offer?
        if AdaptivePreference.isAutomatic(for: owner), let catalog = AdaptiveCatalog(owner) {
            let engine = AdaptiveCatalog.field(owner, "engine")
            let core = engine.flatMap { AdaptiveCatalog.field($0, "core") }
            offer = Offer(catalog: catalog, core: core.map { ObjectIdentifier($0 as AnyObject) })
            Self.server.warm()
        } else { offer = nil }
        let key = ObjectIdentifier(owner)
        let retired = lock.withLock { () -> [AdaptiveSession] in
            offers = offers.filter { $0.value.catalog.source.owner != nil }
            offers[key] = offer
            let obsolete = sessions.filter { $0.value.catalog.source.owner == nil || $0.value.catalog.source.owner === owner }
            for token in obsolete.keys { sessions.removeValue(forKey: token) }
            return Array(obsolete.values)
        }
        retired.forEach { $0.close() }
    }

    func mpvURL(video: URL, referer: String, userAgent: String, audio: URL? = nil,
                core: AnyObject) -> URL? {
        let matches = lock.withLock {
            offers.filter { _, offer in
                offer.catalog.source.owner != nil && offer.core == ObjectIdentifier(core)
                    && offer.catalog.reference.absoluteString == referer
                    && offer.catalog.video.contains { $0.matches(video) }
            }
        }
        guard matches.count == 1, let offer = matches.values.first else { return nil }
        let catalog = offer.catalog
        guard let selected = catalog.video.first(where: { $0.matches(video) })?.startingTier(in: catalog.video)
        else {
            Task { @MainActor in
                if catalog.source.current(), let owner = catalog.source.owner { AdaptivePreference.unavailable(for: owner) }
            }
            return nil
        }
        let sound = audio.flatMap { url in catalog.audio.first { $0.matches(url) } }
        guard audio == nil || sound != nil else { return nil }
        let session = AdaptiveSession(catalog: catalog, selected: selected, fallback: video, nativeMaster: nil,
                                      referer: referer, agent: userAgent, audioRate: sound?.bandwidth ?? 0)
        return register(session)
    }

    @MainActor func avURL(owner: AnyObject, originalMaster: URL) -> URL? {
        guard AdaptivePreference.isAutomatic(for: owner) else { return nil }
        guard originalMaster.scheme == "http", originalMaster.host == "127.0.0.1", originalMaster.port != nil,
              originalMaster.lastPathComponent == "master.m3u8", let catalog = AdaptiveCatalog(owner),
              let native = AdaptiveCatalog.nativeVideo(owner),
              let selected = native.track.startingTier(in: catalog.video)
        else { AdaptivePreference.unavailable(for: owner); return nil }
        let session = AdaptiveSession(catalog: catalog, selected: selected, fallback: originalMaster,
                                      nativeMaster: originalMaster, referer: catalog.reference.absoluteString,
                                      agent: "", audioRate: native.audioRate)
        guard let url = register(session) else { AdaptivePreference.unavailable(for: owner); return nil }
        return url
    }

    private func register(_ session: AdaptiveSession) -> URL? {
        guard let url = Self.server.master(session.token), let owner = session.catalog.source.owner else {
            session.close()
            return nil
        }
        let retired = lock.withLock { () -> [AdaptiveSession] in
            let obsolete = sessions.filter {
                $0.value.catalog.source.owner == nil || $0.value.catalog.source.owner === owner
            }
            for token in obsolete.keys { sessions.removeValue(forKey: token) }
            sessions[session.token] = session
            return Array(obsolete.values)
        }
        retired.forEach { $0.close() }
        return url
    }

    private func session(token: String) -> AdaptiveSession? { lock.withLock { sessions[token] } }
    private func lookup(_ url: URL) -> AdaptiveSession? { url.pathComponents.dropFirst().first.flatMap { session(token: $0) } }

    func tracks(for url: URL) -> [AdaptiveTrack] { lookup(url)?.tracks() ?? [] }
    func hlsBitrates(for url: URL) -> [Int: Int] { lookup(url)?.bitrates() ?? [:] }
    func quality(for url: URL, buffer: Double?, speed: Double, stalled: Bool) -> Int? {
        lookup(url)?.choose(buffer: buffer, speed: speed, stalled: stalled)
    }

    func confirm(_ quality: Int, for url: URL) {
        guard let session = lookup(url) else { return }
        Task { @MainActor in
            guard self.lookup(url) === session, session.catalog.source.current(),
                  let owner = session.catalog.source.owner else { return }
            AdaptivePreference.report(quality: quality, for: owner)
        }
    }

    @MainActor func didFallBack(_ current: AdaptiveSession) {
        guard session(token: current.token) === current, let owner = current.catalog.source.owner else { return }
        AdaptivePreference.unavailable(for: owner)
    }

    func close(_ url: URL) {
        guard let token = url.pathComponents.dropFirst().first else { return }
        let session = lock.withLock { sessions.removeValue(forKey: token) }
        session?.close()
    }
}
