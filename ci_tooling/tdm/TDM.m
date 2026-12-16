#include "device.h"
#include "stream.h"
#import <AVFoundation/AVFoundation.h>
#import <AppKit/AppKit.h>
#import <IOKit/IOKitLib.h>
#import <os/log.h>
#import <sys/sysctl.h>

static AudioDeviceIOProcID pin, pout;
static AudioDeviceID digital, speakers;
static BOOL supported(void) {
    char model[64] = {0};
    size_t size = sizeof(model);
    return getuid() != 0 && sysctlbyname("hw.model", model, &size, NULL, 0) == 0 &&
           strcmp(model, "iMac14,3") == 0 &&
           [NSProcessInfo processInfo].operatingSystemVersion.majorVersion == 15;
}
static BOOL active(void) {
    io_service_t sink = IOServiceGetMatchingService(kIOMainPortDefault,
                                                    IOServiceMatching("AppleThunderboltEDMSink"));
    if (!sink)
        return NO;
    CFTypeRef state =
        IORegistryEntryCreateCFProperty(sink, CFSTR("EDM State"), kCFAllocatorDefault, 0);
    int value = 0;
    if (state && CFGetTypeID(state) == CFNumberGetTypeID())
        CFNumberGetValue(state, kCFNumberIntType, &value);
    if (state)
        CFRelease(state);
    IOObjectRelease(sink);
    return value == 2;
}
static BOOL route(AudioDeviceID d, BOOL in) {
    AudioObjectPropertyAddress a = {
        kAudioDevicePropertyDataSource,
        in ? kAudioObjectPropertyScopeInput : kAudioObjectPropertyScopeOutput, 0};
    UInt32 size = 4, v = 0;
    return AudioObjectGetPropertyData(d, &a, 0, NULL, &size, &v) == 0 &&
           v == (in ? 'spdf' : 'ispk');
}
static void releaseAudio(void) {
    if (pout) {
        AudioDeviceStop(speakers, pout);
        AudioDeviceDestroyIOProcID(speakers, pout);
        pout = NULL;
    }
    if (pin) {
        AudioDeviceStop(digital, pin);
        AudioDeviceDestroyIOProcID(digital, pin);
        pin = NULL;
    }
    memset(ring, 0, sizeof(ring));
    writepos = 0;
    readpos = 0;
    primed = 0;
    phaseOffset = 0;
    gain = 0;
    os_log(OS_LOG_DEFAULT, "TDM released audio, underruns %u overruns %u errors %u",
           (unsigned)under, (unsigned)over, (unsigned)errors);
}
static void startAudio(void) {
    digital = device(1);
    speakers = device(0);
    if (!route(digital, YES) || !route(speakers, NO))
        return;
    AudioStreamBasicDescription fi = format(digital, 1), fo = format(speakers, 0);
    if (fi.mSampleRate != 48000 || (fo.mSampleRate != 44100 && fo.mSampleRate != 48000))
        return;
    nominal = fi.mSampleRate / fo.mSampleRate;
    errors = under = over = rendered = activeSamples = 0;
    CHECK(AudioDeviceCreateIOProcID(digital, input, NULL, &pin));
    CHECK(AudioDeviceCreateIOProcID(speakers, output, NULL, &pout));
    if (!active() || !route(digital, YES) || !route(speakers, NO)) {
        releaseAudio();
        return;
    }
    CHECK(AudioDeviceStart(digital, pin));
    CHECK(AudioDeviceStart(speakers, pout));
    os_log(OS_LOG_DEFAULT, "TDM digital audio started");
}
@interface Receiver : NSObject <NSApplicationDelegate>
@property BOOL suspended;
@property BOOL pending;
@end
@implementation Receiver
- (void)suspend:(NSNotification *)note {
    self.suspended = YES;
    if (pin)
        releaseAudio();
}
- (void)resume:(NSNotification *)note {
    self.suspended = NO;
}
- (void)tick:(NSTimer *)timer {
    if (self.pending || self.suspended)
        return;
    BOOL allowed = [AVCaptureDevice authorizationStatusForMediaType:AVMediaTypeAudio] ==
                   AVAuthorizationStatusAuthorized;
    if (!allowed || !active()) {
        if (pin)
            releaseAudio();
        return;
    }
    if (pin) {
        if (errors || !route(digital, YES) || !route(speakers, NO)) {
            releaseAudio();
            return;
        }
        AudioStreamBasicDescription fi = format(digital, 1), fo = format(speakers, 0);
        if (fi.mSampleRate != 48000 || fabs(fo.mSampleRate * nominal - 48000) > 0.1)
            releaseAudio();
    } else
        startAudio();
}
- (void)applicationDidFinishLaunching:(NSNotification *)notification {
    NSNotificationCenter *center = NSWorkspace.sharedWorkspace.notificationCenter;
    for (NSString *name in
         @[ NSWorkspaceWillSleepNotification, NSWorkspaceSessionDidResignActiveNotification ])
        [center addObserver:self selector:@selector(suspend:) name:name object:nil];
    for (NSString *name in
         @[ NSWorkspaceDidWakeNotification, NSWorkspaceSessionDidBecomeActiveNotification ])
        [center addObserver:self selector:@selector(resume:) name:name object:nil];
    os_log(OS_LOG_DEFAULT, "TDM audio permission status %ld", (long)[AVCaptureDevice authorizationStatusForMediaType:AVMediaTypeAudio]);
    if ([AVCaptureDevice authorizationStatusForMediaType:AVMediaTypeAudio] ==
        AVAuthorizationStatusNotDetermined) {
        self.pending = YES;
        [AVCaptureDevice requestAccessForMediaType:AVMediaTypeAudio
                                 completionHandler:^(BOOL granted) {
                                   dispatch_async(dispatch_get_main_queue(), ^{
                                     self.pending = NO; os_log(OS_LOG_DEFAULT, "TDM digital input allowed %d", granted);
                                   });
                                 }];
    }
    [NSTimer scheduledTimerWithTimeInterval:0.5
                                     target:self
                                   selector:@selector(tick:)
                                   userInfo:nil
                                    repeats:YES];
}
- (void)applicationWillTerminate:(NSNotification *)note {
    if (pin)
        releaseAudio();
}
@end
int main(int argc, const char **argv) {
    @autoreleasepool {
        if (!supported())
            return 2;
        if (argc == 2 && !strcmp(argv[1], "--check")) {
            printf("TDM active=%d digital=%d speakers=%d permission=%ld\n", active(),
                   route(device(1), YES), route(device(0), NO),
                   (long)[AVCaptureDevice authorizationStatusForMediaType:AVMediaTypeAudio]);
            return 0;
        }
        NSString *identifier = NSBundle.mainBundle.bundleIdentifier;
        if (!identifier || [NSRunningApplication runningApplicationsWithBundleIdentifier:identifier].count > 1)
            return 1;
        NSApplication *app = NSApplication.sharedApplication;
        __attribute__((objc_precise_lifetime)) Receiver *receiver = [Receiver new];
        app.delegate = receiver;
        [app run];
        (void)receiver;
    }
    return 0;
}
