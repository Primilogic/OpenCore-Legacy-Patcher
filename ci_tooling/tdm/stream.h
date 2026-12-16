#include <CoreAudio/CoreAudio.h>
#include <math.h>
#include <stdatomic.h>
#include <string.h>

// One producer and one consumer. Unsigned counters wrap modulo 2^32.
#define SIZE 16384u
#define MASK (SIZE - 1)
static _Atomic unsigned rendered;
static _Atomic unsigned writepos, readpos, activeSamples, errors, under, over;
static float ring[SIZE][2];
static double phaseOffset, nominal;
static double gain;
static int primed;
static int valid(const AudioBufferList *b) {
    return b && b->mNumberBuffers == 1 && b->mBuffers[0].mNumberChannels == 2 &&
           b->mBuffers[0].mData && !(b->mBuffers[0].mDataByteSize % 8);
}
#define PARAMS                                                                                     \
    AudioObjectID dev, const AudioTimeStamp *t, const AudioBufferList *in,                         \
        const AudioTimeStamp *it, AudioBufferList *out, const AudioTimeStamp *ot, void *data
#define IGNORE                                                                                     \
    (void)dev;                                                                                     \
    (void)t;                                                                                       \
    (void)it;                                                                                      \
    (void)ot;                                                                                      \
    (void)data
static OSStatus input(PARAMS) {
    IGNORE;
    (void)out;
    if (!valid(in)) {
        atomic_fetch_add(&errors, 1);
        return 0;
    }
    unsigned n = in->mBuffers[0].mDataByteSize / 8;
    const float *p = in->mBuffers[0].mData;
    unsigned w = writepos, r = readpos, count = 0;
    for (unsigned i = 0; i < n; i++) {
        float l = p[2 * i], h = p[2 * i + 1];
        if (!isfinite(l) || !isfinite(h) || fabsf(l) > 1.5f || fabsf(h) > 1.5f) {
            atomic_fetch_add(&errors, 1);
            return 0;
        }

        if (w - r < SIZE) {
            ring[w & MASK][0] = l;
            ring[w & MASK][1] = h;
            w++;
            count++;
        }
    }
    if (count < n)
        atomic_fetch_add(&over, 1);
    writepos = w;
    atomic_fetch_add(&activeSamples, n);
    return 0;
}
static OSStatus output(PARAMS) {
    IGNORE;
    (void)in;
    if (!valid(out)) {
        if (out)
            for (unsigned j = 0; j < out->mNumberBuffers; j++) {
                if (out->mBuffers[j].mData)
                    memset(out->mBuffers[j].mData, 0, out->mBuffers[j].mDataByteSize);
            }
        atomic_fetch_add(&errors, 1);
        return 0;
    }
    unsigned n = out->mBuffers[0].mDataByteSize / 8;
    float *p = out->mBuffers[0].mData;
    memset(p, 0, n * 8);
    unsigned r = readpos, w = writepos;
    if (!primed) {
        if (w - r < 3072)
            return 0;
        primed = 1;
    }
    double adjust = ((double)(w - r) - 3072) * 0.000002;
    double step = nominal * (1 + fmax(-.003, fmin(.003, adjust)));
    for (unsigned i = 0; i < n; i++) {
        if (w - r < 3) {
            primed = 0;
            atomic_fetch_add(&under, 1);
            break;
        }
        if (gain < 1.0)
            gain = fmin(1.0, gain + 1.0 / (3.0 * 48000));
        for (unsigned j = 0; j < 2; j++) {
            float a = ring[r & MASK][j], b = ring[(r + 1) & MASK][j];
            p[2 * i + j] = fmax(-1.0, fmin(1.0, gain * (a + (b - a) * phaseOffset)));
        }
        phaseOffset += step;
        unsigned k = (unsigned)phaseOffset;
        r += k;
        phaseOffset -= k;
    }
    atomic_fetch_add(&rendered, n);
    readpos = r;
    return 0;
}
