import Foundation
#if os(iOS)
import SwiftUI
#endif

struct ViewerCountVideo: Hashable {
    let bvid: String
    let cid: Int64

    init?(bvid: String, cid: Int64) {
        let bytes = bvid.utf8
        guard cid > 0, bytes.count == 12, bvid.hasPrefix("BV"),
              bytes.dropFirst(2).allSatisfy({
                  (48...57).contains($0) || (65...90).contains($0) || (97...122).contains($0)
              }) else { return nil }
        self.bvid = bvid
        self.cid = cid
    }
}

enum ViewerCountAPI {
    private struct Envelope: Decodable {
        let code: Int
        let data: Counts?
    }

    private struct Counts: Decodable {
        struct Visibility: Decodable { let total: Bool? }
        let total: String?
        let visibility: Visibility?

        enum CodingKeys: String, CodingKey {
            case total
            case visibility = "show_switch"
        }

        init(from decoder: Decoder) throws {
            let fields = try decoder.container(keyedBy: CodingKeys.self)
            visibility = try fields.decodeIfPresent(Visibility.self, forKey: .visibility)
            if let text = try? fields.decode(String.self, forKey: .total) {
                total = text.trimmingCharacters(in: .whitespacesAndNewlines)
            } else {
                total = (try? fields.decode(Int64.self, forKey: .total)).map(String.init)
            }
        }
    }

    static func displayTotal(from data: Data) -> String? {
        guard let envelope = try? JSONDecoder().decode(Envelope.self, from: data),
              envelope.code == 0, let counts = envelope.data, counts.visibility?.total == true,
              let total = counts.total, total.utf8.count <= 32,
              total.range(of: #"^[<>]?[0-9]+(?:\.[0-9]+)?[万亿]?\+?$"#, options: .regularExpression) != nil
        else { return nil }
        return total
    }

    #if os(iOS)
    private static let session: URLSession = {
        let config = URLSessionConfiguration.ephemeral
        config.httpShouldSetCookies = false
        config.httpCookieStorage = nil
        config.urlCredentialStorage = nil
        config.urlCache = nil
        return URLSession(configuration: config)
    }()

    static func fetch(_ video: ViewerCountVideo) async throws -> String? {
        var url = URLComponents()
        url.scheme = "https"
        url.host = "api.bilibili.com"
        url.path = "/x/player/online/total"
        let bucket = Int64((Date().timeIntervalSince1970 / 30).rounded(.up))
        url.queryItems = [
            URLQueryItem(name: "bvid", value: video.bvid),
            URLQueryItem(name: "cid", value: String(video.cid)),
            URLQueryItem(name: "ts", value: String(bucket)),
        ]
        guard let endpoint = url.url else { return nil }
        var request = URLRequest(url: endpoint, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 10)
        request.setValue("https://www.bilibili.com/video/\(video.bvid)/", forHTTPHeaderField: "Referer")
        request.setValue("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Version/17.0 Mobile/15E148 Safari/604.1", forHTTPHeaderField: "User-Agent")
        let (bytes, response) = try await session.data(for: request)
        guard (response as? HTTPURLResponse)?.statusCode == 200 else { return nil }
        return displayTotal(from: bytes)
    }
    #endif
}

#if os(iOS)
private struct ViewerCountBadge: View {
    let video: ViewerCountVideo
    @Environment(\.scenePhase) private var phase
    @State private var total: String?

    var body: some View {
        HStack(spacing: 3) {
            if phase == .active, let total {
                Image(systemName: "person.2").accessibilityHidden(true)
                Text(verbatim: "\(total)人正在看").lineLimit(1)
                    .accessibilityLabel(Text(verbatim: "\(total)人正在观看此视频"))
            }
        }
        .task(id: phase == .active) {
            total = nil
            guard phase == .active else { return }
            while !Task.isCancelled {
                let value = try? await ViewerCountAPI.fetch(video)
                guard !Task.isCancelled else { return }
                total = value
                do { try await Task.sleep(for: .seconds(30)) } catch { return }
            }
        }
    }
}

// Called while constructing the host's SwiftUI metadata row. The host lends a
// Swift String and an uninitialized AnyView? slot for the duration of this call.
@MainActor
@_cdecl("LiLite150WriteOnlineView")
public func writeOnlineView(_ bvid: UnsafeRawPointer, _ cid: Int64, _ output: UnsafeMutableRawPointer) {
    let key = ViewerCountVideo(bvid: bvid.assumingMemoryBound(to: String.self).pointee, cid: cid)
    let view = key.map { AnyView(ViewerCountBadge(video: $0).id($0)) }
    output.assumingMemoryBound(to: AnyView?.self).initialize(to: view)
}
#endif
