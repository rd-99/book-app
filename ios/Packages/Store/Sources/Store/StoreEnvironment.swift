import SwiftData
import SwiftUI

extension EnvironmentValues {
    /// Nothing injected means an empty one that's gone when the app closes.
    @Entry public var localStore: any LocalStore = SwiftDataStore.shared
}

extension SwiftDataStore {
    /// The one previews share when nothing else is injected.
    public static let shared = SwiftDataStore.inMemory()
}

extension View {
    /// Uses one store for what screens write and for what their `@Query`s read.
    public func store(_ store: SwiftDataStore) -> some View {
        environment(\.localStore, store).modelContainer(store.modelContainer)
    }
}
