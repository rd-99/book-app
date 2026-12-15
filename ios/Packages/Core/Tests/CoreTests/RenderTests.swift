import Foundation
import Testing
@testable import Core

struct RenderStatusTests {
    @Test(arguments: [RenderStatus.queued, .running])
    func waitingStatusesAreNotFinal(status: RenderStatus) {
        #expect(status.isFinal == false)
    }

    @Test(arguments: [RenderStatus.done(imageURL: URL(filePath: "/image.webp")), .failed])
    func doneAndFailedAreFinal(status: RenderStatus) {
        #expect(status.isFinal)
    }
}
