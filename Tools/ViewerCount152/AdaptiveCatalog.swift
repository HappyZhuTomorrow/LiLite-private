import Foundation

// Build 77's ordinary PlayerModel already owns the account-filtered DashFormats.
// Read those stored Swift values only at the player's successful load seam.
struct AdaptiveCatalog {
    final class Source {
        weak var owner: AnyObject?
        let generation: UUID
        let account: String
        let cid: Int64

        init(owner: AnyObject, generation: UUID, account: String, cid: Int64) {
            self.owner = owner
            self.generation = generation
            self.account = account
            self.cid = cid
        }

        @MainActor func current() -> Bool {
            guard let owner, AdaptivePreference.isAutomatic(for: owner) else { return false }
            return field(owner, "generation") as? UUID == generation
                && field(owner, "activeVideoOwner") as? String == account
                && field(owner, "activeCID") as? Int64 == cid
        }
    }

    let source: Source
    let reference: URL
    let video: [AdaptiveTrack]
    let audio: [AdaptiveTrack]

    static func field(_ value: Any, _ name: String) -> Any? {
        guard var raw = Mirror(reflecting: value).descendant(name) else { return nil }
        while Mirror(reflecting: raw).displayStyle == .optional {
            guard let wrapped = Mirror(reflecting: raw).children.first else { return nil }
            raw = wrapped.value
        }
        return raw
    }

    static func track(_ value: Any) -> AdaptiveTrack? {
        guard let id = field(value, "id") as? Int, let codec = field(value, "codecs") as? String,
              let rate = field(value, "bandwidth") as? Int, let base = field(value, "baseUrl") as? String,
              let segments = field(value, "SegmentBase"), let initial = field(segments, "Initialization") as? String,
              let index = field(segments, "indexRange") as? String else { return nil }
        let addresses = [base] + (field(value, "backupUrl") as? [String] ?? [])
        let urls = addresses.compactMap { string -> URL? in
            guard var parts = URLComponents(string: string.hasPrefix("//") ? "https:" + string : string),
                  ["https", "http"].contains(parts.scheme?.lowercased() ?? ""), parts.host != nil,
                  parts.user == nil, parts.password == nil else { return nil }
            parts.scheme = "https"
            return parts.url
        }
        guard !urls.isEmpty else { return nil }
        return AdaptiveTrack(quality: id, codec: codec, bandwidth: rate,
                             width: field(value, "width") as? Int, height: field(value, "height") as? Int,
                             frameRate: field(value, "frameRate") as? Double, urls: urls,
                             initialization: initial, indexRange: index)
    }

    @MainActor init?(_ owner: AnyObject) {
        guard let formats = Self.field(owner, "dash"), Self.field(formats, "isPreview") as? Bool == false,
              Self.field(owner, "episodeSource") == nil, Self.field(owner, "chosenAddresses") == nil,
              let cid = Self.field(owner, "activeCID") as? Int64, cid > 0,
              let account = Self.field(owner, "activeVideoOwner") as? String,
              let generation = Self.field(owner, "generation") as? UUID,
              let ref = Self.field(owner, "reference") as? URL, ref.scheme == "https",
              let list = Self.field(formats, "video") as? [Any] else { return nil }
        video = list.compactMap(Self.track)
        guard Set(video.map(\.quality)).count >= 2 else { return nil }
        audio = (Self.field(formats, "audio") as? [Any] ?? []).compactMap(Self.track)
        reference = ref
        source = Source(owner: owner, generation: generation, account: account, cid: cid)
    }

    // The stock AV bridge may provide a processor, a local decoder or an offline file.
    // Preserve those video routes. Its selected audio continues through the stock bridge.
    @MainActor static func nativeVideo(_ owner: AnyObject) -> (track: AdaptiveTrack, audioRate: Int)? {
        guard let bridge = field(owner, "bridge"), field(bridge, "local") == nil,
              let route = field(bridge, "decodeRoute"), String(describing: route) == "direct",
              let tracks = field(bridge, "tracks") as? [String: Any],
              let video = tracks["v"], let stream = field(video, "stream"), let selected = track(stream)
        else { return nil }
        let audio = tracks["a"].flatMap { field($0, "stream") }.flatMap { field($0, "bandwidth") as? Int }
        return (selected, field(bridge, "filteredAudioRate") as? Int ?? audio ?? 0)
    }
}
