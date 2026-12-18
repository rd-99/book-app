import Testing
@testable import Core

struct LoadableTests {
    @Test func loadedHasItsValue() {
        #expect(Loadable.loaded(3).value == 3)
    }

    @Test(arguments: [Loadable<Int>.idle, .loading, .failed("You're offline.")])
    func otherStatesHaveNoValue(state: Loadable<Int>) {
        #expect(state.value == nil)
    }
}
