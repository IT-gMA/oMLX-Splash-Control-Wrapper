import AppKit
import Foundation

enum ModelDetailActions {
    static func copy(_ value: String, to pasteboard: NSPasteboard = .general) -> Bool {
        pasteboard.clearContents()
        return pasteboard.setString(value, forType: .string)
    }

    static func folderURL(for path: String) -> URL? {
        let expandedPath = NSString(string: path).expandingTildeInPath
        guard NSString(string: expandedPath).isAbsolutePath else { return nil }

        let url = URL(fileURLWithPath: expandedPath).standardizedFileURL
        var isDirectory: ObjCBool = false
        guard FileManager.default.fileExists(atPath: url.path, isDirectory: &isDirectory) else {
            return nil
        }
        return isDirectory.boolValue ? url : url.deletingLastPathComponent()
    }

    static func openModelFolder(
        at path: String,
        workspace: NSWorkspace = .shared
    ) -> Bool {
        guard let folderURL = folderURL(for: path) else { return false }
        return workspace.open(folderURL)
    }
}
