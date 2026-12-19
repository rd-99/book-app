import Capture
import Core
import Foundation
import Observation

/// The Capture screen's state: what the scanner sees, the page being looked up, and what it found.
@Observable final class CaptureFlowModel {
    let bookID: BookID
    let camera = PageCamera()
    /// Nil until the reader has been asked.
    private(set) var cameraAccess: CameraAccess?
    private(set) var phase: Phase
    /// The page being read and looked up right now. The view runs `run(_:)` in a task with its id,
    /// so cancelling it, or leaving the screen, stops the work.
    private(set) var submission: Submission?
    /// Goes up with each page captured, for the haptic.
    private(set) var pagesCaptured = 0
    var sheet: CaptureSheet?

    /// What the scanner saw when the page last moved. The view runs `captureWhenSteady()` in a task
    /// with this id, so moving the page starts the wait again.
    private(set) var pageInView: ScannedText?
    /// The page captured last. It isn't captured by itself again until it has moved.
    private var capturedPage: ScannedText?
    /// What to send again when the reader tries again after a failure.
    private var unsent: Submission.Source?

    enum Phase {
        case scanning
        /// There's a page in view; it's captured once it's still.
        case textDetected
        /// A page was captured, and is being looked up or shown in the Confirm sheet. The picture
        /// is nil until the camera has taken it.
        case captured(PageImage?)
        case failed(CaptureFailure)
    }

    init(bookID: BookID, phase: Phase = .scanning) {
        self.bookID = bookID
        self.phase = phase
    }

    func requestCamera(from service: any CameraService) async {
        cameraAccess = await service.requestAccess()
    }

    // MARK: Scanning

    /// How long a page has to be still before it's captured.
    static let steadyTime = Duration.milliseconds(500)

    var isScanning: Bool {
        guard sheet == nil else { return false }
        return switch phase {
        case .scanning, .textDetected: true
        case .captured, .failed: false
        }
    }

    /// Whether the page in view is the one just captured, so only the shutter captures it again.
    var isWaitingForShutter: Bool {
        guard let pageInView, let capturedPage else { return false }
        return pageInView.isSteady(since: capturedPage)
    }

    /// Whether the camera is running: while scanning, and on until the photo has been taken.
    var isCameraOn: Bool {
        if case .captured(nil) = phase, case .camera? = submission?.source { return true }
        return isScanning
    }

    func scannerSaw(_ text: ScannedText) {
        guard isScanning else { return }
        guard text.isPage else {
            phase = .scanning
            pageInView = nil
            capturedPage = nil
            return
        }
        phase = .textDetected
        if let pageInView, text.isSteady(since: pageInView) { return }
        pageInView = text
        if !isWaitingForShutter { capturedPage = nil }
    }

    func captureWhenSteady() async {
        guard pageInView != nil, !isWaitingForShutter else { return }
        do { try await Task.sleep(for: Self.steadyTime) } catch { return }
        capture()
    }

    /// Takes the photo now: the page has been still, or the reader pressed the shutter.
    func capture() {
        guard isScanning else { return }
        capturedPage = pageInView
        submit(.camera)
    }

    // MARK: Looking up the page

    /// A page to read and look up.
    struct Submission: Identifiable {
        enum Source {
            case camera
            /// Already read, so only the lookup is left.
            case read(PageText, PageImage)
        }

        let id = UUID()
        let source: Source
    }

    private func submit(_ source: Submission.Source) {
        switch source {
        case .camera: phase = .captured(nil)
        case .read(_, let image): phase = .captured(image)
        }
        unsent = nil
        submission = Submission(source: source)
    }

    /// Reads the submitted page, if there is one, and finds it in the book.
    func run(reading capture: any CaptureService, locating locate: any LocateService) async {
        guard let submission else { return }
        do {
            let page = try await read(submission.source, with: capture)
            unsent = .read(page.text, page.image)
            let result = try await locate.locate(page.text.query, in: bookID)
            try Task.checkCancellation()
            unsent = nil
            sheet = .confirm(Located(result: result))
        } catch is CancellationError {
            return  // Whoever cancelled it has moved on.
        } catch {
            phase = .failed(CaptureFailure(error))
        }
        self.submission = nil
    }

    private func read(
        _ source: Submission.Source, with capture: any CaptureService
    ) async throws -> (text: PageText, image: PageImage) {
        switch source {
        case .read(let text, let image):
            return (text, image)
        case .camera:
            let image = try await camera.takePhoto()
            try Task.checkCancellation()
            phase = .captured(image)
            pagesCaptured += 1
            return (try await capture.readPage(in: image), image)
        }
    }

    /// After a failure: sends a page that was read once more, or goes back to the scanner.
    func tryAgain() {
        if let unsent { submit(unsent) } else { scanAgain() }
    }

    /// Back to the scanner, dropping whatever was captured.
    func scanAgain() {
        submission = nil
        unsent = nil
        pageInView = nil
        phase = .scanning
    }

    // MARK: Test pages

    #if DEBUG
        /// Puts a picture where the camera would be, held still, so it's captured like a real page.
        func inject(_ file: URL) async {
            guard let page = try? await PageImage.decode(Data(contentsOf: file)) else { return }
            scanAgain()
            capturedPage = nil
            camera.testPage = page
            scannerSaw(ScannedText(wordCount: 150, frame: CGRect(x: 0, y: 0, width: 300, height: 400)))
        }
    #endif
}

/// What's shown over the scanner.
enum CaptureSheet: Identifiable {
    case confirm(Located)

    var id: UUID {
        switch self {
        case .confirm(let located): located.id
        }
    }
}

/// The answer to one lookup.
struct Located: Identifiable {
    let id = UUID()
    let result: LocateResult
}

/// Why a page couldn't be read or looked up, for the reader.
struct CaptureFailure: Equatable {
    let title: String
    let message: String
    let systemImage: String

    init(_ error: any Error) {
        switch error {
        case ServiceError.offline:
            title = "You're Offline"
            message = "Finding your place needs a connection. Your page is kept until you try again."
            systemImage = "wifi.slash"
        case CaptureError.noCamera:
            title = "Camera Not Available"
            message = error.localizedDescription
            systemImage = "camera"
        case is CaptureError:
            title = "Couldn't Read the Page"
            message = error.localizedDescription
            systemImage = "text.viewfinder"
        default:
            title = "Couldn't Find Your Place"
            message = error.localizedDescription
            systemImage = "exclamationmark.triangle"
        }
    }
}
