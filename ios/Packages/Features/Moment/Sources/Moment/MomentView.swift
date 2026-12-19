import Core
import DesignSystem
import MockBackend
import SwiftUI

/// The Moment screen: the steps while an image is drawn, then the image, and more takes of it.
public struct MomentView: View {
    @Environment(\.renderService) private var renderService
    @Environment(\.scenePhase) private var scenePhase
    @State private var model: MomentModel

    public init(_ subject: MomentSubject) {
        _model = State(initialValue: MomentModel(subject))
    }

    public var body: some View {
        ScrollView {
            VStack(spacing: Spacing.large) {
                TakePager(model: model)
                    // Over what's below while an image is pinched larger.
                    .zIndex(1)
                if let place = model.place {
                    Text(place.label)
                        .font(.bookPosition)
                        .foregroundStyle(.secondary)
                        .multilineTextAlignment(.center)
                        .padding(.horizontal, Spacing.large)
                }
                Button("Regenerate", systemImage: "arrow.clockwise", action: model.regenerate)
                    .buttonStyle(.bordered)
                    .controlSize(.large)
                    .disabled(!model.canRegenerate)
                    .accessibilityHint("Draws this moment again")
                    .padding(.horizontal, Spacing.large)
            }
            .padding(.vertical, Spacing.large)
        }
        .navigationTitle("Moment")
        .navigationBarTitleDisplayMode(.inline)
        .task(id: connection) {
            if connection.isOpen { await model.follow(with: renderService) }
        }
        .sensoryFeedback(.success, trigger: model.imagesShown)
        .onChange(of: model.takes) { old, new in announceEnd(of: old.first(where: \.isDrawing), in: new) }
    }

    /// Open while the app is on screen. Closing it only stops listening, not the drawing.
    private var connection: Connection {
        Connection(isOpen: scenePhase != .background, take: model.drawing?.id, attempt: model.drawing?.attempt)
    }

    private struct Connection: Hashable {
        let isOpen: Bool
        let take: MomentTake.ID?
        let attempt: Int?
    }

    /// Tells VoiceOver how a drawing ended. The steps can be read in the list, so they aren't
    /// announced.
    private func announceEnd(of drawing: MomentTake?, in takes: [MomentTake]) {
        guard let drawing, let take = takes.first(where: { $0.id == drawing.id }) else { return }
        switch take.phase {
        case .drawing: break
        case .done: AccessibilityNotification.Announcement("Your image is ready").post()
        case .failed(let failure): AccessibilityNotification.Announcement(failure.title).post()
        }
    }
}
