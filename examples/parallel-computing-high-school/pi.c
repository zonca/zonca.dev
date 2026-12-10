#define _POSIX_C_SOURCE 200809L
#include <stdio.h>
#include <time.h>
#ifdef USE_MPI
#include <mpi.h>
#endif
#ifdef USE_ACC
#include <openacc.h>
#endif

/* A reproducible pseudorandom number for each index (SplitMix64 mixer).
   No shared RNG state: every sample is independent of worker placement. */
#ifdef USE_ACC
#pragma acc routine seq
#endif
static double random01(unsigned long long index) {
    unsigned long long z = index + 0x9e3779b97f4a7c15ULL;
    z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9ULL;
    z = (z ^ (z >> 27)) * 0x94d049bb133111ebULL;
    z ^= z >> 31;
    return (double)(z >> 40) / 16777216.0;
}

static double now(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec + 1e-9 * t.tv_nsec;
}

int main(int argc, char **argv) {
    const long long n = 100000000;
    int rank = 0, size = 1;
#ifdef USE_MPI
    int provided;
    MPI_Init_thread(&argc, &argv, MPI_THREAD_FUNNELED, &provided);
    if (provided < MPI_THREAD_FUNNELED) MPI_Abort(MPI_COMM_WORLD, 1);
    MPI_Comm_rank(MPI_COMM_WORLD, &rank);
    MPI_Comm_size(MPI_COMM_WORLD, &size);
    MPI_Barrier(MPI_COMM_WORLD);
#else
    (void)argc; (void)argv;
#endif
#ifdef USE_ACC
    if (acc_get_num_devices(acc_device_nvidia) < 1) {
        fprintf(stderr, "No NVIDIA GPU available.\n");
        return 1;
    }
    acc_init(acc_device_nvidia);
#endif

    unsigned long long inside = 0;
    double start = now();
#ifdef USE_ACC
    #pragma acc parallel loop reduction(+:inside)
#else
    #pragma omp parallel for reduction(+:inside)
#endif
    for (long long i = rank; i < n; i += size) {
        double x = random01(2ULL * i);
        double y = random01(2ULL * i + 1);
        if (x*x + y*y <= 1.0)
            inside++;
    }

    unsigned long long total = inside;
#ifdef USE_MPI
    MPI_Reduce(&inside, &total, 1, MPI_UNSIGNED_LONG_LONG,
               MPI_SUM, 0, MPI_COMM_WORLD);
    double elapsed = now() - start, seconds = 0.0;
    MPI_Reduce(&elapsed, &seconds, 1, MPI_DOUBLE,
               MPI_MAX, 0, MPI_COMM_WORLD);
#else
    double seconds = now() - start;
#endif
    if (rank == 0)
        printf("inside = %llu / %lld, pi = %.8f, seconds = %.6f\n",
               total, n, 4.0 * total / n, seconds);
#ifdef USE_MPI
    MPI_Finalize();
#endif
    return 0;
}
