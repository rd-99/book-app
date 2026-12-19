import Foundation
import SwiftUI

/// Reads the text of a page. Nothing leaves the device.
public protocol CaptureService: Sendable {
    /// Throws a `CaptureError`, or `CancellationError` when its task is cancelled.
    func readPage(in image: PageImage) async throws -> PageText
}

/// Why a picture couldn't be read. `localizedDescription` is written for the reader.
public enum CaptureError: LocalizedError {
    /// The file isn't an image, or is damaged.
    case notAnImage
    /// There's no text in it.
    case noText
    /// The camera isn't running.
    case noCamera

    public var errorDescription: String? {
        switch self {
        case .notAnImage: "That image couldn't be opened. Try another one."
        case .noText: "There's no text we can read there. Try again with the whole page in view."
        case .noCamera: "The camera isn't available right now. Try again in a moment."
        }
    }
}

extension EnvironmentValues {
    /// A mock in previews; the app sets the real one, which needs no server.
    @Entry public var captureService: any CaptureService = MockCaptureService()
}
