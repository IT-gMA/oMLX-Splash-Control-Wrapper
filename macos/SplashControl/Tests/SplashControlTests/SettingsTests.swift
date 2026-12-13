import Foundation
import Testing
@testable import SplashControl

@MainActor
struct SettingsTests {
    @Test
    func preferencesPersistAndInvalidValuesFallBack() throws {
        let suite = "local.splash-control.settings-tests.\(UUID())"
        let defaults = try #require(UserDefaults(suiteName: suite))
        defer { defaults.removePersistentDomain(forName: suite) }

        let model = DashboardModel(defaults: defaults)
        #expect(model.modelNameAscending)
        #expect(model.runtimePollSeconds == 5)
        #expect(model.autoRefreshOnLaunch)
        #expect(model.confirmBeforeLoad)
        #expect(!model.reopenLastTab)
        #expect(model.activeTab == "Overview")

        model.modelNameAscending = false
        model.runtimePollSeconds = 10
        model.autoRefreshOnLaunch = false
        model.confirmBeforeLoad = false
        model.activeTab = "Runtime"
        #expect(DashboardModel(defaults: defaults).activeTab == "Overview")

        model.reopenLastTab = true
        let reopened = DashboardModel(defaults: defaults)
        #expect(!reopened.modelNameAscending)
        #expect(reopened.runtimePollSeconds == 10)
        #expect(!reopened.autoRefreshOnLaunch)
        #expect(!reopened.confirmBeforeLoad)
        #expect(reopened.reopenLastTab)
        #expect(reopened.activeTab == "Runtime")

        defaults.set(999, forKey: AppPreferences.runtimePollKey)
        defaults.set("Removed tab", forKey: AppPreferences.lastTabKey)
        let fallback = DashboardModel(defaults: defaults)
        #expect(fallback.runtimePollSeconds == 5)
        #expect(fallback.activeTab == "Overview")
    }

    @Test
    func optingOutOfLaunchRefreshWaitsForAnExplicitCatalogRequest() async throws {
        let suite = "local.splash-control.refresh-tests.\(UUID())"
        let defaults = try #require(UserDefaults(suiteName: suite))
        defer { defaults.removePersistentDomain(forName: suite) }
        defaults.set(false, forKey: AppPreferences.autoRefreshKey)
        let model = DashboardModel(bridge: CoreBridge(executableURL: URL(fileURLWithPath: "/usr/bin/false")),
                                   defaults: defaults)

        #expect(model.awaitingManualCatalogRefresh)
        await model.refreshModels()
        #expect(!model.awaitingManualCatalogRefresh)
        #expect(model.errorMessage != nil)
    }

    @Test
    func routinePromptCanBeSkippedButAssignmentAndPolicyEditsCannot() throws {
        let suite = "local.splash-control.load-confirmation-tests.\(UUID())"
        let defaults = try #require(UserDefaults(suiteName: suite))
        defer { defaults.removePersistentDomain(forName: suite) }
        let model = DashboardModel(defaults: defaults)
        let assigned = try #require(ModelSummary.parse([
            "id": "assigned",
            "model_format": "safetensors",
            "settings": ["external_engine": "splash"],
            "splash_eligibility": ["state": "eligible", "reason": "Fixture"],
        ]))
        let unassigned = try #require(ModelSummary.parse([
            "id": "unassigned",
            "model_format": "safetensors",
            "splash_eligibility": ["state": "eligible", "reason": "Fixture"],
        ]))
        model.applyCatalog(source: "omlx_discovery", rows: [assigned, unassigned])
        #expect(model.needsLoadConfirmation(for: assigned))
        model.confirmBeforeLoad = false
        #expect(!model.needsLoadConfirmation(for: assigned))

        model.requestLoad(unassigned)
        if case .load(let target) = model.confirmation {
            #expect(target.id == unassigned.id)
        } else {
            Issue.record("Assigning Splash must ask for confirmation")
        }

        model.confirmation = nil
        model.selectedID = assigned.id
        model.expertMode = "Fixed"
        model.requestLoad(assigned)
        if case .load(let target) = model.confirmation {
            #expect(target.id == assigned.id)
            #expect(model.loadConfirmationMessage(for: target).contains("saved for this model first"))
        } else {
            Issue.record("Saving pending Memory edits must ask for confirmation")
        }
    }
}
