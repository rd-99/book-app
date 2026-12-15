/// The state of something a screen loads.
public enum Loadable<Value> {
    case idle
    case loading
    case loaded(Value)
    /// The message to show the reader.
    case failed(String)

    /// The loaded value, if there is one.
    public var value: Value? {
        if case .loaded(let value) = self { value } else { nil }
    }
}

extension Loadable: Sendable where Value: Sendable {}
extension Loadable: Equatable where Value: Equatable {}
