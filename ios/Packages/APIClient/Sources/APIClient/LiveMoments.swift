import Core

extension LiveBackend: MomentService {
    public func moments(of bookID: BookID) async throws -> [ServerMoment] {
        try await answer { try await $0.listMoments(path: .init(bookId: bookID.rawValue)).ok.body.json }
            .moments.map(ServerMoment.init)
    }

    public func setFavorite(_ id: ServerMomentID, to isFavorite: Bool) async throws {
        try await update(id, with: .init(favorite: isFavorite))
    }

    public func setShownImage(of id: ServerMomentID, to renderID: RenderID) async throws {
        try await update(id, with: .init(shown: renderID))
    }

    private func update(_ id: ServerMomentID, with change: Components.Schemas.MomentUpdate) async throws {
        _ = try await answer {
            try await $0.updateMoment(path: .init(momentId: id.rawValue), body: .json(change)).ok
        }
    }
}
