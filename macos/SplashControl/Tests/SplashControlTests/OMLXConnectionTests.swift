import Testing
@testable import SplashControl

struct OMLXConnectionTests {
    @Test
    func recoveryDistinguishesClosedAppFromOfflineGateway() {
        #expect(OMLXRecoveryAction(state: .unreachable, appRunning: false) == .launch)
        #expect(OMLXRecoveryAction(state: .unreachable, appRunning: true) == .start)
        #expect(OMLXRecoveryAction(state: .reachable, appRunning: false) == nil)
        #expect(OMLXRecoveryAction(state: .reachable, appRunning: true) == nil)
        #expect(OMLXRecoveryAction(state: .unavailable, appRunning: true) == nil)
        #expect(OMLXRecoveryAction(state: nil, appRunning: false) == nil)
    }

    @Test
    func gatewayReportUsesConfiguredAddressAndDoesNotInventMissingDefaults() {
        let report = OMLXGatewayReport([
            "state": "unreachable",
            "endpoint": ["host": "::1", "port": 9123, "scheme": "http"],
        ])
        #expect(report.state == .unreachable)
        #expect(report.endpoint == "http://[::1]:9123")
        #expect(report.lifecycleAllowed)
        #expect(!OMLXGatewayReport(["lifecycle_allowed": false]).lifecycleAllowed)
        #expect(OMLXGatewayReport([:]).state == .unavailable)
        #expect(OMLXGatewayReport([:]).endpoint == nil)
    }
}
