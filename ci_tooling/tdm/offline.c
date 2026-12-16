#include "stream.h"
#include <stdio.h>
int main(void) {
    float in[1024], out[1024];
    AudioBufferList src = {1, {{2, sizeof(in), in}}}, dst = {1, {{2, sizeof(out), out}}};
    nominal = 48000. / 44100.;
    unsigned long sent = 0, received = 0, crossings = 0;
    double last = 0;
    while (received < 44100 * 60) {
        while (sent * 44100 <= received * 48000) {
            for (int i = 0; i < 512; i++) {
                in[2 * i] = .1 * sin(2 * M_PI * 440 * (sent + i) / 48000.);
                in[2 * i + 1] = -in[2 * i];
            }
            input(0, NULL, &src, NULL, NULL, NULL, NULL);
            sent += 512;
        }
        output(0, NULL, NULL, NULL, &dst, NULL, NULL);
        for (int i = 0; i < 512; i++) {
            if (out[i * 2] != -out[i * 2 + 1] || fabs(out[i * 2]) > .101)
                return 2;
            if (last <= 0 && out[i * 2] > 0)
                crossings++;
            last = out[i * 2];
        }
        received += 512;
    }
    double freq = crossings * 44100. / received;
    printf("Offline stereo 440Hz 60s simulation: %.3fHz including priming, underruns %u, overruns "
           "%u, errors %u\n",
           freq, under, over, errors);
    return !(freq > 439 && freq < 441 && !under && !over && !errors);
}
