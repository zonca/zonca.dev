---
title: "Running AlphaFold3 and OpenFold3 protein-ligand structure prediction on SDSC Expanse"
date: '2026-08-13'
categories: [hpc, ai, github, sdsc, singularity]
layout: post
description: "Reproducible AlphaFold3 and OpenFold3 protein-ligand structure prediction runs on a single SDSC Expanse V100, and whether model confidence ranks ligand-pose consistency in a 20-prediction ensemble."
---

I built two self-contained, reproducible projects that run realistic (non-toy) protein structure
prediction on a single SDSC Expanse GPU node: one with DeepMind AlphaFold3 (via
nf-core/proteinfold) and one with the fully open OpenFold3 (MCL1 protein-ligand ensemble).

## Purpose and Use Cases

These projects have several key purposes and use cases:

- Teaching and onboarding users to run modern AI structure-prediction on HPC resources.
- Giving a "scientifically meaningful but small" workload that fits one GPU node so it can be
  run/experimented on easily in cyberinfrastructure demos, tutorials, and allocation-chargeable PIs.
- Demonstrating the whole lifecycle: source config -> Slurm/Singularity/HPC-queue submission ->
  GPU inference -> download/cite/publish outputs (GitHub + Zenodo + Hugging Face) so results are
  reproducible and reusable.
- Enabling ensemble/uncertainty studies (multiple seeds and diffusion samples) to test whether a
  model's own confidence ranking correlates with structural/pose consistency.

For these examples, the AlphaFold3 example uses TetR homodimer + DNA, and the OpenFold3 example uses
the official MCL1 protein-ligand complex (PDB 5FDR context).

## Quick Highlight of the Two Cases

### 1. AlphaFold3 (nf-core/proteinfold)

This case uses a full Nextflow pipeline. I staged ~238 GB (compressed) / ~2 TB (unpacked) of AF3
databases once into persistent project storage, obtained the DeepMind-gated af3.bin weights, and
submitted the GPU inference job (RUN_ALPHAFOLD3) to gpu-shared.

Key engineering notes:

- Nextflow 26 strict parser workaround (`NXF_SYNTAX_PARSER=v1`)
- Expanse Slurm quirks (`--gpus=N` not `--gres=gpu:N`, `--nodes`/`--ntasks-per-node`,
  valid account/QoS)
- Pre-pull Singularity images via batch job so SIF conversion never happens on the login node.

Docs and README are available at:
[https://github.com/zonca/proteinfold-on-expanse](https://github.com/zonca/proteinfold-on-expanse)

### 2. OpenFold3

This is an open model (Apache-2.0, no gated weights). Using the official MCL1 protein-ligand
example, I ran a 20-prediction ensemble (4 seeds x 5 diffusion samples) on ONE V100 32GB in ~24
minutes with real MSAs from the ColabFold server. V100 (sm_70) requires native PyTorch kernels (skip
cuEquivariance/deepspeed extras). Then analyzed confidence-vs-ligand-pose consistency:
corr(sample_ranking_score, ligand RMSD) = -0.46 across the 19 measured predictions (higher
confidence -> more consistent ligand poses, moderate effect). The top-ranked prediction is the
superposition reference, so its ligand RMSD is 0 by definition and is excluded from the correlation.

Docs and README are available at:
[https://github.com/zonca/openfold3-mcl1-expanse](https://github.com/zonca/openfold3-mcl1-expanse)

Data is published and can be found at the
[Hugging Face dataset](https://huggingface.co/datasets/zonca/openfold3-mcl1-expanse)
and [Zenodo DOI 10.5281/zenodo.21926058](https://doi.org/10.5281/zenodo.21926058) (concept DOI, always
the latest version), both referenced from the GitHub README.

Analysis results and a reproducible script are in the repo (`analysis/RESULTS.md`,
`mcl1_ensemble_metrics.csv`, `analyze_ensemble.py`).

## Included Results and Key Numbers

- **OpenFold3 MCL1**: 20 structures, avg_plddt ~75.3-76.6 (with MSAs), ptm 0.29-0.35, iptm
  0.12-0.19, wall time 24m13s on 1 V100.
- **Confidence-vs-consistency**: correlation = -0.46 over the 19 measured predictions
  (higher-confidence predictions place the ligand more consistently). Ligand RMSD to the
  top-ranked reference: median 16.5 Å, range 7.2-35.3 Å.
- **Protein RMSD is dominated by copy permutation**: the official example uses 4 identical MCL1
  copies (chains A-D) that permute/rearrange across samples, giving a median protein Cα RMSD of
  25 Å; under the best of the 24 chain assignments it drops to a median of 14 Å (as low as 2.4 Å
  for one sample), i.e. each copy folds well (per-chain pTM ~0.87) while their arrangement is not
  reproducible across samples. Recommend a single-chain query for cleaner 5FDR ligand-placement
  benchmarks.

## Correction (2026-12-03)

The original version of this post reported corr = -0.58 across the 20 predictions. Re-checking the
analysis showed two problems in our own post-processing script, not in OpenFold3 and not in the
predictions:

1. The Kabsch structure-superposition routine applied the rotation transposed (R.T instead of R)
   and compared centered against uncentered coordinates, so both RMSD columns were computed in a
   wrong frame.
2. The correlation counted the reference prediction against itself: its ligand RMSD is 0 by
   definition rather than by measurement, and as its highest-ranked, lowest-RMSD point that
   inflated the correlation.

The confidence metrics and the runtime numbers were unaffected. Recomputing from the same 20
predictions gives corr = -0.46 over the 19 measured predictions. The corrected script,
per-prediction table and full statistics are in
[analysis/RESULTS.md](https://github.com/zonca/openfold3-mcl1-expanse/blob/main/analysis/RESULTS.md)
in the [openfold3-mcl1-expanse repo](https://github.com/zonca/openfold3-mcl1-expanse); the
[Hugging Face dataset](https://huggingface.co/datasets/zonca/openfold3-mcl1-expanse) and a new
Zenodo version (v1.1, [DOI 10.5281/zenodo.24812128](https://doi.org/10.5281/zenodo.24812128)) carry
the corrected metrics too, while Zenodo v1.0 keeps the original files for provenance.
