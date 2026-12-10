---
title: "Parallel computing for high school: from a laptop to Expanse"
date: 2026-12-10
layout: post
categories: [hpc]
description: "Hands-on examples for the SDSC high school visit: divide a sum, estimate pi, compare serial execution, OpenMP and MPI on Expanse."
---

How do we turn hundreds of computers into one powerful scientific instrument? During the December 10, 2026 high school visit to the San Diego Supercomputer Center (SDSC), we start with a familiar calculation and scale the same idea up to Expanse. No prior C or MPI experience is required to follow the demonstrations.

## 1. Be the supercomputer

Add these 16 integers, first alone and then in four groups.

| Group | Numbers | Partial sum |
| --- | --- | --- |
| A | 2, 7, 4, 9 | 22 |
| B | 3, 6, 8, 1 | 18 |
| C | 5, 2, 9, 4 | 20 |
| D | 7, 3, 6, 8 | 24 |

The final answer is 84. Dividing the work is called *decomposition*; combining the partial answers is called a *reduction*. Try this in any Python 3 environment:

```python
groups = [[2, 7, 4, 9], [3, 6, 8, 1],
          [5, 2, 9, 4], [7, 3, 6, 8]]
partial = [sum(group) for group in groups]
print(partial, sum(partial))
```

This Python example illustrates the algorithm, not parallel execution. The four sums are independent, so a parallel implementation can assign them to different workers.

## 2. A real computation: estimate pi

The area of a quarter-circle of radius one is pi/4. Another useful mathematical identity is that the area under the curve y = 4/(1+x²) between x = 0 and x = 1 equals pi. Approximate that area using many tiny rectangles, with midpoint heights:

```python
n = 10000
total = 0.0
for i in range(n):
    x = (i + 0.5) / n
    total += 4 / (1 + x*x)
print(total / n)
```

Each rectangle is independent. With 100 million rectangles, there is enough computation to measure wall-clock time. Each worker computes a partial sum, and the workers combine their answers. This is numerical integration, a pattern used throughout computational science.

## 3. One source file, three configurations

Save the following as `pi.c`. The loop is the same whether we use a single thread, multiple OpenMP threads sharing memory, or MPI processes working on different portions of the problem. The optional MPI code is enabled with the compiler flag `-DUSE_MPI`. We do not change the number of rectangles when we add workers.

```c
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
```

What matters in the loop:

- The OpenMP reduction makes each thread accumulate its own partial sum safely.
- MPI assigns a unique rank to each process. Rank 0 takes indices 0, size, 2 × size, and so on; rank 1 takes 1, 1 + size, and so on. No rectangles are counted twice or omitted.
- MPI_Reduce combines the process-level sums on rank 0. Timing uses the maximum elapsed time across ranks.
- Floating-point addition order can differ, so compare numerical results with a tolerance rather than requiring bitwise equality.

On a Linux laptop with GCC and OpenMP installed, try:

```bash
gcc -O3 -fopenmp pi.c -o pi_omp
OMP_NUM_THREADS=1 ./pi_omp
OMP_NUM_THREADS=4 ./pi_omp
```

Both should return approximately 3.141592653590. Actual times depend on your hardware. Run each configuration several times and compare median times. Speedup is the one-thread time divided by the parallel time. Four threads do not guarantee a fourfold speedup.

## 4. Run the same experiment on Expanse

These instructions assume an authorized Expanse account and an active allocation. Follow the [Expanse User Guide](https://www.sdsc.edu/systems/expanse/user_guide.html) for login, allocations and module availability. Students without an allocation can still try the Python or OpenMP examples locally. Heavy computations should run on allocated compute nodes, not the login node.

Save this script as `pi.sbatch` in the directory containing `pi.c`:

```bash
#!/bin/bash
#SBATCH --job-name=pi-demo
#SBATCH --partition=debug
#SBATCH --nodes=1
#SBATCH --ntasks=2
#SBATCH --cpus-per-task=4
#SBATCH --mem=2G
#SBATCH --time=00:05:00
#SBATCH --output=pi-%j.out

set -e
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

Expanse currently provides no default `mvapich2`, and that MPI library requires a matching compiler, so both versions are pinned (`gcc/10.2.0`, `mvapich2/2.3.7`). If a module load ever fails, `module spider <name>` lists the available versions and their prerequisites. The `MV2_USE_THREAD_WARNING=0` line only silences a harmless MVAPICH2 notice about programs that use threaded MPI.

Submit, replacing YOUR_PROJECT with your allocation:

```bash
sbatch -A YOUR_PROJECT pi.sbatch
squeue --me
```

When the job finishes, read `pi-JOBID.out` (replace JOBID with the number printed by sbatch). The three runs should return approximately the same pi value. Record the elapsed times and calculate speedup relative to the one-thread run. The last configuration uses two MPI ranks with four threads each, **on one node**. To explore communication across nodes as an optional experiment, request two nodes and one rank per node, with four cores per rank, using a partition and allocation that permit that job. Keep the total rectangle count fixed and compare with the one-node case.

The OpenMP version was compiled and run locally with one and four threads; both printed 3.141592653590. The full script above was also run on an Expanse compute node in December 2026: the three configurations printed 3.141592653590 and took 0.296, 0.074 and 0.043 seconds, so eight workers gave a 6.9x speedup over one. Times vary by node and system load, so treat these as one example run rather than a benchmark.

## 5. Optional GPU experiment: OpenACC

A CPU has relatively few versatile cores; a graphics processing unit (GPU) has many arithmetic units optimized for large groups of similar operations. GPUs were developed for graphics, and today also accelerate simulations, image processing and AI.

Expanse has 52 original GPU nodes with four NVIDIA V100 GPUs each (208 GPUs, 32 GB memory per GPU). Its AI expansion adds 34 servers with four H100 GPUs each (136 GPUs); those resources have separate NAIRR allocation requirements. See the [Expanse system specifications](https://www.sdsc.edu/systems/expanse/index.html) and [Expanse User Guide](https://www.sdsc.edu/systems/expanse/user_guide.html).

Our rectangles are independent, so the same loop can execute on a GPU. OpenACC uses compiler directives, similar in appearance to OpenMP. Save as `pi_gpu.c`:

```c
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
```

The OpenACC reduction runs on the GPU and combines its partial sums. The code checks that an NVIDIA device exists rather than silently running on the CPU. Timing starts after device initialization and includes the loop and reduction. OpenMP itself can also offload loops to a GPU with `#pragma omp target teams distribute parallel for`; OpenACC is used here because it is the directive model best supported on the Expanse GPU software stack, and its directive reads almost exactly like the OpenMP one above.

On an authorized Expanse V100 GPU allocation, save the following as `pi_gpu.sbatch`. The GPU software environment and compiler may change: check `module avail nvhpc` after loading `gpu` and consult the [SDSC GPU training guide](https://hpc-training.sdsc.edu/hpc-training-docs/expanse-101/expanse-101/gpu-jobs/) if needed.

```bash
#!/bin/bash
#SBATCH --job-name=pi-gpu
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
nvc -O3 -acc -Minfo=accel pi_gpu.c -o pi_gpu
srun ./pi_gpu
```

Submit from the directory containing both files:

```bash
sbatch -A YOUR_GPU_PROJECT pi_gpu.sbatch
squeue --me
```

After completion, read `pi-gpu-JOBID.out`. Expect approximately 3.141592653590, within floating-point rounding. Verified on an Expanse V100 node in December 2026: the run printed 3.141592653590 in 0.024 seconds, about twelve times faster than the single-thread CPU run above; launch overhead and the very different hardware make this an example, not a benchmark. The H100 expansion requires an appropriate NAIRR allocation and different partition/GPU request. Compare repeated runs with the same rectangle count; launch overhead, device initialization and the different CPU/GPU node hardware affect the comparison.

## 6. Why this matters for cosmology

The cosmic microwave background is ancient light from the early universe. Projects such as the Simons Observatory turn measurements into large sky maps. My work on the Python Sky Model (PySM) involves simulating microwave emission at many sky pixels and frequencies. Independent pixel calculations and simulation realizations can be distributed across workers; other operations require coordination and communication.

The example above is much simpler than a real sky simulation, but illustrates the same principles: split the calculation, compute in parallel, combine results, and verify correctness before celebrating speed.

**Challenge:** Predict what happens when the workload is tiny, or when the number of workers exceeds the number of independent pieces. What would you compute if you had access to Expanse?
