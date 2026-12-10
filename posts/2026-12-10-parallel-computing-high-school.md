---
title: "Parallel computing for high school: estimate pi with Monte Carlo"
date: 2026-12-10
layout: post
categories: [hpc]
description: "Throw virtual darts, estimate pi and explore CPU, MPI and GPU parallel computing on Expanse."
---

How can hundreds of computers work together? During the December 10, 2026 high school visit to the San Diego Supercomputer Center (SDSC), we use one simple problem: estimate pi by throwing virtual darts. No calculus is needed.

## 1. The geometry

A square with side length 1 has area 1. A quarter circle of radius 1 inside it has area pi/4. Scatter points uniformly at random in the square. The fraction landing inside the quarter circle estimates the ratio of areas, so **pi ≈ 4 × inside / total**.

For any point (x, y), the Pythagorean theorem gives the squared distance to the origin: x*x + y*y. A point is inside the quarter circle if this value is at most 1. If 79 out of 100 points land inside, the estimate is 3.16. More points typically improve the estimate, but not monotonically. Monte Carlo statistical error decreases roughly as 1/sqrt(N).

## 2. Try it in Python

Save as `pi.py`:

```python
import random

random.seed(42)
n = 10000
inside = 0

for i in range(n):
    x = random.random()
    y = random.random()
    if x*x + y*y <= 1:
        inside += 1

print(4 * inside / n)
```

Run `python3 pi.py` locally. Each iteration generates a point, checks whether it is inside the circle, and increments a counter. The seed makes this Python example repeatable.

## 3. Use the same experiment on CPU cores and a GPU

The C version uses 100 million points. Its random-number helper derives each point from its global sample index, using a SplitMix64 integer mixer. This avoids shared mutable RNG state and lets every execution configuration use the same pseudorandom points. The coordinates use 24 random bits each; the inside test uses double precision. Integer reduction gives the same count regardless of summation order. The Python example uses a different RNG and is not a timing comparison.

Save as `pi.c`:

```c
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
```

- OpenMP distributes iterations among threads and sums the independent counts.
- MPI rank 0 gets even indices and rank 1 odd indices when there are two ranks. Each rank uses OpenMP to divide its own indices, and MPI_Reduce adds the rank counts.
- OpenACC sends the loop to a GPU. The program checks for an actual NVIDIA device.

On a Linux system with GCC and OpenMP, try:

```bash
gcc -O3 -fopenmp pi.c -o pi_omp
OMP_NUM_THREADS=1 ./pi_omp
OMP_NUM_THREADS=4 ./pi_omp
```

## 4. Run on Expanse

Use an authorized allocation; do not run heavy workloads on login nodes. Consult the [Expanse user guide](https://www.sdsc.edu/systems/expanse/user_guide.html).

Save as `pi.sbatch`:

```bash
#!/bin/bash
#SBATCH --job-name=pi-mc
#SBATCH --partition=debug
#SBATCH --nodes=1
#SBATCH --ntasks=2
#SBATCH --cpus-per-task=4
#SBATCH --mem=2G
#SBATCH --time=00:05:00
#SBATCH --output=pi-%j.out

set -euo pipefail
module purge
module load cpu slurm gcc/10.2.0 mvapich2/2.3.7
export OMP_DYNAMIC=FALSE
export OMP_PLACES=cores
export OMP_PROC_BIND=close
export MV2_USE_THREAD_WARNING=0

gcc -O3 -fopenmp pi.c -o pi_omp
mpicc -O3 -fopenmp -DUSE_MPI pi.c -o pi_mpi

echo "1 process x 1 thread"
OMP_NUM_THREADS=1 srun --exclusive -N1 -n1 -c1 ./pi_omp
echo "1 process x 4 threads"
OMP_NUM_THREADS=4 srun --exclusive -N1 -n1 -c4 ./pi_omp
echo "2 MPI ranks x 4 threads"
OMP_NUM_THREADS=4 srun --mpi=pmi2 -N1 -n2 -c4 ./pi_mpi
```

From the example directory:

```bash
sbatch -A YOUR_PROJECT pi.sbatch
squeue --me
```

Read `pi-JOBID.out` after the job completes. The script uses one node and runs one, four and eight CPU threads (the eight-thread run uses two MPI ranks with four threads each). The module versions are pinned to the previously working Expanse environment; check `module spider` if they change.

## 5. Optional GPU experiment

Save as `pi_gpu.sbatch` alongside the same `pi.c`:

```bash
#!/bin/bash
#SBATCH --job-name=pi-mc-gpu
#SBATCH --partition=gpu-debug
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=10
#SBATCH --mem=8G
#SBATCH --gpus=1
#SBATCH --time=00:05:00
#SBATCH --output=pi-gpu-%j.out

set -euo pipefail
module purge
module load gpu slurm
module load nvhpc/21.9
nvidia-smi
nvc -O3 -acc -Minfo=accel -DUSE_ACC pi.c -o pi_gpu
srun ./pi_gpu
```

```bash
sbatch -A YOUR_GPU_PROJECT pi_gpu.sbatch
squeue --me
```

Read `pi-gpu-JOBID.out` after completion. This requests one GPU on the standard GPU debug partition. H100 AI expansion resources have separate allocation requirements. The GPU run times the loop after device initialization; CPU runs time the loop, including MPI count reduction where applicable. These are illustrative measurements, not a comprehensive benchmark.

## 6. Compare your results

All C configurations should report the same inside count and pi estimate, with the estimate close to 3.14. Compute speedup as one-thread elapsed time divided by each other elapsed time.

Verified on Expanse in December 2026: all four configurations, one thread, four threads, two MPI ranks with four OpenMP threads each, and one V100 GPU through OpenACC, reported the same inside count of 78,539,087 out of 100,000,000, so pi = 3.14156348, within the expected statistical scatter of about 0.0002. The CPU runs took 0.268, 0.067 and 0.038 seconds, speedups of 4.0x and 7.1x over one thread, and the V100 run took 0.025 seconds. These are single illustrative runs, not a benchmark: times vary by node and system load.

## 7. Why this matters for science

Monte Carlo methods sample many possible outcomes to answer questions in physics, uncertainty analysis and other sciences. The same decomposition-and-reduction principle appears in scientific simulations, including parallel simulations of the microwave sky. The toy calculation makes the idea visible: each worker handles a subset of the points and returns one count.
