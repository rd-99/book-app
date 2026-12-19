import Core
import DesignSystem
import MockBackend
import SwiftUI

/// The steps while an image is drawn, then the image, and more takes of it in any style.
struct MomentScreen: View {
    @Environment(\.renderService) private var renderService
    @Environment(\.scenePhase) private var scenePhase
    @State private var model: MomentModel

    init(model: MomentModel) {
        _model = State(initialValue: model)
    }

    var body: some View {
        ScrollView {
            VStack(spacing: Spacing.large) {
                TakePager(model: model)
                    .id(model.styleID)
                    // Over what's below while an image is pinched larger.
                    .zIndex(1)
                if let place = model.place {
                    Text(place.label)
                        .font(.bookPosition)
                        .foregroundStyle(.secondary)
                        .multilineTextAlignment(.center)
                        .padding(.horizontal, Spacing.large)
                }
                StyleSwitcher(selection: model.styleID, choose: model.switchStyle)
                    .disabled(!model.canSwitchStyle)
                MomentActions(model: model)
                    .padding(.horizontal, Spacing.large)
            }
            .padding(.vertical, Spacing.large)
        }
        .navigationTitle("Moment")
        .navigationBarTitleDisplayMode(.inline)
        .task(id: connection) {
            if connection.isOpen { await model.follow(with: renderService) }
        }
        .sheet(item: $model.report) { report in
            ReportView(model: report) { reportSent(report) }
        }
        .sensoryFeedback(.success, trigger: model.imagesShown)
        .onChange(of: model.takes) { old, new in announceEnd(of: old.first(where: \.isDrawing), in: new) }
    }

    private func reportSent(_ report: ReportModel) {
        model.reportSent(report)
        AccessibilityNotification.Announcement("Thanks for telling us").post()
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
