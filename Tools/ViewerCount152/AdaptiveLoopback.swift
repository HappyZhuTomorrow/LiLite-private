import Foundation
import Network

struct AdaptiveResponse {
    var code: Int
    var type: String = "application/octet-stream"
    var body = Data()
    var headers = [String: String]()
    var length: Int?

    static func playlist(_ text: String, head: Bool) -> Self {
        let data = Data(text.utf8)
        return .init(code: 200, type: "application/vnd.apple.mpegurl",
                     body: head ? Data() : data, length: data.count)
    }
}

// NWListener is bound exclusively to IPv4 loopback. Each media load has its own
// unguessable path and the request can only address that session's indexed fragments.
final class AdaptiveLoopback: @unchecked Sendable {
    typealias Serve = @Sendable ([String], String?, Bool) async -> AdaptiveResponse
    private let queue = DispatchQueue(label: "lilite.adaptive.http")
    private let condition = NSCondition()
    private var listener: NWListener?
    private var port: UInt16?
    private let serve: Serve
    private var requests = [ObjectIdentifier: Task<Void, Never>]()
    private var connections = [ObjectIdentifier: NWConnection]()

    init(serve: @escaping Serve) { self.serve = serve }

    func warm() {
        condition.lock()
        defer { condition.unlock() }
        guard listener == nil else { return }
        let parameters = NWParameters.tcp
        parameters.requiredLocalEndpoint = .hostPort(host: "127.0.0.1", port: .any)
        guard let socket = try? NWListener(using: parameters) else { return }
        listener = socket
        socket.stateUpdateHandler = { [weak self, weak socket] state in
            guard let self, let socket else { return }
            self.condition.lock()
            defer { self.condition.unlock() }
            guard self.listener === socket else { return }
            switch state {
            case .ready: self.port = socket.port?.rawValue
            case .failed, .cancelled: self.port = nil; self.listener = nil
            default: return
            }
            self.condition.broadcast()
        }
        socket.newConnectionHandler = { [weak self] connection in self?.accept(connection) }
        socket.start(queue: queue)
    }

    func master(_ token: String) -> URL? {
        warm()
        condition.lock()
        defer { condition.unlock() }
        let deadline = Date(timeIntervalSinceNow: 0.20)
        while port == nil, listener != nil, condition.wait(until: deadline) {}
        guard let port else { return nil }
        return URL(string: "http://127.0.0.1:\(port)/\(token)/master.m3u8")
    }

    private func accept(_ connection: NWConnection) {
        guard connections.count < 64 else { connection.cancel(); return }
        let key = ObjectIdentifier(connection)
        connections[key] = connection
        connection.stateUpdateHandler = { [weak self, weak connection] state in
            switch state {
            case .failed, .cancelled:
                self?.requests.removeValue(forKey: key)?.cancel()
                self?.connections.removeValue(forKey: key)
                connection?.cancel()
            default: break
            }
        }
        connection.start(queue: queue)
        receive(connection, prefix: Data())
    }

    private func receive(_ connection: NWConnection, prefix: Data) {
        connection.receive(minimumIncompleteLength: 1, maximumLength: 8192) { [weak self] data, _, ended, error in
            guard let self, error == nil, let data, !data.isEmpty else { connection.cancel(); return }
            var header = prefix
            header.append(data)
            guard header.count <= 16384 else { self.send(.init(code: 431), on: connection); return }
            guard let end = header.range(of: Data("\r\n\r\n".utf8)) else {
                if ended { connection.cancel() } else { self.receive(connection, prefix: header) }
                return
            }
            let lines = String(decoding: header[..<end.lowerBound], as: UTF8.self).components(separatedBy: "\r\n")
            let fields = lines.first?.split(separator: " ") ?? []
            guard fields.count == 3, ["GET", "HEAD"].contains(String(fields[0])),
                  fields[1].first == "/" else { self.send(.init(code: 400), on: connection); return }
            let path = fields[1].split(separator: "/").map(String.init)
            let ranges = lines.dropFirst().filter { $0.lowercased().hasPrefix("range:") }
            guard ranges.count <= 1 else { self.send(.init(code: 416), on: connection); return }
            let range = ranges.first.map { String($0.dropFirst(6)).trimmingCharacters(in: .whitespaces) }
            let head = fields[0] == "HEAD"
            let key = ObjectIdentifier(connection)
            self.requests[key] = Task {
                let result = await self.serve(path, range, head)
                guard !Task.isCancelled else { return }
                self.queue.async {
                    guard self.connections[key] === connection else { return }
                    self.send(result, on: connection)
                }
            }
        }
    }

    private func send(_ result: AdaptiveResponse, on connection: NWConnection) {
        let reason: String
        switch result.code {
        case 200: reason = "OK"
        case 206: reason = "Partial Content"
        case 307: reason = "Temporary Redirect"
        default: reason = "Request Failed"
        }
        var header = "HTTP/1.1 \(result.code) \(reason)\r\nContent-Type: \(result.type)\r\n"
        header += "Content-Length: \(result.length ?? result.body.count)\r\nConnection: close\r\nCache-Control: no-store\r\n"
        for (name, value) in result.headers { header += "\(name): \(value)\r\n" }
        let bytes = Data((header + "\r\n").utf8)
        connection.send(content: bytes, completion: .contentProcessed { error in
            guard error == nil, !result.body.isEmpty else { connection.cancel(); return }
            connection.send(content: result.body, completion: .contentProcessed { _ in connection.cancel() })
        })
    }
}
