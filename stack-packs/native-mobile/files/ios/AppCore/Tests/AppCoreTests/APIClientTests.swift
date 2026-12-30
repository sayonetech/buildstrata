import Foundation
import Testing

@testable import AppCore

/// Records the requests and answers each with the same response.
final class FakeBackend: @unchecked Sendable {
    private let lock = NSLock()
    private var requests: [HTTPRequest] = []
    let response: HTTPResponse

    init(status: Int, json: String, contentType: String = "application/json") {
        response = HTTPResponse(status: status, contentType: contentType, body: Data(json.utf8))
    }

    var sent: [HTTPRequest] { lock.withLock { requests } }

    func client() -> APIClient {
        APIClient(baseURL: "http://backend.test") { request in
            self.lock.withLock { self.requests.append(request) }
            return self.response
        }
    }
}

struct Thing: Codable, Equatable {
    let name: String
}

@Test func getDecodesJSONFromTheBaseURL() async throws {
    let backend = FakeBackend(status: 200, json: #"{"name": "a"}"#)
    let thing = try await backend.client().get("/api/v1/things/1", as: Thing.self)
    #expect(thing == Thing(name: "a"))
    #expect(backend.sent.first?.url == "http://backend.test/api/v1/things/1")
    #expect(backend.sent.first?.method == "GET")
}

@Test func postSendsJSON() async throws {
    let backend = FakeBackend(status: 201, json: #"{"name": "a"}"#)
    _ = try await backend.client().post("/api/v1/things", body: Thing(name: "a"), as: Thing.self)
    let request = try #require(backend.sent.first)
    #expect(request.method == "POST")
    #expect(request.headers["Content-Type"] == "application/json")
    #expect(try JSONDecoder().decode(Thing.self, from: #require(request.body)) == Thing(name: "a"))
}

@Test func anErrorStatusThrowsTheProblemDocument() async {
    let backend = FakeBackend(
        status: 404, json: #"{"title": "Not Found", "status": 404, "detail": "No such thing"}"#,
        contentType: "application/problem+json")
    await #expect(throws: APIError(status: 404, problem: ["title": "Not Found", "detail": "No such thing"])) {
        try await backend.client().get("/api/v1/things/9", as: Thing.self)
    }
}

@Test func anErrorWithoutJSONNamesTheStatus() async {
    let backend = FakeBackend(status: 502, json: "Bad Gateway", contentType: "text/plain")
    do {
        _ = try await backend.client().get("/api/v1/things", as: Thing.self)
        Issue.record("expected APIError")
    } catch let error as APIError {
        #expect(error.message == "HTTP 502")
    } catch {
        Issue.record("unexpected \(error)")
    }
}

@Test func anErrorPageThatIsNotJSONStillNamesTheStatus() async {
    let backend = FakeBackend(status: 500, json: "<html>Internal Server Error</html>")
    await #expect(throws: APIError(status: 500, problem: nil)) {
        try await backend.client().get("/api/v1/things", as: Thing.self)
    }
}

@Test func aCutOffBodyIsADecodingError() async {
    let backend = FakeBackend(status: 200, json: #"{"name": "#)
    await #expect(throws: DecodingError.self) {
        try await backend.client().get("/api/v1/things/1", as: Thing.self)
    }
}

@Test func backendIsDownWhenItAnswersWithBrokenJSON() async {
    #expect(await FakeBackend(status: 200, json: #"{"status": "o"#).client().backendIsUp() == false)
}

@Test func backendIsUpReadsTheHealthRoute() async {
    let up = FakeBackend(status: 200, json: #"{"status": "ok"}"#)
    #expect(await up.client().backendIsUp())
    #expect(up.sent.first?.url == "http://backend.test/healthz")
    #expect(await FakeBackend(status: 503, json: #"{"status": "unavailable"}"#).client().backendIsUp() == false)
}

@Test func backendIsDownWhenTheNetworkFails() async {
    let offline = APIClient(baseURL: "http://backend.test") { _ in throw URLError(.cannotConnectToHost) }
    #expect(await offline.backendIsUp() == false)
}

@Test func configDropsTrailingSlashesAndDefaultsToLocalhost() {
    #expect(Config.apiURL("https://api.example.com//") == "https://api.example.com")
    #expect(Config.apiURL("  ") == Config.defaultAPIURL)
    #expect(Config.apiURL(nil) == "http://localhost:8000")
}

@Test func homeStatusNamesEachState() {
    #expect(HomeStatus(up: nil).text == "Checking the backend…")
    #expect(HomeStatus(up: true) == .up)
    #expect(HomeStatus(up: false).text == "The backend cannot be reached")
}
