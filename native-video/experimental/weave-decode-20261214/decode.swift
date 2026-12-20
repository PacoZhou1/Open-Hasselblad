// Export precisely the third original frame from the local MOV prefix.
import Foundation
import AVFoundation
import ImageIO
import UniformTypeIdentifiers
let source = AVURLAsset(url: URL(fileURLWithPath: CommandLine.arguments[1]))
let decoder = AVAssetImageGenerator(asset: source)
decoder.appliesPreferredTrackTransform = false
decoder.maximumSize = .zero
decoder.requestedTimeToleranceBefore = .zero
decoder.requestedTimeToleranceAfter = .zero
var actual = CMTime.zero
let target = CMTime(value: 2, timescale: 30)
let image = try decoder.copyCGImage(at: target, actualTime: &actual)
guard actual == target, image.width == 3888, image.height == 2912 else {
    throw NSError(domain: "X2V.FrameMismatch", code: 1)
}
let url = URL(fileURLWithPath: CommandLine.arguments[2])
guard let dest = CGImageDestinationCreateWithURL(url as CFURL, UTType.png.identifier as CFString, 1, nil) else {
    throw NSError(domain: "X2V.Destination", code: 2)
}
CGImageDestinationAddImage(dest, image, nil)
guard CGImageDestinationFinalize(dest) else { throw NSError(domain:"X2V.Encode",code:3) }
print("Apple decode: frame 3, \(image.width) × \(image.height), \(actual.seconds)s")
