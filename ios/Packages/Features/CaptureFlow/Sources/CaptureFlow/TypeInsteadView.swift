import Core
import DesignSystem
import Fixtures
import MockBackend
import SwiftUI

/// The sheet for saying where you are without a picture.
struct TypeInsteadView: View {
    @Bindable var model: TypeInsteadModel
    let showPlace: (LocateResult) -> Void

    @Environment(\.catalogService) private var catalog
    @Environment(\.locateService) private var locate
    @Environment(\.dismiss) private var dismiss
    @State private var attempts = 0

    var body: some View {
        NavigationStack {
            content
                .navigationTitle("Where Are You?")
                .navigationBarTitleDisplayMode(.inline)
                .toolbar {
                    ToolbarItem(placement: .cancellationAction) {
                        Button("Cancel", systemImage: "xmark") { dismiss() }
                    }
                    ToolbarItem(placement: .confirmationAction) {
                        if model.search != nil {
                            ProgressView().accessibilityLabel("Finding your place")
                        } else {
                            Button("Find", action: model.find).disabled(model.query == nil)
                        }
                    }
                }
        }
        .task(id: attempts) { await model.load(from: catalog) }
        .task(id: model.search?.id) {
            if let result = await model.runSearch(with: locate) { showPlace(result) }
        }
        .onChange(of: model.problem) { _, problem in
            if let problem { AccessibilityNotification.Announcement(problem).post() }
        }
    }

    @ViewBuilder private var content: some View {
        switch model.book {
        case .idle, .loading:
            ProgressView().frame(maxWidth: .infinity, maxHeight: .infinity)
        case .failed(let message):
            LoadFailedView(message: message) { attempts += 1 }
        case .loaded(let book):
            TypeInsteadForm(model: model, book: book)
                .disabled(model.search != nil)
        }
    }
}

private struct TypeInsteadForm: View {
    @Bindable var model: TypeInsteadModel
    let book: BookDetails

    /// The field with the keyboard up, if any.
    @FocusState private var focus: TypeInsteadModel.Method?

    var body: some View {
        Form {
            Section {
                Picker("Find your place by", selection: $model.method) {
                    ForEach(TypeInsteadModel.methods(for: book), id: \.self) { Text($0.title).tag($0) }
                }
                .pickerStyle(.segmented)
                .listRowInsets(EdgeInsets())
                .listRowBackground(Color.clear)
            }
            Section {
                fields
            } footer: {
                VStack(alignment: .leading, spacing: Spacing.small) {
                    if let problem = model.problem {
                        Label(problem, systemImage: "exclamationmark.circle.fill")
                            .foregroundStyle(.red)
                    }
                    if let hint { Text(hint) }
                }
            }
        }
        .onSubmit(model.find)
        // `defaultFocus` is only read when the sheet opens, before the book has loaded.
        .onAppear { focus = model.method }
        .onChange(of: model.method) { _, method in focus = method }
        // The form is disabled during a lookup, which puts the keyboard away.
        .onChange(of: model.search?.id) { _, search in
            if search == nil, model.problem != nil { focus = model.method }
        }
    }

    @ViewBuilder private var fields: some View {
        switch model.method {
        case .page:
            TextField("Page number", text: $model.page)
                // Not the number pad: front matter is numbered i, ii, iii.
                .keyboardType(.numbersAndPunctuation)
                .textInputAutocapitalization(.never)
                .autocorrectionDisabled()
                .submitLabel(.search)
                .focused($focus, equals: .page)
        case .chapter:
            Picker("Chapter", selection: $model.chapter) {
                Text("Choose").tag(ChapterID?.none)
                ForEach(book.chapters) { Text($0.displayTitle).tag(ChapterID?.some($0.id)) }
            }
            .pickerStyle(.navigationLink)
            Picker("How far into it", selection: $model.point) {
                ForEach(ChapterPoint.allCases, id: \.self) { Text($0.title).tag($0) }
            }
            .pickerStyle(.segmented)
        case .phrase:
            TextField("Words from the page", text: $model.phrase, axis: .vertical)
                .lineLimit(3...8)
                .autocorrectionDisabled()
                .submitLabel(.search)
                .focused($focus, equals: .phrase)
        }
    }

    private var hint: LocalizedStringKey? {
        switch model.method {
        case .page:
            return book.summary.pageEdition.map { "\($0)." }
        case .chapter:
            return "How far you are into it, roughly."
        case .phrase:
            guard let missing = model.missingWords, !model.phrase.isEmpty else {
                return "Type at least \(Phrase.minimumWords) words in a row, from the last thing you read."
            }
            return missing == 1 ? "1 more word to go." : "\(missing) more words to go."
        }
    }
}

extension TypeInsteadModel.Method {
    fileprivate var title: LocalizedStringKey {
        switch self {
        case .page: "Page"
        case .chapter: "Chapter"
        case .phrase: "Phrase"
        }
    }
}

extension ChapterPoint {
    fileprivate var title: LocalizedStringKey {
        switch self {
        case .start: "Start"
        case .middle: "Middle"
        case .end: "End"
        }
    }
}

#Preview("Page number") {
    TypeInsteadView(model: TypeInsteadModel(bookID: Fixtures.dracula.id)) { _ in }
        .mockBackend(MockBackend(configuration: .instant))
}

#Preview("No page numbers, dark") {
    TypeInsteadView(model: TypeInsteadModel(bookID: Fixtures.prideAndPrejudice.id)) { _ in }
        .mockBackend(MockBackend(configuration: .instant))
        .preferredColorScheme(.dark)
}

#Preview("AX5") {
    TypeInsteadView(model: TypeInsteadModel(bookID: Fixtures.prideAndPrejudice.id)) { _ in }
        .mockBackend(MockBackend(configuration: .instant))
        .dynamicTypeSize(.accessibility5)
}

#Preview("Loading") {
    TypeInsteadView(model: TypeInsteadModel(bookID: Fixtures.dracula.id)) { _ in }
        .mockBackend(MockBackend(configuration: MockConfiguration(latency: .seconds(600))))
}

#Preview("Offline") {
    TypeInsteadView(model: TypeInsteadModel(bookID: Fixtures.dracula.id)) { _ in }
        .mockBackend(MockBackend(configuration: MockConfiguration(latency: .zero, failure: .init(.details, .offline))))
}
