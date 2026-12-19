import Core
import DesignSystem
import MockBackend
import SwiftUI

/// The Moment screen: the steps while an image is drawn, then the image.
public struct MomentView: View {
    @Environment(\.renderService) private var renderService
    @Environment(\.scenePhase) private var scenePhase
    @State private var model: MomentModel
    /// Goes up with each image that appears, for the haptic.
    @State private var imagesShown = 0

    public init(_ subject: MomentSubject) {
        _model = State(initialValue: MomentModel(subject))
    }

    public var body: some View {
        ScrollView {
            VStack(spacing: Spacing.large) {
                MomentCanvas(phase: model.phase, place: model.place, tryAgain: model.tryAgain) { imagesShown += 1 }
                    // Over the caption while it's pinched larger.
                    .zIndex(1)
                if let place = model.place {
                    Text(place.label)
                        .font(.bookPosition)
                        .foregroundStyle(.secondary)
                        .multilineTextAlignment(.center)
                }
            }
            .padding(Spacing.large)
        }
        .navigationTitle("Moment")
        .navigationBarTitleDisplayMode(.inline)
        .task(id: connection) {
            if connection.isOpen { await model.follow(with: renderService) }
        }
        .sensoryFeedback(.success, trigger: imagesShown)
        .onChange(of: model.phase) { _, phase in announce(phase) }
    }

    /// Open while the app is on screen. Closing it only stops listening, not the drawing.
    private var connection: Connection {
        Connection(isOpen: scenePhase != .background, attempt: model.attempt)
    }

    private struct Connection: Hashable {
        let isOpen: Bool
        let attempt: Int
    }

    /// Tells VoiceOver how it ended. The steps can be read in the list, so they aren't announced.
    private func announce(_ phase: MomentModel.Phase) {
        switch phase {
        case .drawing: break
        case .done: AccessibilityNotification.Announcement("Your image is ready").post()
        case .failed(let failure): AccessibilityNotification.Announcement(failure.title).post()
        }
    }
}
