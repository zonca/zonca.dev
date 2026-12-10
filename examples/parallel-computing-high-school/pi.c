#include <stdio.h>
#include <omp.h>
#ifdef USE_MPI
#include <mpi.h>
#endif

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
    double start = MPI_Wtime();
#else
    (void)argc; (void)argv;
    double start = omp_get_wtime();
#endif
    double local = 0.0;
    #pragma omp parallel for reduction(+:local)
    for (long long i = rank; i < n; i += size) {
        double x = (i + 0.5) / n;
        local += 4.0 / (1.0 + x*x);
    }
    double total = local;
#ifdef USE_MPI
    MPI_Reduce(&local, &total, 1, MPI_DOUBLE, MPI_SUM, 0, MPI_COMM_WORLD);
    double elapsed = MPI_Wtime() - start;
    double seconds = 0.0;
    MPI_Reduce(&elapsed, &seconds, 1, MPI_DOUBLE, MPI_MAX, 0, MPI_COMM_WORLD);
#else
    double seconds = omp_get_wtime() - start;
#endif
    if (rank == 0) printf("pi = %.12f, seconds = %.6f\n", total/n, seconds);
#ifdef USE_MPI
    MPI_Finalize();
#endif
    return 0;
}
