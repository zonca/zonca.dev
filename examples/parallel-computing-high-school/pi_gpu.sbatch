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
