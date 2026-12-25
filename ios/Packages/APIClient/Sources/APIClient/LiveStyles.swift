import Core

extension LiveBackend: StyleService {
    public func customStyles() async throws -> [ArtStyle] {
        try await answer { try await $0.listStyles().ok.body.json }
            .styles.map(ArtStyle.init).filter { !$0.isBuiltIn }
    }

    public func create(_ draft: StyleDraft) async throws -> ArtStyle {
        ArtStyle(try await answer { try await $0.createStyle(body: .json(.init(draft))).created.body.json })
    }
}
