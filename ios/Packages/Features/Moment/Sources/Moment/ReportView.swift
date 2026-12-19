import Core
import DesignSystem
import Fixtures
import MockBackend
import SwiftUI

/// The sheet that asks what's wrong with an image. Choosing a reason sends it.
struct ReportView: View {
    let model: ReportModel
    /// The report arrived.
    let sent: () -> Void

    @Environment(\.dismiss) private var dismiss
    @Environment(\.dynamicTypeSize) private var typeSize
    @Environment(\.reportService) private var reportService

    var body: some View {
        NavigationStack {
            List {
                Section {
                    ForEach(ReportReason.allCases, id: \.self) { reason in
                        ReasonRow(reason: reason, isSending: model.submission?.reason == reason) {
                            model.choose(reason)
                        }
                    }
                    .disabled(model.submission != nil)
                } footer: {
                    if let problem = model.problem {
                        Label("Your report wasn't sent. \(problem)", systemImage: "exclamationmark.circle.fill")
                            .font(.footnote)
                            .foregroundStyle(.red)
                    }
                }
            }
            .navigationTitle("What Looks Wrong?")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Close", systemImage: "xmark") { dismiss() }
                }
            }
        }
        // Half the screen shows too little of the largest text.
        .presentationDetents(typeSize.isAccessibilitySize ? [.large] : [.medium, .large])
        .task(id: model.submission?.id) {
            if await model.send(to: reportService) { sent() }
        }
        .onChange(of: model.problem) { _, problem in
            if let problem { AccessibilityNotification.Announcement(problem).post() }
        }
    }
}

/// A reason to choose.
private struct ReasonRow: View {
    let reason: ReportReason
    let isSending: Bool
    let choose: () -> Void

    var body: some View {
        Button(action: choose) {
            HStack(spacing: Spacing.medium) {
                Label(reason.title, systemImage: reason.systemImage)
                    .foregroundStyle(Color.primary)
                    .frame(maxWidth: .infinity, alignment: .leading)
                if isSending { ProgressView() }
            }
        }
        .accessibilityLabel(isSending ? "Sending, \(reason.title)" : reason.title)
    }
}

extension ReportReason {
    fileprivate var title: String {
        switch self {
        case .wrongMoment: "It's the wrong moment"
        case .characterLooksWrong: "A character looks wrong"
        case .spoiler: "It's a spoiler"
        case .somethingElse: "Something else"
        }
    }

    fileprivate var systemImage: String {
        switch self {
        case .wrongMoment: "book.pages"
        case .characterLooksWrong: "person.crop.circle.badge.questionmark"
        case .spoiler: "eye.slash"
        case .somethingElse: "ellipsis.circle"
        }
    }
}

/// The sheet over an empty screen.
private struct ReportPreview: View {
    var configuration = MockConfiguration.instant

    var body: some View {
        Color.clear.sheet(isPresented: .constant(true)) {
            ReportView(model: ReportModel(Fixtures.doneRender.id, takeID: 0)) {}
        }
        .mockBackend(MockBackend(configuration: configuration))
    }
}

#Preview("Reasons") {
    ReportPreview()
}

#Preview("Reasons, dark") {
    ReportPreview().preferredColorScheme(.dark)
}

#Preview("Reasons, AX5") {
    ReportPreview().dynamicTypeSize(.accessibility5)
}

#Preview("Sending fails on choosing one") {
    ReportPreview(configuration: MockConfiguration(latency: .zero, failure: .init(.report, .offline)))
}
