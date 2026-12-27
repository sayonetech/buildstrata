import Foundation

#if canImport(FoundationNetworking)
    import FoundationNetworking
#endif

/// One HTTP exchange; tests pass their own `Transport` instead of the network.
public struct HTTPRequest: Sendable, Equatable {
    public var method: String
    public var url: String
    public var headers: [String: String]
    public var body: Data?
}

public struct HTTPResponse: Sendable {
    public var status: Int
    public var contentType: String?
    public var body: Data

    public init(status: Int, contentType: String?, body: Data) {
        self.status = status
        self.contentType = contentType
        self.body = body
    }
}

public typealias Transport = @Sendable (HTTPRequest) async throws -> HTTPResponse

/// An error status from the backend, with its RFC 9457 problem document when it sent one.
public struct APIError: Error, Equatable {
    public let status: Int
    public let problem: [String: String]?

    public var message: String {
        problem?["detail"] ?? problem?["title"] ?? "HTTP \(status)"
    }
}

/// Calls the backend (paths such as /api/v1/things) and decodes its JSON.
public struct APIClient: Sendable {
    public let baseURL: String
    private let transport: Transport

    public init(baseURL: String, transport: @escaping Transport = APIClient.urlSession) {
        self.baseURL = baseURL
        self.transport = transport
    }

    /// GET `path` and decode the JSON body as `T`.
    public func get<T: Decodable>(_ path: String, as type: T.Type = T.self) async throws -> T {
        let response = try await send(HTTPRequest(method: "GET", url: baseURL + path, headers: Self.accept))
        return try JSONDecoder().decode(T.self, from: response.body)
    }

    /// POST `body` as JSON to `path` and decode the JSON answer as `T`.
    public func post<T: Decodable>(_ path: String, body: some Encodable, as type: T.Type = T.self) async throws -> T {
        var headers = Self.accept
        headers["Content-Type"] = "application/json"
        let request = HTTPRequest(
            method: "POST", url: baseURL + path, headers: headers, body: try JSONEncoder().encode(body))
        return try JSONDecoder().decode(T.self, from: try await send(request).body)
    }

    /// True when the backend answers its liveness route, /healthz, with {"status": "ok"}.
    public func backendIsUp() async -> Bool {
        struct Health: Decodable { let status: String }
        return (try? await get("/healthz", as: Health.self).status) == "ok"
    }

    private func send(_ request: HTTPRequest) async throws -> HTTPResponse {
        let response = try await transport(request)
        if response.status >= 400 {
            let isJSON = response.contentType?.contains("json") ?? false
            let problem = isJSON ? Self.problem(from: response.body) : nil
            throw APIError(status: response.status, problem: problem)
        }
        return response
    }

    /// The problem document's string members (type, title, detail, instance).
    private static func problem(from body: Data) -> [String: String]? {
        guard let object = try? JSONSerialization.jsonObject(with: body) as? [String: Any] else { return nil }
        return object.compactMapValues { $0 as? String }
    }

    private static let accept = ["Accept": "application/json, application/problem+json"]

    /// The network, through URLSession.
    public static let urlSession: Transport = { request in
        guard let url = URL(string: request.url) else { throw URLError(.badURL) }
        var urlRequest = URLRequest(url: url, timeoutInterval: 10)
        urlRequest.httpMethod = request.method
        urlRequest.httpBody = request.body
        for (name, value) in request.headers { urlRequest.setValue(value, forHTTPHeaderField: name) }
        let (data, response) = try await URLSession.shared.data(for: urlRequest)
        let http = response as? HTTPURLResponse
        return HTTPResponse(
            status: http?.statusCode ?? 0, contentType: http?.value(forHTTPHeaderField: "Content-Type"), body: data)
    }
}

extension HTTPRequest {
    public init(method: String, url: String, headers: [String: String]) {
        self.init(method: method, url: url, headers: headers, body: nil)
    }
}
