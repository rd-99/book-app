import CoreGraphics
import Foundation
import ImageIO

/// A picture of a page. It's read and then dropped, never stored or sent.
public struct PageImage: Sendable {
    public let image: CGImage
    /// How to turn `image` to get it the right way up.
    public let orientation: CGImagePropertyOrientation

    public init(_ image: CGImage, orientation: CGImagePropertyOrientation = .up) {
        self.image = image
        self.orientation = orientation
    }

    /// Decodes an image file, e.g. a screenshot. Throws `CaptureError.notAnImage` if it can't.
    @concurrent public static func decode(_ file: Data) async throws -> PageImage {
        // Decoded here rather than when it's first drawn, which would be on the main thread.
        let options = [kCGImageSourceShouldCacheImmediately: true] as CFDictionary
        guard let source = CGImageSourceCreateWithData(file as CFData, nil),
            let image = CGImageSourceCreateImageAtIndex(source, 0, options)
        else { throw CaptureError.notAnImage }
        let properties = CGImageSourceCopyPropertiesAtIndex(source, 0, nil) as? [CFString: Any]
        let orientation = (properties?[kCGImagePropertyOrientation] as? UInt32).flatMap(CGImagePropertyOrientation.init)
        return PageImage(image, orientation: orientation ?? .up)
    }

    /// Its size in pixels, the right way up.
    var size: CGSize {
        switch orientation {
        case .left, .leftMirrored, .right, .rightMirrored: CGSize(width: image.height, height: image.width)
        default: CGSize(width: image.width, height: image.height)
        }
    }
}
