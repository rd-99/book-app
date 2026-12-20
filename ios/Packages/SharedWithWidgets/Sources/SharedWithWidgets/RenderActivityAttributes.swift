import ActivityKit
import Core
import Foundation

/// The Live Activity of an image being drawn.
public struct RenderActivityAttributes: ActivityAttributes {
    public let renderID: String
    /// Opens the image.
    public let link: URL?
    public let bookTitle: String?
    public let placeLabel: String?

    public init(_ subject: RenderSubject) {
        renderID = subject.renderID.rawValue
        link = subject.link.url
        bookTitle = subject.bookTitle
        placeLabel = subject.placeLabel
    }

    /// Plain fields, so that the server can send it as JSON later (RUT-89).
    public struct ContentState: Codable, Hashable, Sendable {
        public let step: Step
        /// The name of the picture in `RenderPictures`, once it's ready.
        public let picture: String?

        public init(step: Step, picture: String? = nil) {
            self.step = step
            self.picture = picture
        }
    }

    public enum Step: String, Codable, Hashable, Sendable {
        case waiting, reading, drawing, ready, failed, lostTouch

        public init(_ stage: RenderStage) {
            self =
                switch stage {
                case .waiting: .waiting
                case .reading: .reading
                case .drawing: .drawing
                }
        }

        /// The stage it's at, until it's over.
        public var stage: RenderStage? { RenderStage(rawValue: rawValue) }

        public var isDrawing: Bool { stage != nil }
    }
}
