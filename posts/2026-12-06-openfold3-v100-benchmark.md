---
title: "OpenFold 3 on one V100: what the open AlphaFold 3 delivers on an HPC cluster"
date: '2026-12-06'
categories: [hpc, ai, github, sdsc]
layout: post
image: img/openfold3-v100-benchmark-figure.png
description: "OpenFold 3 is an Apache-2.0 reproduction of AlphaFold 3 with openly downloadable weights. A measured benchmark on a single SDSC Expanse V100: runtime, structure quality against the experimental crystal, whether the confidence score ranks ligand poses, the MSA trade-off, and the practical gotchas of installing it today."
---

Proteins are the molecular machines that carry out nearly everything a cell does, and what a protein can do is decided by its three-dimensional shape. Working out that shape from the one-dimensional sequence of its building blocks was, for fifty years, one of biology's hardest problems. AI changed that: AlphaFold 2 predicted protein structures with near-experimental accuracy, and AlphaFold 3 extended the trick to the way proteins bind to other molecules, which is how most drugs work. The catch is that AlphaFold 3's trained model is only available under restrictive terms, one request form at a time.

[OpenFold 3](https://github.com/aqlaboratory/openfold-3), from the AlQuraishi Lab at Columbia University and the OpenFold consortium, is an open reproduction of AlphaFold 3: the code is Apache-2.0 and the trained weights can be downloaded by anyone, with no access request. That matters the same way open access to papers matters: anyone can check the work, reuse it, and build on it.

I wanted to know what an ordinary HPC user actually gets from it, so I benchmarked OpenFold 3 on a single NVIDIA V100, a GPU from 2017 that is still everywhere on academic clusters: how fast it runs, how well it folds a protein with a drug-like molecule attached, whether its own confidence score knows which predictions to trust, and what breaks when you install it today.

Everything in this post is reproducible from [zonca/openfold3-mcl1-expanse](https://github.com/zonca/openfold3-mcl1-expanse): the job scripts, the runner configurations, the analysis scripts, the full `pip freeze` of the validated environment, the Slurm logs of every run, and a verification script that re-derives every number with independent implementations. The 20 predicted structures are archived on [Zenodo](https://doi.org/10.5281/zenodo.21926058) and the [Hugging Face Hub](https://huggingface.co/datasets/zonca/openfold3-mcl1-expanse).

## What OpenFold 3 is, and what "open" buys you

OpenFold 3 predicts the 3D structure of molecular complexes: proteins, DNA, RNA, and small molecule ligands, in the same input format and with the same feature pipeline as AlphaFold 3. A query is a JSON file listing the chains of the system you want folded, and the model returns predicted structures plus per-prediction confidence scores. If you have an AlphaFold 3 query, it works here too.

Two things make it practical where AlphaFold 3 is not. First, the weights are a plain download (about 2.3 GB), so a cluster admin or a course instructor can stage them once for everyone. Second, there is no terms-of-use wall around the outputs. The current release (0.5.1) ships with the OpenBind-0 parameter set, which upstream recommends for everyday use.

## The setup

The benchmark ran on [SDSC Expanse](https://www.sdsc.edu/systems/expanse/), whose GPU nodes carry four V100 SXM2 with 32 GB each (an eighth-of-a-century-old chip, compute capability 7.0, exactly at OpenFold 3's memory floor). The recipe is deliberately boring: a micromamba environment with Python 3.13 and PyTorch cu126 wheels, plain `pip install openfold3` (the accelerated-kernel extras do not support this old a GPU), and the parameters fetched with the `setup_openfold --non-interactive` tool.

The workload is the official MCL1 example that ships with OpenFold 3: a cancer-relevant protein (an apoptosis regulator that drug discovery groups target) together with ATP molecules and a small-molecule inhibitor. The query contains four identical copies of the protein, which turns out to matter later. I ran 4 seeds times 5 diffusion samples, 20 independent predictions in total, with alignments fetched from the ColabFold MSA server.

## Results

### Runtime

Twenty predictions in 24 minutes and 13 seconds on one V100, about 1.2 minutes each, including the MSA fetches. A 5-sample smoke test without MSAs finishes in about 207 seconds. There are no large databases to stage (the AlphaFold 2 era required terabytes of sequence databases; with a modern MSA server that is someone else's problem), so the practical setup cost is one 2.3 GB checkpoint and a Python environment. The `low_mem` preset is required at 32 GB; on anything newer the same jobs simply run faster.

### Structure quality against the experiment

The official example is the protein from the experimental structure [5FDR](https://www.rcsb.org/structure/5FDR), so the predictions can be scored against reality rather than against each other. With real MSAs, the individual protein chains fold essentially correctly: intra-chain lDDT-C-alpha of 0.939 against the crystal, median over all 20 predictions (lDDT is a standard structure-accuracy score: 1.0 means every detail matches, and the OpenFold paper's published CAMEO evaluation sits at a comparable level for the previous generation of the model family).

One honest caveat: the four identical copies of the protein come out in a different mutual arrangement than in the crystal (about 19.7 Angstrom assembly RMSD even under the best assignment of copies to copies). If you care about the assembly, use a single-chain query, or evaluate each chain separately. And the example's ligands are not the crystal's ligand, so ligand placement for this particular query cannot be compared to the experiment.

### Does the confidence score know which predictions to trust?

The model reports its own ranking score for each prediction. Measured: yes, moderately. Across the ensemble, higher confidence correlates with more consistent ligand placement (Pearson r = -0.46, left panel of the figure). That is useful for triage, picking which predictions to look at first, but it is not a substitute for checking against an experiment.

## The MSA knob, measured

The single biggest lever on quality is whether you feed the model real sequence alignments. With ColabFold-server MSAs, the MCL1 chains score lDDT 0.939. Without MSAs, the same protein scores 0.65, and it varies a lot by target: in a small pre-registered comparison on three further proteins (ubiquitin, T4 lysozyme with a toluene ligand, and a single-chain version of MCL1), MSA-free predictions scored 0.81, 0.39 and 0.57 respectively, with only ubiquitin passing the accuracy criterion I had declared before running (right panel of the figure). One nuance worth knowing: MSA-free mode still placed the toluene in lysozyme within 5.7 Angstrom of its crystal pose, so the pocket was found even where the overall fold was weak.

I declared the pass/fail criteria for that comparison in a file committed to the repository before submitting the job, which is the only way I have found to keep myself honest about small benchmarks. Three of the five criteria passed; the two failures (overall fold accuracy without MSAs) are reported as failures. The practical summary: MSA-free mode is for smoke tests and runtime validation; for anything you want to interpret scientifically, spend the minutes on real MSAs. One operational note: reaching the ColabFold server depends on your cluster's egress policy, so probe it before planning a run around it.

## What breaks when you install it today

The unglamorous part, and the reason the repository ships a full `pip freeze`: OpenFold 3 pins none of its Python dependencies, and each release only loads the parameter set it was trained for. In practice, during a single day of setting this up, I hit three different failure modes: the current release expects the OpenBind-0 checkpoint and refuses to run with the older preview2 file; the older preview2 checkpoint fails to load in the current release with a state-dict mismatch; and the older release that does load it crashes under pytorch-lightning 2.6. None of these are OpenFold 3 bugs exactly, they are the normal cost of fast-moving ML software on shared systems. The defenses are boring and effective: fetch the parameters with `setup_openfold` (which resolves the pairing for your release), pin the versions of a known-good environment, and commit the freeze.

Expanse-specific notes that cost me time and are now written down in the repository: request GPUs with `--gpus=N` rather than `--gres=gpu:N`, never `module load cuda` on compute nodes (the PyTorch wheels bundle their own runtime), use the 30-minute `gpu-debug` partition for smoke tests, and expect the scratch purge to delete your environment and checkpoints between runs, the setup is a script, so that is a few minutes, not a disaster.

## Reproduce it yourself

You need any GPU with at least 32 GB of memory and outbound network access (or the staged checkpoint). Clone [zonca/openfold3-mcl1-expanse](https://github.com/zonca/openfold3-mcl1-expanse), follow the README: one setup script builds the environment and fetches the parameters, one Slurm script runs the ensemble, one analysis script produces every number in this post. The repository also carries the job logs of every run, including the instructive failures, and a verification script that recomputes the headline numbers with independent implementations (biotite's superposition, a Hungarian-assignment ligand RMSD, a known-rotation test of the superposition routine). The previous post in this series, [running AlphaFold 3 alongside OpenFold 3 on the same hardware](/posts/2026-08-13-alphafold3-openfold3-protein-ligand-expanse), covers the AlphaFold 3 side of the comparison.

## References

- The OpenFold3 Team. OpenFold3-preview. Zenodo, doi [10.5281/zenodo.19001000](https://doi.org/10.5281/zenodo.19001000) (the software citation requested upstream)
- Abramson et al. Accurate structure prediction of biomolecular interactions with AlphaFold 3. Nature 630, 493-500 (2024), doi [10.1038/s41586-024-07487-w](https://doi.org/10.1038/s41586-024-07487-w)
- Ahdritz et al. OpenFold: retraining AlphaFold2 yields new insights into its learning mechanisms and capacity for generalization. Nature Methods 21, 1514-1524 (2024), doi [10.1038/s41592-024-02272-z](https://doi.org/10.1038/s41592-024-02272-z)
- [OpenFold 3 documentation](https://openfold-3.readthedocs.io/en/latest/) and the [OpenBind-0 announcement](https://openbind.uk/news/blog-openbind-0-advancing-open-molecular-structure-prediction/)
- Benchmark data: [Zenodo archive](https://doi.org/10.5281/zenodo.21926058) and [Hugging Face dataset](https://huggingface.co/datasets/zonca/openfold3-mcl1-expanse)
