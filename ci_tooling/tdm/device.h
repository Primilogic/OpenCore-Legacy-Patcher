#include <CoreAudio/CoreAudio.h>
#include <CoreFoundation/CoreFoundation.h>
#include <math.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
static void check(OSStatus r, const char *step) {
    if (r) {
        fprintf(stderr, "%s error %d (%.4s)\n", step, r,
                (char *)&(UInt32){CFSwapInt32HostToBig(r)});
        exit(2);
    }
}
#define CHECK(x) check((x), #x)
static AudioDeviceID device(int in) {
    CFStringRef uid =
        in ? CFSTR("AppleHDAEngineInput:1B,0,1,1:2") : CFSTR("AppleHDAEngineOutput:1B,0,1,2:0");
    AudioDeviceID dev = 0;
    UInt32 size = sizeof(dev);
    AudioObjectPropertyAddress a = {kAudioHardwarePropertyTranslateUIDToDevice,
                                    kAudioObjectPropertyScopeGlobal, 0};
    CHECK(AudioObjectGetPropertyData(kAudioObjectSystemObject, &a, sizeof(uid), &uid, &size, &dev));
    if (!dev)
        exit(3);
    CFStringRef actual = NULL;
    size = sizeof(actual);
    a.mSelector = kAudioDevicePropertyDeviceUID;
    CHECK(AudioObjectGetPropertyData(dev, &a, 0, NULL, &size, &actual));
    if (!actual || !CFEqual(uid, actual))
        exit(3);
    CFRelease(actual);
    return dev;
}
static AudioStreamBasicDescription format(AudioDeviceID id, int in) {
    AudioObjectPropertyAddress a = {
        kAudioDevicePropertyStreams,
        in ? kAudioObjectPropertyScopeInput : kAudioObjectPropertyScopeOutput, 0};
    AudioStreamID streams[8] = {0};
    UInt32 sz = sizeof(streams);
    CHECK(AudioObjectGetPropertyData(id, &a, 0, NULL, &sz, streams));
    if (sz != sizeof(AudioStreamID)) {
        fprintf(stderr, "Unexpected stream count\n");
        exit(4);
    }
    AudioStreamBasicDescription fmt = {0};
    a.mScope = kAudioObjectPropertyScopeGlobal;
    a.mSelector = kAudioStreamPropertyVirtualFormat;
    sz = sizeof(fmt);
    CHECK(AudioObjectGetPropertyData(streams[0], &a, 0, NULL, &sz, &fmt));
    if (fmt.mFormatID != kAudioFormatLinearPCM || !(fmt.mFormatFlags & kAudioFormatFlagIsFloat) ||
        fmt.mBitsPerChannel != 32 || fmt.mChannelsPerFrame != 2 || fmt.mBytesPerFrame != 8)
        exit(4);
    return fmt;
}
