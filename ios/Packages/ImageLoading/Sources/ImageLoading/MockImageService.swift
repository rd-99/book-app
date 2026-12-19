import Core
import CoreGraphics
import Foundation

/// Never finishes, or always fails, for previews of those states.
public struct MockImageService: ImageService {
    /// Nil to keep loading.
    public var failure: ServiceError?

    public init(failure: ServiceError? = nil) {
        self.failure = failure
    }

    public func image(at url: URL, maxPixelSize: Int) async throws -> CGImage {
        if let failure { throw failure }
        while true { try await Task.sleep(for: .seconds(3600)) }
    }
}
