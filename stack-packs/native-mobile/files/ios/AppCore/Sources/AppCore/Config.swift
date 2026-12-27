import Foundation

/// Where the backend is, without a trailing slash.
///
/// The app reads `API_URL` from its Info.plist, which the build fills from the `API_URL` build setting
/// (project.yml; `sh scripts/native.sh` passes the value from .env). The default is the backend on this
/// computer, which the iOS simulator reaches as localhost.
public enum Config {
    public static let defaultAPIURL = "http://localhost:8000"

    public static func apiURL(_ value: String?) -> String {
        var url = (value ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        if url.isEmpty { url = defaultAPIURL }
        while url.hasSuffix("/") { url.removeLast() }
        return url
    }

    /// The value the build wrote into the bundle's Info.plist.
    public static func apiURL(bundle: Bundle = .main) -> String {
        apiURL(bundle.object(forInfoDictionaryKey: "API_URL") as? String)
    }
}
