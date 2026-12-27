import AppCore
import SwiftUI

@main
struct MainApp: App {
    private let api = APIClient(baseURL: Config.apiURL())

    var body: some Scene {
        WindowGroup {
            HomeView(api: api)
        }
    }
}
