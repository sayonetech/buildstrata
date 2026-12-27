import AppCore
import SwiftUI

/// The first screen: says whether the backend answers.
struct HomeView: View {
    let api: APIClient
    @State private var up: Bool?

    var body: some View {
        VStack(spacing: 8) {
            Text("Home").font(.title2)
            Text(HomeStatus(up: up).text)
            Text(api.baseURL).foregroundStyle(.secondary)
        }
        .padding(24)
        .task { up = await api.backendIsUp() }
    }
}

#Preview {
    HomeView(api: APIClient(baseURL: Config.defaultAPIURL))
}
