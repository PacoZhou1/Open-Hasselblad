import AVFoundation
import CoreMedia
import CoreVideo
import Foundation

// Local files only. No presentation surface or display brightness claim.
for name in CommandLine.arguments.dropFirst() {
    let url = URL(fileURLWithPath: name)
    let asset = AVURLAsset(url: url)
    let tracks = asset.tracks(withMediaType: .video)
    guard tracks.count == 1 else { fatalError("expected one video") }
    let track = tracks[0]
    let f = track.formatDescriptions[0] as! CMFormatDescription
    guard let extensions = CMFormatDescriptionGetExtensions(f) else {exit(1)}
    let meta = extensions as NSDictionary
    let p = meta[kCMFormatDescriptionExtension_ColorPrimaries] as? String ?? ""
    let t = meta[kCMFormatDescriptionExtension_TransferFunction] as? String ?? ""
    let m = meta[kCMFormatDescriptionExtension_YCbCrMatrix] as? String ?? ""
    let isHDR = track.hasMediaCharacteristic(.containsHDRVideo)
    print(url.lastPathComponent, p, t, m, "Apple HDR:", isHDR)
    guard p == kCVImageBufferColorPrimaries_ITU_R_709_2 as String,
          t == kCVImageBufferTransferFunction_ITU_R_709_2 as String,
          m == kCVImageBufferYCbCrMatrix_ITU_R_709_2 as String, !isHDR else {exit(2)}
    let reader = try AVAssetReader(asset: asset)
    let format = kCVPixelFormatType_420YpCbCr10BiPlanarVideoRange
    let out = AVAssetReaderTrackOutput(track: track,
        outputSettings: [kCVPixelBufferPixelFormatTypeKey as String: format])
    out.alwaysCopiesSampleData = false
    guard reader.canAdd(out) else {exit(3)}
    reader.add(out)
    guard reader.startReading() else {exit(4)}
    var i=0
    while let sample = out.copyNextSampleBuffer() {
        let expected = CMTime(value: Int64(i), timescale: 30)
        guard CMTimeCompare(CMSampleBufferGetPresentationTimeStamp(sample),expected)==0,
              let b = CMSampleBufferGetImageBuffer(sample),
              CVPixelBufferGetPixelFormatType(b)==format else {exit(5)}
        let attrib = CVBufferCopyAttachment(b,kCVImageBufferTransferFunctionKey,nil)
        guard (attrib as? String)==t else {exit(6)}
        i+=1
    }
    print(i, "frames, 10-bit, consecutive PTS:", reader.status == .completed)
    guard i == (url.lastPathComponent.contains("Detail") ? 720 : 360), reader.status == .completed else {exit(7)}
}
