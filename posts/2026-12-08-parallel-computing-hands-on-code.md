---
title: "Try MPI and OpenMP on your laptop, the code from the SDSC high school visit"
date: 2026-12-08
categories: [hpc, sdsc]
description: "The two hello world programs, the compile and run commands, and the batch script from the December 2026 SDSC visit of El Camino and Oceanside High Schools, ready to run on a laptop."
layout: post
---

On December 10, 2026 the San Diego Supercomputer Center hosts a visit of computer science and
cybersecurity students from El Camino High School and Oceanside High School. This post collects
everything from the live demo so the students, and anyone else, can run it at home: two small
programs, the commands to compile and run them, and the batch script that runs the same code on
the Expanse supercomputer.

## Two programs, one idea

The first program is MPI only. MPI starts a set of processes, each one gets a number called a
rank, and the processes cooperate by passing messages. The program asks which rank it is, prints
one line, and stops.

```c
/* hello_mpi.c */
#include <mpi.h>
#include <stdio.h>

int main(int argc, char **argv) {
    int rank;
    MPI_Init(&argc, &argv);
    MPI_Comm_rank(MPI_COMM_WORLD, &rank);
    printf("hello from rank %d\n", rank);
    MPI_Finalize();
    return 0;
}
```

The second program adds exactly one line, a `#pragma omp parallel` directive, and every rank now
also runs threads. That directive is the whole OpenMP trick: it is a comment, so the program still
compiles and runs without it, only serially.

```c
/* hello_hybrid.c */
#include <mpi.h>
#include <omp.h>
#include <stdio.h>

int main(int argc, char **argv) {
    int rank;
    MPI_Init(&argc, &argv);
    MPI_Comm_rank(MPI_COMM_WORLD, &rank);
    #pragma omp parallel
    printf("rank %d, thread %d of %d\n",
           rank, omp_get_thread_num(),
           omp_get_num_threads());
    MPI_Finalize();
    return 0;
}
```

Most real supercomputer software works exactly this way: MPI between the nodes, threads inside
each node.

## Install and run on your laptop

You do not need a supercomputer for this, any laptop will do. Installing an MPI compiler is one
line:

```bash
# macOS
brew install open-mpi

# Ubuntu, or Windows through WSL
sudo apt install libopenmpi-dev openmpi-bin
```

Compile and run the MPI version with four processes:

```bash
mpicc hello_mpi.c -o hello_mpi
mpirun -np 4 ./hello_mpi
```

You should get four lines, one per process, and the interesting part is that the order changes
between runs: the four processes race each other, which is the entire point of parallel
computing.

The hybrid version needs the OpenMP flag at compile time, and the number of threads per process
comes from an environment variable:

```bash
mpicc -fopenmp hello_hybrid.c -o hello_hybrid
export OMP_NUM_THREADS=2
mpirun -np 2 ./hello_hybrid
```

## The same code on a supercomputer

On a machine like Expanse you do not run programs directly, you describe what you need in a batch
script and hand it to the queue. The queue is not an inconvenience, it is the deal: the machine
fills itself with everyone's work back to back, and nobody stands in line.

```bash
#!/bin/bash
#SBATCH --job-name=hello_hybrid
#SBATCH --nodes=1
#SBATCH --ntasks=2
#SBATCH --cpus-per-task=4
#SBATCH --time=00:05:00
#SBATCH --partition=shared

srun ./hello_hybrid
```

Submit it, watch it, read the results:

```bash
sbatch hybrid.sbatch
squeue -u yourusername
cat slurm-<jobid>.out
scancel <jobid>
```

The two `#SBATCH` lines that matter most are `--ntasks`, how many MPI processes, and
`--cpus-per-task`, how many threads each of them may use. The product is the number of cores the
queue reserves for you.

## Where to go next

- The [SDSC HPC Learning Hub](https://learning-hub.sdsc.edu/) has free, public training on all of
  this, including a full learning path for getting started on Expanse.
- [ACCESS](https://access-ci.org/) is the national program that allocates time on machines like
  Expanse, and teachers can request classroom allocations for their students.
- SDSC runs a [Research Experience for High School Students](https://www.sdsc.edu/education_and_training/rehs.html)
  summer program, which is the most direct way to end up working on these machines as a student.

You do not have to be a programmer to use a supercomputer. The question comes from your field,
and the machine is the tool.
