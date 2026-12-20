import Capture
import Core
import DesignSystem
import Fixtures
import MockBackend
import PhotosUI
import SwiftUI

/// The Capture screen: a live scanner that takes the page by itself once it's still, then shows
/// where in the book it is for the reader to confirm.
public struct CaptureFlowView: View {
    @Environment(\.colorScheme) private var colorScheme
    @Environment(\.catalogService) private var catalogService
    @Environment(\.cameraService) private var cameraService
    @Environment(\.captureService) private var captureService
    @Environment(\.locateService) private var locateService
    @Environment(\.isOnline) private var isOnline
    @State private var model: CaptureFlowModel
    @State private var screenshot: PhotosPickerItem?

    private let openMoment: (Place) -> Void

    /// - Parameter openMoment: Shows the moment at a place the reader has confirmed.
    public init(bookID: BookID, openMoment: @escaping (Place) -> Void) {
        self.init(model: CaptureFlowModel(bookID: bookID), openMoment: openMoment)
    }

    /// Starts from a model that's already doing something, for previews.
    init(model: CaptureFlowModel, openMoment: @escaping (Place) -> Void = { _ in }) {
        self.openMoment = openMoment
        _model = State(initialValue: model)
    }

    public var body: some View {
        content
            .safeAreaInset(edge: .bottom) {
                OtherWaysIn(
                    useScreenshot: { model.isPickingScreenshot = true }, typeInstead: model.typeInstead
                )
                .disabled(model.submission != nil || !isOnline)
                .environment(\.colorScheme, showsCamera ? .dark : colorScheme)
            }
            .navigationTitle("Capture")
            .navigationBarTitleDisplayMode(.inline)
            // Once it's on screen: when the app opens here, a bar that's dark from the start leaves the
            // clock black on black.
            .toolbarColorScheme(showsCamera && model.isOnScreen ? .dark : nil, for: .navigationBar)
            .toolbar {
                #if DEBUG
                    ToolbarItem(placement: .primaryAction) {
                        TestPageMenu { page in await model.inject(page) }.disabled(!isOnline)
                    }
                #endif
            }
            .onChange(of: isOnline, initial: true) { _, isOnline in model.isOnline = isOnline }
            .onAppear { model.isOnScreen = true }
            .onDisappear { model.isOnScreen = false }
            .task { await model.requestCamera(from: cameraService) }
            .task { await model.loadTitle(from: catalogService) }
            .task(id: model.pageInView) { await model.captureWhenSteady() }
            .task(id: model.submission?.id) { await model.run(reading: captureService, locating: locateService) }
            .sensoryFeedback(.success, trigger: model.pagesCaptured)
            .photosPicker(isPresented: $model.isPickingScreenshot, selection: $screenshot, matching: .screenshots)
            .onChange(of: screenshot) { _, picked in
                guard let picked else { return }
                screenshot = nil  // So the same one can be picked again.
                model.use(picked)
            }
            .sheet(item: $model.sheet, onDismiss: model.scanAgain) { sheet in
                switch sheet {
                case .typeInstead(let typing): TypeInsteadView(model: typing, showPlace: model.showPlace)
                case .confirm(let confirming):
                    ConfirmView(model: confirming) { place in
                        model.sheet = nil
                        openMoment(place)
                    } scanAgain: {
                        model.sheet = nil
                    } typeInstead: {
                        model.typeInstead()
                    }
                }
            }
    }

    private var showsCamera: Bool {
        if case .failed = model.phase { return false }
        return isOnline && model.cameraAccess != .denied
    }

    @ViewBuilder private var content: some View {
        if !isOnline {
            CaptureOfflineView()
        } else if case .failed(let failure) = model.phase {
            CaptureFailedView(failure: failure, tryAgain: model.tryAgain)
        } else if model.cameraAccess == .denied {
            CameraDeniedView()
        } else {
            CaptureCameraView(model: model)
        }
    }
}

#if DEBUG
    /// Picks a picture to use in place of the camera, which the Simulator doesn't have.
    private struct TestPageMenu: View {
        let inject: (URL) async -> Void

        var body: some View {
            Menu("Inject test page", systemImage: "ladybug") {
                ForEach(Fixtures.testPages) { page in
                    Button(page.name) { Task { await inject(page.imageURL) } }
                }
            }
            .accessibilityIdentifier("inject-test-page")
        }
    }
#endif
