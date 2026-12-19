import CoreGraphics
import Foundation
import Vision

/// Reads pages with Apple's Vision framework, on the device.
public struct VisionCaptureService: CaptureService {
    public init() {}

    @concurrent public func readPage(in image: PageImage) async throws -> PageText {
        var request = RecognizeTextRequest()
        request.recognitionLevel = .accurate
        request.recognitionLanguages = [Locale.Language(identifier: "en-US")]

        let found = try await request.perform(on: image.image, orientation: image.orientation)
        try Task.checkCancellation()
        let page = PageText(blocks: found.compactMap { TextBlock($0, in: image.size) })
        guard !page.text.isEmpty else { throw CaptureError.noText }
        return page
    }
}

extension TextBlock {
    fileprivate init?(_ observation: RecognizedTextObservation, in size: CGSize) {
        guard let best = observation.topCandidates(1).first else { return nil }
        func point(_ corner: NormalizedPoint) -> CGPoint { corner.toImageCoordinates(size, origin: .upperLeft) }
        self.init(
            text: best.string,
            topLeft: point(observation.topLeft),
            topRight: point(observation.topRight),
            bottomRight: point(observation.bottomRight),
            bottomLeft: point(observation.bottomLeft)
        )
    }
}
