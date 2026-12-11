import SwiftUI

@main
struct SplashControlApp: App {
    @StateObject private var model = DashboardModel()

    var body: some Scene {
        WindowGroup {
            ContentView(model: model)
                .frame(minWidth: 980, minHeight: 640)
        }
        .windowStyle(.automatic)
        .commands {
            CommandGroup(replacing: .newItem) {}
            CommandGroup(after: .help) {
                Button("Refresh Splash Control") {
                    Task { await model.refreshModels() }
                }
                .keyboardShortcut("r", modifiers: [.command])
            }
        }
    }
}
