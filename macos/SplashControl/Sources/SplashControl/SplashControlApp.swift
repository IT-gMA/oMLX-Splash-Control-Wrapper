import AppKit
import SwiftUI

enum SidebarShortcut {
    static func toggledVisibility(
        _ visibility: NavigationSplitViewVisibility
    ) -> NavigationSplitViewVisibility {
        visibility == .detailOnly ? .all : .detailOnly
    }
}

@main
struct SplashControlApp: App {
    @StateObject private var model = DashboardModel()
    @State private var sidebarVisibility: NavigationSplitViewVisibility = .all
    @Environment(\.openWindow) private var openWindow

    var body: some Scene {
        WindowGroup {
            ContentView(model: model, sidebarVisibility: $sidebarVisibility)
                .frame(minWidth: 980, minHeight: 640)
        }
        .windowStyle(.automatic)
        .commands {
            CommandGroup(replacing: .newItem) {}
            CommandGroup(after: .sidebar) {
                Button(sidebarVisibility == .detailOnly ? "Show Sidebar" : "Hide Sidebar") {
                    sidebarVisibility = SidebarShortcut.toggledVisibility(sidebarVisibility)
                }
                .keyboardShortcut("s", modifiers: .command)
            }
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
        .windowResizability(.contentSize)

        Window("Splash Control Help", id: "help") {
            HelpGuideView()
        }
        .windowResizability(.contentMinSize)
        .defaultSize(width: 900, height: 600)
        .commandsRemoved()
    }
}
