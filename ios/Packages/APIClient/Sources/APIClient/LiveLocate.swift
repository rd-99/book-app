import Core

extension LiveBackend: LocateService {
    public func locate(_ query: LocateQuery, in bookID: BookID) async throws -> LocateResult {
        let request = Components.Schemas.LocateRequest(query)
        return LocateResult(
            try await answer(textField: query.textField) {
                try await $0.locatePosition(path: .init(bookId: bookID.rawValue), body: .json(request)).ok.body.json
            })
    }
}

extension LocateQuery {
    /// What the reader gave that's sent as `text`, so a refusal is shown next to it.
    fileprivate var textField: InputField? {
        switch self {
        case .photo: .photo
        case .phrase: .phrase
        case .page: .page
        case .chapter: nil
        }
    }
}
