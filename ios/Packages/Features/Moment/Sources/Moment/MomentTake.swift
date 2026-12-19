import Core
import Foundation

/// One image of the moment, being drawn or drawn: the first, or one more from Regenerate
/// or a Tweak.
struct MomentTake: Identifiable, Equatable {
    /// In the order they were asked for.
    let id: Int
    let source: Source
    /// Nil for an existing image until the server has answered.
    var styleID: StyleID?
    /// The change it was drawn with, as the server keeps it.
    var tweak: String?
    /// Nil until the server has answered, and when it's to be asked again.
    var render: Render?
    var phase = Phase.drawing(.waiting)
    /// Goes up when the reader tries again.
    var attempt = 0
    /// Whether the reader has said it looks wrong.
    var isReported = false

    /// How to ask the server for it.
    enum Source: Equatable {
        case new(RenderRequest)
        case existing(RenderID)
        /// The next variant of an image that's done.
        case variant(of: RenderID)
    }

    enum Phase: Equatable {
        /// The stage it's at. `waiting` from the start, before the server has answered.
        case drawing(RenderStage)
        case done(imageURL: URL)
        case failed(MomentFailure)
    }

    var isDrawing: Bool {
        if case .drawing = phase { true } else { false }
    }

    var isDone: Bool {
        if case .done = phase { true } else { false }
    }
}
