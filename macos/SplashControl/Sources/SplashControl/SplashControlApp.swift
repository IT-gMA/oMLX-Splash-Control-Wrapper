import SwiftUI

@main
struct SplashControlApp: App {
    @StateObject private var model = DashboardModel()
    @Environment(\.openWindow) private var openWindow

    var body: some Scene {
        WindowGroup {
            ContentView(model: model)
                .frame(minWidth: 980, minHeight: 640)
        }
        .windowStyle(.automatic)
        .commands {
            CommandGroup(replacing: .newItem) {}
            CommandGroup(replacing: .help) {
                Button("Splash Control Help") {
                    openWindow(id: "help")
                }
                .keyboardShortcut("/", modifiers: [.command, .shift])
                Button("Refresh Splash Control") {
                    Task { await model.refreshModels() }
                }
                .keyboardShortcut("r", modifiers: [.command])
            }
        }

        Window("Splash Control Help", id: "help") {
            HelpGuideView()
        }
        .windowResizability(.contentMinSize)
        .defaultSize(width: 900, height: 600)
        .commandsRemoved()
    }
}
