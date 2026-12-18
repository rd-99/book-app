import SwiftUI
import Testing

@testable import DesignSystem

struct TokenTests {
    @Test func spacingGrowsStepByStep() {
        #expect(Spacing.scale == Spacing.scale.sorted())
        #expect(Set(Spacing.scale).count == Spacing.scale.count)
    }

    @Test func tapTargetsMeetTheGuidelines() {
        #expect(Spacing.minimumTapTarget >= 44)
    }

    @Test(arguments: Motion.allCases)
    func motionIsAFadeUnderReduceMotion(motion: Motion) {
        #expect(motion.animation(reduceMotion: true) == Motion.reducedAnimation)
        #expect(motion.animation(reduceMotion: false) != Motion.reducedAnimation)
    }
}
