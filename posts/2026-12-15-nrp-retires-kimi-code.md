---
title: "NRP retires Kimi K2.7 Code: which model to use instead"
date: 2026-12-15
categories: [ai, llm, tools]
layout: post
description: "Replace the retired Kimi endpoint with an active NRP coding model and interpret the updated benchmark scores."
---

The National Research Platform (NRP) retired its `kimi` endpoint in December 2026.
The [official lifecycle changelog](https://nrp.ai/documentation/userdocs/ai/llm-managed/lifecycle/)
confirms the removal. If your coding agent still selects Kimi K2.7 Code, switch to an active
model. The four models in my
[November setup guide](./2026-11-06-set-up-ai-coding-agent-free-nrp-models.md)
are still in the catalog.

## Replace Kimi in your coding agent

NRP recommends Qwen, GLM and MiniMax as alternatives. DeepSeek remains another option.

| API model | Context (tokens) | Additional inputs | Suggested use |
|---|---:|---|---|
| `qwen3` | 1,000,000 | Image, video | General coding and multimodal work |
| `glm-5` | 1,048,576 | None | Difficult coding tasks with text input |
| `minimax` | 1,048,576 | Image, video | Long codebases and tool use |
| `deepseek-v4-flash` | 1,048,576 | Image | Everyday coding and repository analysis |

In OpenCode, select one of these models using the model picker, or replace
`nrp/kimi` with `nrp/deepseek-v4-flash` in your default model setting if you
use the provider configuration in the November guide. Remove the obsolete model entry
and check the context limit and supported input types in your client configuration.
All four alternatives support tools and reasoning, but their reasoning controls differ.

For applications that prioritize availability, the `service` alias still routes to DeepSeek
first and falls back to other models. Use an explicit model for workflows that require
a particular input modality or reproducible behavior.

## Updated benchmarks

NRP refreshed its benchmark charts on December 10 using Artificial Analysis Intelligence
Index v5.0.2 and Terminal-Bench 4.1. The lower intelligence scores are a consequence of the
new evaluation scale, not a downgrade of the deployed checkpoints.

On the new coding benchmark, GLM-5.3 leads the NRP catalog at 40.9%, followed by DeepSeek
V4.1 Flash at 32.3%, MiniMax M3.1 Flash at 25.8%, and Qwen3.8 Flash Next at 24.2%.
These are upstream benchmark results, not measurements of the quantized NRP deployments.
Try the models on your own tasks before changing a working configuration.

## Current model catalog

The [NRP model catalog](https://nrp.ai/documentation/userdocs/ai/llm-managed/models/)
lists nine checkpoints as of December 15. Context limits below are in tokens.

| Alias | Status | Parameters | Context | Additional inputs |
|---|---|---:|---:|---|
| `qwen3` | main | 180B | 1,000,000 | Image, video |
| `qwen3-small` | main | 27B | 1,000,000 | Image, video |
| `gpt-oss` | main | 120B | 131,072 | None |
| `gemma` | main | 31B | 262,144 | Image, video |
| `gemma-small` | evaluating | 12B | 262,144 | Image, video, audio |
| `glm-5` | evaluating | 753B | 1,048,576 | None |
| `deepseek-v4-flash` | evaluating | 552B | 1,048,576 | Image |
| `minimax` | evaluating | 428B | 1,048,576 | Image, video |
| `qwen3-embedding` | main | 8B | 262,144 | Image, video |

The embedding endpoint is for retrieval rather than chat. The compatibility alias
`minimax-m2` still points to MiniMax M3.1 Flash. Neither it nor `service` is a separate
checkpoint.

This update is based on the official catalog and lifecycle documentation. The live status
dashboard did not expose endpoint health to the automated check.
