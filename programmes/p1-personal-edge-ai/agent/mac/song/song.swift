// The sound of the music that plays on this Mac, so Cauta's ears can take it out of the microphone and hear you over it.
// Only browsers and players, never the calling apps. Nothing is stored or sent: it goes straight to jetson/ears.py, which
// starts this program while music plays and ends it afterwards. Build it with mac/song/build.sh.

import AVFoundation
import CoreAudio

let players = ["com.google.Chrome", "com.brave.Browser", "com.spotify.client", "com.apple.Music", "org.videolan.vlc", "com.apple.QuickTimePlayerX", "com.apple.Virtualization"]

// macOS asks "which app wants this?". Without this step the answer would be the program that started us.
func becomeOwnApp() {
    guard getenv("CAUTA_SONG") == nil, let path = Bundle.main.executablePath,
          let found = dlsym(UnsafeMutableRawPointer(bitPattern: -2), "responsibility_spawnattrs_setdisclaim") else { return }
    typealias Disclaim = @convention(c) (UnsafeMutablePointer<posix_spawnattr_t?>, Int32) -> Int32
    var how: posix_spawnattr_t?
    posix_spawnattr_init(&how)
    posix_spawnattr_setflags(&how, Int16(POSIX_SPAWN_SETEXEC))
    _ = unsafeBitCast(found, to: Disclaim.self)(&how, 1)
    setenv("CAUTA_SONG", "1", 1)
    var words: [UnsafeMutablePointer<CChar>?] = [strdup(path), nil], id: pid_t = 0
    posix_spawn(&id, path, nil, &how, &words, environ) // replaces this program; it returns only if that failed
}

func place(_ what: AudioObjectPropertySelector) -> AudioObjectPropertyAddress {
    AudioObjectPropertyAddress(mSelector: what, mScope: kAudioObjectPropertyScopeGlobal, mElement: kAudioObjectPropertyElementMain)
}
func text(_ object: AudioObjectID, _ what: AudioObjectPropertySelector) -> String {
    var at = place(what), size = UInt32(MemoryLayout<CFString?>.size), found: Unmanaged<CFString>?
    guard AudioObjectGetPropertyData(object, &at, 0, nil, &size, &found) == noErr else { return "" }
    return found?.takeRetainedValue() as String? ?? ""
}
func playing() -> [AudioObjectID] {
    var at = place(kAudioHardwarePropertyProcessObjectList), size: UInt32 = 0
    AudioObjectGetPropertyDataSize(AudioObjectID(kAudioObjectSystemObject), &at, 0, nil, &size)
    var all = [AudioObjectID](repeating: 0, count: Int(size) / MemoryLayout<AudioObjectID>.size)
    guard AudioObjectGetPropertyData(AudioObjectID(kAudioObjectSystemObject), &at, 0, nil, &size, &all) == noErr else { return [] }
    return all.filter { one in players.contains { text(one, kAudioProcessPropertyBundleID).hasPrefix($0) } }.sorted()
}
func output() -> AudioDeviceID {
    var at = place(kAudioHardwarePropertyDefaultOutputDevice), size = UInt32(MemoryLayout<AudioDeviceID>.size), found: AudioDeviceID = 0
    AudioObjectGetPropertyData(AudioObjectID(kAudioObjectSystemObject), &at, 0, nil, &size, &found)
    return found
}
func leave(_ why: String) -> Never { FileHandle.standardError.write(Data((why + "\n").utf8)); exit(1) }

becomeOwnApp()
let who = playing(), speaker = output()
if who.isEmpty { leave("Nothing plays") }

let wish = CATapDescription(monoMixdownOfProcesses: who)
wish.isPrivate = true
wish.muteBehavior = .unmuted
var tap = AudioObjectID(kAudioObjectUnknown)
guard AudioHardwareCreateProcessTap(wish, &tap) == noErr else { leave("macOS does not give the sound") }

var at = place(kAudioTapPropertyFormat), size = UInt32(MemoryLayout<AudioStreamBasicDescription>.size), kind = AudioStreamBasicDescription()
guard AudioObjectGetPropertyData(tap, &at, 0, nil, &size, &kind) == noErr, let from = AVAudioFormat(streamDescription: &kind),
      let to = AVAudioFormat(commonFormat: .pcmFormatInt16, sampleRate: 16000, channels: 1, interleaved: true),
      let smaller = AVAudioConverter(from: from, to: to) else { leave("An unknown kind of sound") }

let clock = text(speaker, kAudioDevicePropertyDeviceUID)
let both: [String: Any] = [
    kAudioAggregateDeviceNameKey: "Cauta Song", kAudioAggregateDeviceUIDKey: UUID().uuidString, kAudioAggregateDeviceIsPrivateKey: true,
    kAudioAggregateDeviceMainSubDeviceKey: clock, kAudioAggregateDeviceTapAutoStartKey: true,
    kAudioAggregateDeviceSubDeviceListKey: [[kAudioSubDeviceUIDKey: clock]],
    kAudioAggregateDeviceTapListKey: [[kAudioSubTapUIDKey: wish.uuid.uuidString, kAudioSubTapDriftCompensationKey: true]],
]
var device = AudioObjectID(kAudioObjectUnknown), work: AudioDeviceIOProcID?
guard AudioHardwareCreateAggregateDevice(both as CFDictionary, &device) == noErr else { leave("No device for the sound") }

let queue = DispatchQueue(label: "song")
let started = AudioDeviceCreateIOProcIDWithBlock(&work, device, queue) { _, sound, _, _, _ in
    guard let piece = AVAudioPCMBuffer(pcmFormat: from, bufferListNoCopy: sound), piece.frameLength > 0,
          let small = AVAudioPCMBuffer(pcmFormat: to, frameCapacity: 4096) else { return }
    var given = false
    smaller.convert(to: small, error: nil) { _, state in
        state.pointee = given ? .noDataNow : .haveData
        defer { given = true }
        return given ? nil : piece
    }
    if small.frameLength > 0, let first = small.int16ChannelData { // standard output is a pipe to the ears; when they end, so does this
        if fwrite(first[0], 2, Int(small.frameLength), stdout) == 0 || fflush(stdout) != 0 { exit(0) }
    }
}
guard started == noErr, AudioDeviceStart(device, work) == noErr else { leave("The sound does not start") }

// Another player or another speaker: end here, the ears start it again.
let parent = getppid()
while playing() == who, output() == speaker, getppid() == parent { Thread.sleep(forTimeInterval: 1) }
AudioDeviceStop(device, work)
AudioHardwareDestroyAggregateDevice(device)
AudioHardwareDestroyProcessTap(tap)
