import Core
import DesignSystem
import Fixtures
import SwiftUI

/// An image from the server: a spinner while it loads, then the image, or why it couldn't load with
/// a way to try again. It fills the space it's given, so give it a shape with `aspectRatio`.
public struct LoadedImage: View {
    let url: URL
    let description: String
    let isThumbnail: Bool
    let loaded: () -> Void

    @Environment(\.imageService) private var service
    @Environment(\.displayScale) private var displayScale
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @State private var model = LoadedImageModel()
    @State private var size = CGSize.zero

    /// - Parameters:
    ///   - description: What VoiceOver says the image is.
    ///   - isThumbnail: Whether it's one of many in a list, so it's never loaded at full size.
    ///   - loaded: Called each time an image appears.
    public init(url: URL, description: String, isThumbnail: Bool = false, loaded: @escaping () -> Void = {}) {
        self.url = url
        self.description = description
        self.isThumbnail = isThumbnail
        self.loaded = loaded
    }

    public var body: some View {
        ZStack {
            Rectangle().fill(.fill.quaternary)
            switch model.image {
            case .idle, .loading:
                ProgressView().accessibilityLabel("Loading the image")
            case .loaded(let image):
                Color.clear
                    .overlay { Image(decorative: image, scale: displayScale).resizable().scaledToFill() }
                    .clipped()
                    .accessibilityElement()
                    .accessibilityLabel(description)
                    .accessibilityAddTraits(.isImage)
                    .transition(
                        Motion.transition(.scale(scale: 0.94).combined(with: .opacity), reduceMotion: reduceMotion))
            case .failed(let message):
                ImageFailedView(message: message, tryAgain: model.tryAgain)
            }
        }
        .animation(.gentle, value: model.image.value != nil)
        .onGeometryChange(for: CGSize.self) {
            $0.size
        } action: {
            size = $0
        }
        .task(id: request) { await model.load(request, from: service) }
        .onChange(of: model.image.value != nil) { _, isLoaded in if isLoaded { loaded() } }
    }

    private var request: ImageRequest {
        ImageRequest(
            url: url, filling: size, scale: displayScale, atMost: isThumbnail ? ImageSize.thumbnail : nil,
            attempt: model.attempt)
    }
}

#Preview("Image") {
    LoadedImage(url: Fixtures.sceneURLs[0], description: "A castle").aspectRatio(3 / 4, contentMode: .fit)
}

#Preview("Loading, dark") {
    LoadedImage(url: Fixtures.sceneURLs[0], description: "A castle").aspectRatio(3 / 4, contentMode: .fit)
        .environment(\.imageService, MockImageService())
        .preferredColorScheme(.dark)
}

#Preview("Failed") {
    LoadedImage(url: Fixtures.sceneURLs[0], description: "A castle").aspectRatio(3 / 4, contentMode: .fit)
        .environment(\.imageService, MockImageService(failure: .offline))
}

#Preview("Failed, dark, AX5") {
    LoadedImage(url: Fixtures.sceneURLs[0], description: "A castle").aspectRatio(3 / 4, contentMode: .fit)
        .environment(\.imageService, MockImageService(failure: .offline))
        .preferredColorScheme(.dark)
        .dynamicTypeSize(.accessibility5)
}
