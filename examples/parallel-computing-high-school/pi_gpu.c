#define _POSIX_C_SOURCE 200809L
#include <stdio.h>
#include <time.h>
#include <openacc.h>

static double now(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec + 1e-9 * t.tv_nsec;
}

int main(void) {
    const long long n = 100000000;
    if (acc_get_num_devices(acc_device_nvidia) < 1) {
        fprintf(stderr, "No NVIDIA GPU available. Request a GPU node.\n");
        return 1;
    }
    acc_init(acc_device_nvidia);
    double total = 0.0;
    double start = now();

    #pragma acc parallel loop reduction(+:total)
    for (long long i = 0; i < n; ++i) {
        double x = (i + 0.5) / n;
        total += 4.0 / (1.0 + x*x);
    }

    printf("pi = %.12f, seconds = %.6f\n", total/n, now()-start);
    return 0;
}
