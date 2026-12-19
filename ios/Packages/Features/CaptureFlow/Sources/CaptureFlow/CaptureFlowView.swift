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
    @Environment(\.cameraService) private var cameraService
    @Environment(\.captureService) private var captureService
    @Environment(\.locateService) private var locateService
    @State private var model: CaptureFlowModel
    @State private var screenshot: PhotosPickerItem?

    public init(bookID: BookID) { self.init(model: CaptureFlowModel(bookID: bookID)) }

    /// Starts from a model that's already doing something, for previews.
    init(model: CaptureFlowModel) {
        _model = State(initialValue: model)
    }

    public var body: some View {
        content
            .safeAreaInset(edge: .bottom) {
                OtherWaysIn(
                    useScreenshot: { model.isPickingScreenshot = true }, typeInstead: model.typeInstead
                )
                .disabled(model.submission != nil)
                .environment(\.colorScheme, showsCamera ? .dark : colorScheme)
            }
            .navigationTitle("Capture")
            .navigationBarTitleDisplayMode(.inline)
            .toolbarColorScheme(showsCamera ? .dark : nil, for: .navigationBar)
            .toolbar {
                #if DEBUG
                    ToolbarItem(placement: .primaryAction) { TestPageMenu { page in await model.inject(page) } }
                #endif
            }
            .task { await model.requestCamera(from: cameraService) }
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
                case .confirm: ConfirmPlaceholder()
                }
            }
    }

    private var showsCamera: Bool {
        if case .failed = model.phase { return false }
        return model.cameraAccess != .denied
    }

    @ViewBuilder private var content: some View {
        if case .failed(let failure) = model.phase {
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
        }
    }
#endif

/// Stands in for the Confirm sheet until it's built.
private struct ConfirmPlaceholder: View {
    var body: some View {
        ContentUnavailableView(
            "Page Found", systemImage: "text.page.badge.magnifyingglass",
            description: Text("The Confirm sheet isn't built yet."))
    }
}
