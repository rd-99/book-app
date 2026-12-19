/// Reads the same page off every picture, for previews and tests.
public struct MockCaptureService: CaptureService {
    public var result: Result<PageText, CaptureError>
    public var latency: Duration

    public init(result: Result<PageText, CaptureError> = .success(.sample), latency: Duration = .zero) {
        self.result = result
        self.latency = latency
    }

    public func readPage(in image: PageImage) async throws -> PageText {
        try await Task.sleep(for: latency)
        return try result.get()
    }
}

extension PageText {
    public static let sample = PageText(
        text: """
            I am longing to be with you, and by the sea, where we can talk together
            freely and build our castles in the air.
            """
    )
}
