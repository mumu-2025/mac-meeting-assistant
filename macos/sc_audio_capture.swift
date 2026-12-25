import AVFoundation
import CoreGraphics
import CoreMedia
import Foundation
import ScreenCaptureKit

// macOS 13+ ScreenCaptureKit system audio capture helper.
// Outputs raw 16-bit signed little-endian PCM to stdout (default: 16 kHz, mono).
// Self-echo exclusion is enabled natively via excludesCurrentProcessAudio = true.

private func writeStderr(_ message: String) {
    if let data = (message + "\n").data(using: .utf8) {
        FileHandle.standardError.write(data)
    }
}

private func writeStdout(_ message: String) {
    if let data = (message + "\n").data(using: .utf8) {
        FileHandle.standardOutput.write(data)
    }
}

private struct Options {
    var checkPermission: Bool = false
    var sampleRate: Int = 16000
    var channels: Int = 1
}

private func parseArgs() -> Options {
    var opts = Options()
    let args = Array(CommandLine.arguments.dropFirst())
    var i = 0
    while i < args.count {
        let arg = args[i]
        switch arg {
        case "--check-permission":
            opts.checkPermission = true
        case "--rate":
            if i + 1 < args.count, let v = Int(args[i + 1]), v >= 8000, v <= 48000 {
                opts.sampleRate = v
                i += 1
            }
        case "--channels":
            if i + 1 < args.count, let v = Int(args[i + 1]), v == 1 || v == 2 {
                opts.channels = v
                i += 1
            }
        default:
            break
        }
        i += 1
    }
    return opts
}

@available(macOS 13.0, *)
private func runPermissionCheck() -> Never {
    if !CGPreflightScreenCaptureAccess() {
        writeStderr("PERMISSION_DENIED: 未获得「录屏与系统录音」权限。请在「系统设置 → 隐私与安全性 → 录屏与系统录音」中勾选当前终端（Terminal）或 Python，完成后重启程序。")
        exit(1)
    }
    let sem = DispatchSemaphore(value: 0)
    var ok = false
    var errMsg = ""
    SCShareableContent.excludingDesktopWindows(false, onScreenWindowsOnly: false) { content, error in
        if let error = error {
            errMsg = error.localizedDescription
            ok = false
        } else if let content = content, !content.displays.isEmpty {
            ok = true
        } else {
            errMsg = "未检测到可用显示器"
            ok = false
        }
        sem.signal()
    }
    let waitResult = sem.wait(timeout: .now() + 8.0)
    if waitResult == .timedOut {
        writeStderr("PERMISSION_DENIED: 查询屏幕与系统音频权限超时。请检查「系统设置 → 隐私与安全性 → 录屏与系统录音」。")
        exit(1)
    }
    if ok {
        writeStdout("OK")
        exit(0)
    }
    writeStderr("PERMISSION_DENIED: \(errMsg)。请在「系统设置 → 隐私与安全性 → 录屏与系统录音」中授权当前终端或 Python。")
    exit(1)
}

@available(macOS 13.0, *)
private final class AudioCaptureRunner: NSObject, SCStreamOutput, SCStreamDelegate {
    private let targetRate: Int
    private let targetChannels: Int
    private let audioQueue = DispatchQueue(label: "com.aming.sc_audio_capture", qos: .userInteractive)
    private var stream: SCStream?
    private var stopping = false
    private let stdoutHandle = FileHandle.standardOutput

    init(targetRate: Int, targetChannels: Int) {
        self.targetRate = targetRate
        self.targetChannels = targetChannels
        super.init()
    }

    func start() {
        if !CGPreflightScreenCaptureAccess() {
            writeStderr("PERMISSION_DENIED: 未获得「录屏与系统录音」权限。请在「系统设置 → 隐私与安全性 → 录屏与系统录音」中勾选当前终端（Terminal）或 Python，完成后重启程序。")
            exit(1)
        }

        SCShareableContent.excludingDesktopWindows(false, onScreenWindowsOnly: false) { [weak self] content, error in
            guard let self = self else { return }
            if let error = error {
                writeStderr("PERMISSION_DENIED: 无法获取系统音频采集上下文：\(error.localizedDescription)。请检查「系统设置 → 隐私与安全性 → 录屏与系统录音」。")
                exit(1)
            }
            guard let display = content?.displays.first else {
                writeStderr("CAPTURE_ERROR: 未找到可用显示器，无法初始化 ScreenCaptureKit 系统录音。")
                exit(2)
            }

            let filter = SCContentFilter(display: display, excludingWindows: [])
            let config = SCStreamConfiguration()
            // Minimal video footprint: only audio is consumed.
            config.width = 2
            config.height = 2
            config.minimumFrameInterval = CMTime(value: 1, timescale: 1)
            config.queueDepth = 3
            config.capturesAudio = true
            config.excludesCurrentProcessAudio = true
            config.sampleRate = self.targetRate
            config.channelCount = self.targetChannels

            let stream = SCStream(filter: filter, configuration: config, delegate: self)
            self.stream = stream
            do {
                try stream.addStreamOutput(self, type: .audio, sampleHandlerQueue: self.audioQueue)
            } catch {
                writeStderr("CAPTURE_ERROR: 添加音频输出失败：\(error.localizedDescription)")
                exit(2)
            }

            stream.startCapture { startError in
                if let startError = startError {
                    let msg = startError.localizedDescription
                    if msg.lowercased().contains("declined") || msg.lowercased().contains("permission") || msg.lowercased().contains("denied") {
                        writeStderr("PERMISSION_DENIED: \(msg)")
                        exit(1)
                    }
                    writeStderr("CAPTURE_ERROR: 启动系统录音失败：\(msg)")
                    exit(2)
                }
            }
        }
    }

    func stop() {
        if stopping {
            return
        }
        stopping = true
        guard let stream = stream else {
            exit(0)
        }
        stream.stopCapture { _ in
            exit(0)
        }
        DispatchQueue.global().asyncAfter(deadline: .now() + 1.5) {
            exit(0)
        }
    }

    func stream(_ stream: SCStream, didStopWithError error: Error) {
        if stopping {
            return
        }
        let msg = error.localizedDescription
        let low = msg.lowercased()
        if low.contains("declined") || low.contains("permission") || low.contains("denied") {
            writeStderr("PERMISSION_DENIED: \(msg)")
            exit(1)
        }
        writeStderr("CAPTURE_ERROR: 系统音频流中断：\(msg)")
        exit(2)
    }

    func stream(_ stream: SCStream, didOutputSampleBuffer sampleBuffer: CMSampleBuffer, of type: SCStreamOutputType) {
        guard type == .audio, !stopping else { return }
        guard CMSampleBufferDataIsReady(sampleBuffer) else { return }
        guard let fmtDesc = CMSampleBufferGetFormatDescription(sampleBuffer),
              let asbdPtr = CMAudioFormatDescriptionGetStreamBasicDescription(fmtDesc) else {
            return
        }
        let asbd = asbdPtr.pointee
        let frameCount = CMSampleBufferGetNumSamples(sampleBuffer)
        if frameCount <= 0 { return }

        var blockBuffer: CMBlockBuffer?
        var neededSize: Int = 0
        let sizeStatus = CMSampleBufferGetAudioBufferListWithRetainedBlockBuffer(
            sampleBuffer,
            bufferListSizeNeededOut: &neededSize,
            bufferListOut: nil,
            bufferListSize: 0,
            blockBufferAllocator: nil,
            blockBufferMemoryAllocator: nil,
            flags: 0,
            blockBufferOut: nil
        )
        guard sizeStatus == noErr || neededSize > 0 else { return }
        let allocSize = max(neededSize, MemoryLayout<AudioBufferList>.size)
        let rawList = UnsafeMutableRawPointer.allocate(
            byteCount: allocSize,
            alignment: MemoryLayout<AudioBufferList>.alignment
        )
        defer { rawList.deallocate() }
        let ablPtr = rawList.bindMemory(to: AudioBufferList.self, capacity: 1)

        let status = CMSampleBufferGetAudioBufferListWithRetainedBlockBuffer(
            sampleBuffer,
            bufferListSizeNeededOut: nil,
            bufferListOut: ablPtr,
            bufferListSize: allocSize,
            blockBufferAllocator: nil,
            blockBufferMemoryAllocator: nil,
            flags: kCMSampleBufferFlag_AudioBufferList_Assure16ByteAlignment,
            blockBufferOut: &blockBuffer
        )
        guard status == noErr else { return }

        let srcRate = asbd.mSampleRate > 0 ? asbd.mSampleRate : Double(targetRate)
        let isFloat = (asbd.mFormatFlags & kAudioFormatFlagIsFloat) != 0
        let isSignedInt = (asbd.mFormatFlags & kAudioFormatFlagIsSignedInteger) != 0
        let isNonInterleaved = (asbd.mFormatFlags & kAudioFormatFlagIsNonInterleaved) != 0
        let bits = Int(asbd.mBitsPerChannel)
        let srcChannels = max(1, Int(asbd.mChannelsPerFrame))

        let buffers = UnsafeMutableAudioBufferListPointer(ablPtr)
        if buffers.isEmpty { return }

        var mono = [Float](repeating: 0, count: frameCount)
        if isFloat && bits == 32 {
            if isNonInterleaved {
                let bCount = max(1, buffers.count)
                for bIdx in 0..<bCount {
                    guard let mData = buffers[bIdx].mData else { continue }
                    let samples = mData.assumingMemoryBound(to: Float.self)
                    let limit = min(frameCount, Int(buffers[bIdx].mDataByteSize) / MemoryLayout<Float>.size)
                    for i in 0..<limit {
                        mono[i] += samples[i]
                    }
                }
                let inv = 1.0 / Float(bCount)
                for i in 0..<frameCount { mono[i] *= inv }
            } else if let mData = buffers[0].mData {
                let samples = mData.assumingMemoryBound(to: Float.self)
                let total = Int(buffers[0].mDataByteSize) / MemoryLayout<Float>.size
                let inv = 1.0 / Float(srcChannels)
                for i in 0..<frameCount {
                    var sum: Float = 0
                    for c in 0..<srcChannels {
                        let idx = i * srcChannels + c
                        if idx < total { sum += samples[idx] }
                    }
                    mono[i] = sum * inv
                }
            }
        } else if isSignedInt && bits == 16 {
            let scale: Float = 1.0 / 32768.0
            if isNonInterleaved {
                let bCount = max(1, buffers.count)
                for bIdx in 0..<bCount {
                    guard let mData = buffers[bIdx].mData else { continue }
                    let samples = mData.assumingMemoryBound(to: Int16.self)
                    let limit = min(frameCount, Int(buffers[bIdx].mDataByteSize) / MemoryLayout<Int16>.size)
                    for i in 0..<limit {
                        mono[i] += Float(samples[i]) * scale
                    }
                }
                let inv = 1.0 / Float(bCount)
                for i in 0..<frameCount { mono[i] *= inv }
            } else if let mData = buffers[0].mData {
                let samples = mData.assumingMemoryBound(to: Int16.self)
                let total = Int(buffers[0].mDataByteSize) / MemoryLayout<Int16>.size
                let inv = 1.0 / Float(srcChannels)
                for i in 0..<frameCount {
                    var sum: Float = 0
                    for c in 0..<srcChannels {
                        let idx = i * srcChannels + c
                        if idx < total { sum += Float(samples[idx]) * scale }
                    }
                    mono[i] = sum * inv
                }
            }
        } else {
            return
        }

        let resampled: [Float]
        if abs(srcRate - Double(targetRate)) < 1.0 {
            resampled = mono
        } else {
            let outLen = max(1, Int((Double(frameCount) * Double(targetRate) / srcRate).rounded()))
            var out = [Float](repeating: 0, count: outLen)
            let ratio = Double(max(1, frameCount - 1)) / Double(max(1, outLen - 1))
            for i in 0..<outLen {
                let pos = Double(i) * ratio
                let idx0 = Int(pos)
                let idx1 = min(frameCount - 1, idx0 + 1)
                let frac = Float(pos - Double(idx0))
                out[i] = mono[idx0] * (1.0 - frac) + mono[idx1] * frac
            }
            resampled = out
        }

        var pcm16 = [Int16](repeating: 0, count: resampled.count * targetChannels)
        for i in 0..<resampled.count {
            let clamped = max(-1.0, min(1.0, resampled[i]))
            let s = Int16((clamped * 32767.0).rounded()).littleEndian
            if targetChannels == 1 {
                pcm16[i] = s
            } else {
                pcm16[i * 2] = s
                pcm16[i * 2 + 1] = s
            }
        }

        let data = pcm16.withUnsafeBufferPointer { buf in
            Data(buffer: buf)
        }
        if !data.isEmpty {
            do {
                try stdoutHandle.write(contentsOf: data)
            } catch {
                // Broken pipe when parent closes stdout: exit gracefully.
                stop()
            }
        }
    }
}

let opts = parseArgs()

if #available(macOS 13.0, *) {
    if opts.checkPermission {
        runPermissionCheck()
    }
    let runner = AudioCaptureRunner(targetRate: opts.sampleRate, targetChannels: opts.channels)
    signal(SIGINT, SIG_IGN)
    signal(SIGTERM, SIG_IGN)
    let sigInt = DispatchSource.makeSignalSource(signal: SIGINT, queue: .main)
    sigInt.setEventHandler { runner.stop() }
    sigInt.resume()
    let sigTerm = DispatchSource.makeSignalSource(signal: SIGTERM, queue: .main)
    sigTerm.setEventHandler { runner.stop() }
    sigTerm.resume()

    runner.start()
    dispatchMain()
} else {
    writeStderr("UNSUPPORTED_OS: 免驱系统内录需要 macOS 13.0 (Ventura) 或更高版本。")
    exit(3)
}
