import Core
import MockBackend
import Store
import SwiftUI

/// The timeline with some Moments in it, or none.
private struct MomentsPreview: View {
    var count = 9
    @State private var store: SwiftDataStore?

    var body: some View {
        NavigationStack {
            if let store { MomentsView(bookID: MockMoments.bookID).store(store) }
        }
        .task {
            let store = SwiftDataStore.inMemory()
            for moment in MockMoments.make(count) { try? await store.save(moment.render, at: moment.place) }
            if let first = MockMoments.make(1).first {
                let id = MomentID(bookID: MockMoments.bookID, seq: first.place.seq)
                try? await store.apply(.favorite(id, true))
            }
            self.store = store
        }
    }
}

#Preview("Moments") {
    MomentsPreview()
}

#Preview("Moments, dark") {
    MomentsPreview().preferredColorScheme(.dark)
}

#Preview("Moments, AX5") {
    MomentsPreview().dynamicTypeSize(.accessibility5)
}

#Preview("Empty") {
    MomentsPreview(count: 0)
}

#Preview("Empty, dark") {
    MomentsPreview(count: 0).preferredColorScheme(.dark)
}
