import CoreGraphics
import Foundation

@main
enum CardCoverTests {
    static func main() {
        let home = CGSize(width: 390, height: 844)
        let card = CGSize(width: 184, height: 158)
        func clip(_ progress: CGFloat, to: CGSize) -> CGSize {
            CGSize(width: home.width + (to.width - home.width) * progress,
                   height: home.height + (to.height - home.height) * progress)
        }
        func opacity(_ progress: CGFloat) -> CGFloat {
            CardCoverBlend.opacity(open: home, current: clip(progress, to: card), target: card)
        }

        precondition(opacity(0) == 0 && opacity(0.05) < 0.08)
        precondition(opacity(0.90) == 1 && opacity(1.04) == 1)
        precondition((0.3...0.8).contains(opacity(0.48)), "The moving video must already contain the cover")
        let forward = (0...100).map { opacity(CGFloat($0) / 100) }
        precondition(zip(forward, forward.dropFirst()).allSatisfy { $0 <= $1 })
        precondition(forward.filter { $0 > 0.1 && $0 < 0.9 }.count >= 20)
        precondition(opacity(0) == 0, "Canceling the drag must restore the video")
        for target in [CGSize(width: 390, height: 210), CGSize(width: 88, height: 84)] {
            let halfway = CardCoverBlend.opacity(open: home, current: clip(0.5, to: target), target: target)
            precondition((0.3...0.8).contains(halfway))
        }
        precondition(CardCoverBlend.opacity(open: home, current: home, target: home) == 0)
        for hero in [CGSize(width: 390, height: 220), CGSize(width: 390, height: 606)] {
            for cover in [CGSize(width: 180, height: 100), CGSize(width: 90, height: 130),
                          CGSize(width: 8, height: 6), CGSize(width: 950, height: 600)] {
                let scale = min(1.5, max(0.05, max(cover.width / hero.width, cover.height / hero.height)))
                let end = CardCoverBlend.imageFrame(hero: hero, cover: cover, alpha: 1)
                precondition(abs(end.midX - hero.width / 2) < 0.0001)
                precondition(abs(end.midY - hero.height / 2) < 0.0001)
                precondition(abs(end.width * scale - cover.width) < 0.0001)
                precondition(abs(end.height * scale - cover.height) < 0.0001)
                for alpha: CGFloat in [0, 0.25, 0.5, 0.75, 1] {
                    let frame = CardCoverBlend.imageFrame(hero: hero, cover: cover, alpha: alpha)
                    precondition(abs(frame.width / frame.height - cover.width / cover.height) < 0.0001)
                }
            }
        }
        print("Card cover blend, reversal and landing geometry passed")
    }
}
