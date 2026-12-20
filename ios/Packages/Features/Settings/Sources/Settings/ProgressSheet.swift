import Core
import DesignSystem
import MockBackend
import Store
import SwiftData
import SwiftUI

/// The sheet for changing where the reader is: a chapter, the place of one of their Moments, or the
/// beginning.
struct ProgressSheet: View {
    @Bindable var model: ProgressModel
    let book: LibraryBook

    @Query private var moments: [SavedMoment]
    @Environment(\.catalogService) private var catalog
    @Environment(\.locateService) private var locate
    @Environment(\.localStore) private var store
    @Environment(\.dismiss) private var dismiss
    @Environment(\.isOnline) private var isOnline
    @State private var attempts = 0

    private struct Attempt: Hashable {
        let count: Int
        let isOnline: Bool
    }

    init(model: ProgressModel, book: LibraryBook) {
        self.model = model
        self.book = book
        let id = book.id.rawValue
        _moments = Query(filter: #Predicate { $0.bookID == id }, sort: \.seq)
    }

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    chapter
                } header: {
                    Text("Chapter")
                } footer: {
                    if let problem = model.problem {
                        Label("Your place wasn't saved. \(problem)", systemImage: "exclamationmark.circle.fill")
                            .foregroundStyle(.red)
                    }
                }
                if !moments.isEmpty {
                    Section("Where You Have Moments") {
                        ForEach(moments) { moment in
                            PlaceRow(title: moment.label, isCurrent: moment.seq == book.furthestSeq) {
                                model.choose(.place(moment.place))
                            }
                        }
                    }
                }
                Section {
                    PlaceRow(title: "Not Started", isCurrent: !book.isStarted) { model.choose(.notStarted) }
                } footer: {
                    Text("Going back keeps all your Moments.")
                }
            }
            .disabled(model.submission != nil)
            .navigationTitle("Your Place")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Cancel", systemImage: "xmark") { dismiss() }
                }
                ToolbarItem(placement: .confirmationAction) {
                    if model.submission != nil {
                        ProgressView().accessibilityLabel("Saving your place")
                    } else {
                        Button("Save", action: model.chooseChapter).disabled(model.chapter == nil)
                    }
                }
            }
        }
        // Again when the connection comes back.
        .task(id: Attempt(count: attempts, isOnline: isOnline)) { await model.load(from: catalog) }
        .task(id: model.submission?.id) {
            if await model.save(with: locate, in: store) { dismiss() }
        }
        .onChange(of: model.problem) { _, problem in
            if let problem { AccessibilityNotification.Announcement(problem).post() }
        }
    }

    @ViewBuilder private var chapter: some View {
        switch model.book {
        case .idle, .loading:
            ProgressView().frame(maxWidth: .infinity).accessibilityLabel("Loading the chapters")
        case .failed(let message):
            Text(message).foregroundStyle(.secondary)
            Button("Try Again") { attempts += 1 }
        case .loaded(let book):
            Picker("Chapter", selection: $model.chapter) {
                Text("Choose").tag(ChapterID?.none)
                ForEach(book.chapters) { Text($0.displayTitle).tag(ChapterID?.some($0.id)) }
            }
            .pickerStyle(.navigationLink)
            Picker("How far into it", selection: $model.point) {
                ForEach(ChapterPoint.allCases, id: \.self) { Text($0.title).tag($0) }
            }
            .pickerStyle(.segmented)
        }
    }
}

/// A place to go to. The one the reader is at has a checkmark.
private struct PlaceRow: View {
    let title: String
    let isCurrent: Bool
    let choose: () -> Void

    var body: some View {
        Button(action: choose) {
            HStack {
                Text(title).frame(maxWidth: .infinity, alignment: .leading)
                if isCurrent { Image(systemName: "checkmark").foregroundStyle(.tint) }
            }
            .contentShape(.rect)
        }
        .foregroundStyle(Color.primary)
        .accessibilityAddTraits(isCurrent ? .isSelected : [])
    }
}
