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

All four example files are collected in a single [gist](https://gist.github.com/zonca/c5d6593377ed590575057eb077bc54bb): clone it with `git clone https://gist.github.com/zonca/c5d6593377ed590575057eb077bc54bb.git`, or copy each file from the embeds below.

The Python version, `pi.py`:

<script src="https://gist.github.com/zonca/c5d6593377ed590575057eb077bc54bb.js?file=pi.py">
</script>

Run `python3 pi.py` locally. Each iteration generates a point, checks whether it is inside the circle, and increments a counter. The seed makes this Python example repeatable.

## 3. Use the same experiment on CPU cores and a GPU

The C version uses 100 million points. Its random-number helper derives each point from its global sample index, using a SplitMix64 integer mixer. This avoids shared mutable RNG state and lets every execution configuration use the same pseudorandom points. The coordinates use 24 random bits each; the inside test uses double precision. Integer reduction gives the same count regardless of summation order. The Python example uses a different RNG and is not a timing comparison.

The C version, `pi.c`:

<script src="https://gist.github.com/zonca/c5d6593377ed590575057eb077bc54bb.js?file=pi.c">
</script>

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

The batch script, `pi.sbatch`:

<script src="https://gist.github.com/zonca/c5d6593377ed590575057eb077bc54bb.js?file=pi.sbatch">
</script>

From the directory containing the four files:

```bash
sbatch -A YOUR_PROJECT pi.sbatch
squeue --me
```

Read `pi-JOBID.out` after the job completes. The script uses one node and runs one, four and eight CPU threads (the eight-thread run uses two MPI ranks with four threads each). The module versions are pinned to the previously working Expanse environment; check `module spider` if they change.

## 5. Optional GPU experiment

The GPU batch script, `pi_gpu.sbatch`, runs the same `pi.c` on one GPU:

<script src="https://gist.github.com/zonca/c5d6593377ed590575057eb077bc54bb.js?file=pi_gpu.sbatch">
</script>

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

All four example files, `pi.py`, `pi.c`, `pi.sbatch` and `pi_gpu.sbatch`, are together in one [gist](https://gist.github.com/zonca/c5d6593377ed590575057eb077bc54bb).
