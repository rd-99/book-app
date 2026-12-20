import Core
import DesignSystem
import MockBackend
import Store
import SwiftUI

/// The sheet for describing a style of the reader's own.
struct NewStyleSheet: View {
    @Bindable var model: NewStyleModel

    @Environment(\.styleService) private var styleService
    @Environment(\.localStore) private var store
    @Environment(\.dismiss) private var dismiss
    @FocusState private var focus: Field?

    private enum Field { case name, description }

    var body: some View {
        NavigationStack {
            Form {
                Section("Name") {
                    TextField("Charcoal sketch", text: $model.name)
                        .submitLabel(.next)
                        .focused($focus, equals: .name)
                        .onSubmit { focus = .description }
                        .accessibilityLabel("Name")
                }
                Section {
                    TextField(
                        "Smudged charcoal on rough paper, deep shadows, no color", text: $model.description,
                        axis: .vertical
                    )
                    .lineLimit(4...10)
                    .focused($focus, equals: .description)
                    .accessibilityLabel("Description")
                } header: {
                    Text("How It Looks")
                } footer: {
                    if let problem = model.problem {
                        Label("The style wasn't saved. \(problem)", systemImage: "exclamationmark.circle.fill")
                            .foregroundStyle(.red)
                    } else {
                        Text(model.advice ?? "Materials, colors, light and mood all help.")
                    }
                }
            }
            .disabled(model.submission != nil)
            .navigationTitle("New Style")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Cancel", systemImage: "xmark") { dismiss() }
                }
                ToolbarItem(placement: .confirmationAction) {
                    if model.submission != nil {
                        ProgressView().accessibilityLabel("Saving the style")
                    } else {
                        Button("Save", action: model.submit).disabled(model.draft == nil)
                    }
                }
            }
        }
        .defaultFocus($focus, .name)
        // Swiping it away by accident would lose what's been written.
        .interactiveDismissDisabled(!model.description.isEmpty)
        .task(id: model.submission?.id) {
            if await model.save(to: styleService, cachedIn: store) { dismiss() }
        }
        .onChange(of: model.problem) { _, problem in
            if let problem { AccessibilityNotification.Announcement(problem).post() }
        }
    }
}

#Preview("New style") {
    NewStyleSheet(model: NewStyleModel()).store(.inMemory())
}

#Preview("New style, dark") {
    NewStyleSheet(model: NewStyleModel()).store(.inMemory()).preferredColorScheme(.dark)
}

#Preview("New style, AX5") {
    NewStyleSheet(model: NewStyleModel()).store(.inMemory()).dynamicTypeSize(.accessibility5)
}
