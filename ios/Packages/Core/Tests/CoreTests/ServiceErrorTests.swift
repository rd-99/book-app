import Testing
@testable import Core

struct ServiceErrorTests {
    @Test func invalidInputShowsItsOwnMessage() {
        let error: any Error = ServiceError.invalidInput(field: .page, message: "That page isn't in this book.")
        #expect(error.localizedDescription == "That page isn't in this book.")
    }

    /// Without `LocalizedError`, Swift's default is "The operation couldn't be completed. (…)".
    @Test(arguments: [ServiceError.offline, .notFound, .server, .unexpected])
    func everyErrorHasAReaderFacingMessage(error: ServiceError) throws {
        let message = try #require(error.errorDescription)
        #expect((error as any Error).localizedDescription == message)
        #expect(message.contains("ServiceError") == false)
    }
}
