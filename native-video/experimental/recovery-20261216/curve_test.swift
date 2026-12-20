import Foundation
import Metal

guard let gpu = MTLCreateSystemDefaultDevice(), let queue = gpu.makeCommandQueue() else {
    fatalError("No Metal device")
}
let n = 65538
func gpuCurve(_ path:String, values:[Float]) throws -> [Float] {
    let src = try String(contentsOfFile:path, encoding:.utf8)
    let opts = MTLCompileOptions()
    if #available(macOS 15.0, *) {opts.mathMode = .safe}
    let lib = try gpu.makeLibrary(source:src, options:opts)
    let state = try gpu.makeComputePipelineState(function: lib.makeFunction(name:"test_curve")!)
    let size = values.count * MemoryLayout<Float>.stride
    let a = gpu.makeBuffer(bytes:values,length:size,options:.storageModeShared)!
    let b = gpu.makeBuffer(length:size,options:.storageModeShared)!
    let cmd = queue.makeCommandBuffer()!
    let enc = cmd.makeComputeCommandEncoder()!
    enc.setComputePipelineState(state)
    enc.setBuffer(a,offset:0,index:0)
    enc.setBuffer(b,offset:0,index:1)
    enc.dispatchThreads(MTLSize(width:values.count / 3,height:1,depth:1),
       threadsPerThreadgroup: MTLSize(width:state.threadExecutionWidth,height:1,depth:1))
    enc.endEncoding()
    cmd.commit(); cmd.waitUntilCompleted()
    precondition(cmd.status == .completed)
    return Array(UnsafeBufferPointer(start:b.contents().assumingMemoryBound(to: Float.self),count:values.count))
}
let args = CommandLine.arguments
let sample = try Data(contentsOf:URL(fileURLWithPath:args[3]))
let input = sample.withUnsafeBytes {Array($0.bindMemory(to:Float.self))}
precondition(input.count == n)
let y = try gpuCurve(args[1],values:input)
let back = try gpuCurve(args[2],values:y)
try (y + back).withUnsafeBytes { try Data($0).write(to:URL(fileURLWithPath:args[4])) }
print("Executed",n,"values on",gpu.name)
