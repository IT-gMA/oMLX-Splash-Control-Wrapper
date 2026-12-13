import AppKit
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
            CommandGroup(replacing: .appVisibility) {
                Button("Hide Splash Control") { NSApp.hide(nil) }
                    .keyboardShortcut("h", modifiers: .command)
                // Keep the menu action without competing for the Help shortcut.
                Button("Hide Others") { NSApp.hideOtherApplications(nil) }
                Button("Show All") { NSApp.unhideAllApplications(nil) }
            }
            CommandGroup(replacing: .help) {
                Button("Splash Control Help") {
                    openWindow(id: "help")
                }
                .keyboardShortcut("h", modifiers: [.command, .option])
                Button("Refresh Splash Control") {
                    Task { await model.refreshModels() }
                }
                .keyboardShortcut("r", modifiers: [.command])
            }
        }

        Settings {
            SettingsView(model: model)
        }
        .windowResizability(.contentMinSize)

        Window("Splash Control Help", id: "help") {
            HelpGuideView()
        }
        .windowResizability(.contentMinSize)
        .defaultSize(width: 900, height: 600)
        .commandsRemoved()
    }
}
