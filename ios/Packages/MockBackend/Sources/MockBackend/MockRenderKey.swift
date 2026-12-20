import Core

/// What makes a render the one it is. The server has one image for each, so the mock's ids are made
/// from it: the same request gets the same id, and an id from an earlier launch still means something.
struct MockRenderKey {
    let bookID: BookID
    let seq: Int
    let styleID: StyleID
    let tweak: String?
    var variant: Int

    private static let prefix = "rnd_mock"

    init(_ request: RenderRequest) {
        bookID = request.bookID
        seq = request.seq
        styleID = request.styleID
        tweak = request.tweak?.normalized
        variant = 0
    }

    init(_ render: Render) {
        bookID = render.bookID
        seq = render.seq
        styleID = render.styleID
        tweak = render.tweak
        variant = render.variant
    }

    /// Nil if the mock didn't make this id.
    init?(_ id: RenderID) {
        // The Tweak is last, because it can have the separator in it.
        let parts = id.rawValue.split(separator: "|", maxSplits: 5, omittingEmptySubsequences: false).map(String.init)
        guard parts.count == 6, parts[0] == Self.prefix, let seq = Int(parts[2]), let variant = Int(parts[4])
        else { return nil }
        bookID = BookID(parts[1])
        self.seq = seq
        styleID = StyleID(parts[3])
        self.variant = variant
        tweak = parts[5].isEmpty ? nil : parts[5]
    }

    var id: RenderID {
        RenderID(
            [Self.prefix, bookID.rawValue, "\(seq)", styleID.rawValue, "\(variant)", tweak ?? ""]
                .joined(separator: "|"))
    }

    func render(_ status: RenderStatus) -> Render {
        Render(id: id, bookID: bookID, seq: seq, styleID: styleID, tweak: tweak, variant: variant, status: status)
    }
}
