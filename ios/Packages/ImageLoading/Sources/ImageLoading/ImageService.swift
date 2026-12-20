import CoreGraphics
import Foundation
import SwiftUI

/// Gets images ready to draw.
public protocol ImageService: Sendable {
    /// The image at `url`, decoded so its longer side is at most `maxPixelSize` pixels. It's never
    /// made larger than it is. Throws a `ServiceError`, or `CancellationError` when its task is
    /// cancelled.
    func image(at url: URL, maxPixelSize: Int) async throws -> CGImage
}

extension EnvironmentValues {
    /// The real one everywhere: the mock backend's images are files, which it loads and keeps too.
    @Entry public var imageService: any ImageService = CachingImageService.shared
}
