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
