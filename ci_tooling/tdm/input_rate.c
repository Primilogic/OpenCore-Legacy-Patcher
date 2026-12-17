// Read by default. The only writable property is the digital input's nominal rate.
#include "device.h"
#include <sys/sysctl.h>

static int fail(const char *reason) {
    fprintf(stderr, "%s\n", reason);
    return 1;
}

static int supported(void) {
    char model[64] = {0}, kernel[64] = {0};
    size_t m = sizeof(model), k = sizeof(kernel);
    return getuid() != 0 && geteuid() != 0 &&
        !sysctlbyname("hw.model", model, &m, NULL, 0) && !strcmp(model, "iMac14,3") &&
        !sysctlbyname("kern.osrelease", kernel, &k, NULL, 0) && !strncmp(kernel, "24.", 3);
}

static int digital(AudioDeviceID dev) {
    AudioObjectPropertyAddress a = {kAudioDevicePropertyDataSource,
                                    kAudioObjectPropertyScopeInput, 0};
    UInt32 code = 0, size = sizeof(code);
    CHECK(AudioObjectGetPropertyData(dev, &a, 0, NULL, &size, &code));
    return code == 'spdf';
}

static Float64 rate(AudioDeviceID dev, AudioObjectPropertyAddress a) {
    Float64 hz = 0;
    UInt32 size = sizeof(hz);
    CHECK(AudioObjectGetPropertyData(dev, &a, 0, NULL, &size, &hz));
    return hz;
}

int main(int argc, char **argv) {
    if (!supported())
        return fail("Requires a signed-in user on iMac14,3 running Sequoia.");
    AudioDeviceID dev = device(1);
    if (!digital(dev))
        return fail("The expected digital audio input is unavailable.");
    AudioObjectPropertyAddress a = {kAudioDevicePropertyNominalSampleRate,
                                    kAudioObjectPropertyScopeGlobal, 0};
    Float64 before = rate(dev, a);
    if (format(dev, 1).mSampleRate != before)
        return fail("The stream and device rates differ. Check again once the format settles.");
    if (argc == 1) {
        printf("%.17g\n", before);
        return 0;
    }
    Float64 target;
    if (argc == 2 && !strcmp(argv[1], "--restore-48") && before == 44100)
        target = 48000;
    else if (argc == 2 && !strcmp(argv[1], "--undo-44") && before == 48000)
        target = 44100;
    else
        return fail("Unexpected rate or command. No change made.");

    Boolean writable = false;
    CHECK(AudioObjectIsPropertySettable(dev, &a, &writable));
    if (!writable || device(1) != dev || !digital(dev) || rate(dev, a) != before)
        return fail("Digital input changed or is read-only. No change made.");
    CHECK(AudioObjectSetPropertyData(dev, &a, 0, NULL, sizeof(target), &target));
    for (int attempt = 0; attempt < 40; ++attempt) {
        usleep(100000);
        if (digital(dev) && rate(dev, a) == target && format(dev, 1).mSampleRate == target) {
            printf("%.0f\n", target);
            return 0;
        }
    }
    return fail("Could not verify the new input rate. Check the digital input again.");
}
