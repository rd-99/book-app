import Observation

#if os(iOS)
    import UIKit
    import VisionKit
#endif

/// Takes the photo of the page in front of a `PageScanner`.
@MainActor @Observable public final class PageCamera {
    /// A picture to use in place of the camera, where there isn't one.
    public var testPage: PageImage?

    #if os(iOS)
        @ObservationIgnored weak var scanner: DataScannerViewController?
    #endif

    public init() {}

    /// Kept in memory only. Throws `CaptureError.noCamera` if the camera isn't running.
    public func takePhoto() async throws -> PageImage {
        if let testPage { return testPage }
        #if os(iOS)
            if let scanner, scanner.isScanning {
                let photo = try await scanner.capturePhoto()
                if let image = photo.cgImage {
                    return PageImage(image, orientation: .init(photo.imageOrientation))
                }
            }
        #endif
        throw CaptureError.noCamera
    }
}

#if os(iOS)
    extension CGImagePropertyOrientation {
        fileprivate init(_ orientation: UIImage.Orientation) {
            self =
                switch orientation {
                case .up: .up
                case .upMirrored: .upMirrored
                case .down: .down
                case .downMirrored: .downMirrored
                case .left: .left
                case .leftMirrored: .leftMirrored
                case .right: .right
                case .rightMirrored: .rightMirrored
                @unknown default: .up
                }
        }
    }
#endif
