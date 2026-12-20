import AppIntents

/// Opens the scanner for the book the reader is on, or the Library if they aren't on one. The one
/// intent behind the control, the Action button, Siri and Shortcuts.
public struct CapturePageIntent: AppIntent {
    public static let title: LocalizedStringResource = "Capture Page"
    public static let description = IntentDescription("Opens the scanner for the book you're reading.")
    /// So `perform` runs in the app, never in the extension, which has no inbox.
    public static let supportedModes: IntentModes = .foreground(.immediate)

    @Dependency private var inbox: LinkInbox

    public init() {}

    @MainActor public func perform() async throws -> some IntentResult {
        inbox.link = .capture
        return .result()
    }
}
