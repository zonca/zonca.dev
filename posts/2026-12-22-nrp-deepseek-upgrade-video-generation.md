---
title: "NRP upgrades DeepSeek Flash and introduces video generation"
date: 2026-12-22
categories: [ai, llm, tools]
layout: post
description: "Use the updated DeepSeek checkpoint, migrate to shorter model names, and discover the new MiniMax video endpoint."
---

The National Research Platform (NRP) has upgraded DeepSeek V4.1 Flash to the 1214
checkpoint, introduced shorter API names, and announced a separate video generation
model. These changes follow the
[December 15 Kimi retirement](./2026-12-15-nrp-retires-kimi-code.md).

## DeepSeek is the first model to try for coding

The [NRP model catalog](https://nrp.ai/documentation/userdocs/ai/llm-managed/models/)
now identifies DeepSeek as `deepseek-ai/DeepSeek-V4.1-Flash-1214`, replacing 1017.
The evaluating deployment retains 552B parameters (16B active), a 1,048,576-token
context, native FP8 and FP4 expert weights, and image input. It supports reasoning
and tools, including multiple tool calls in a single response, which can reduce
agent round trips.

The December 16 benchmark refresh puts its Terminal-Bench 4.1 result at 53.0%,
up from 32.3%, and its Artificial Analysis Intelligence Index at 40.6, up from
32.4. These are upstream evaluations, not measurements of NRP inference.
GLM remains a useful second model to test on difficult coding tasks.

Thinking defaults to maximum effort; the existing thinking toggle and low, high,
and max effort settings remain available. Very long prompts can increase
first-token latency.

## Shorter API model names

| Preferred name | Existing compatible name |
|---|---|
| `deepseek` | `deepseek-v4-flash` |
| `qwen` | `qwen3` |
| `glm` | `glm-5` |

The [lifecycle changelog](https://nrp.ai/documentation/userdocs/ai/llm-managed/lifecycle/)
confirms that the existing names still resolve. Qwen and GLM retain their
checkpoints. The older `qwen3-vl` and `gemma-vl` names have been removed;
use `qwen` and `gemma` for multi-image requests.

For the [OpenCode setup guide](./2026-11-06-set-up-ai-coding-agent-free-nrp-models.md),
you can keep your existing DeepSeek configuration. To adopt the shorter names,
rename the corresponding provider model keys and update the default model to
`nrp/deepseek`. No context or input capability changes are required for these
three entries.

## Video generation

NRP also announced `minimax-omni`, an evaluating deployment of
`MiniMaxAI/MiniMax-H3`. It produces video with synchronized stereo audio from
text or an initial image. The API additionally accepts reference images, video
and audio. This is a generation endpoint, not a replacement for a chat model.
The lifecycle documentation confirms the announcement, but the separate video
documentation could not be retrieved during this check, so detailed limits and
generation settings are not verified here.

## Current catalog

The chat and embedding catalog lists nine checkpoints; the new video model is
documented separately in the changelog.

| Model | Status | Context (tokens) | Extra inputs |
|---|---|---:|---|
| qwen | main | 1,000,000 | Image, video |
| qwen3-small | main | 1,000,000 | Image, video |
| gpt-oss | main | 131,072 | None |
| gemma | main | 262,144 | Image, video |
| gemma-small | evaluating | 262,144 | Image, video, audio |
| glm | evaluating | 1,048,576 | None |
| deepseek | evaluating | 1,048,576 | Image |
| minimax | evaluating | 1,048,576 | Image, video |
| qwen3-embedding | main | 262,144 | Image, video |
| minimax-omni | evaluating | Not verified | Image, video, audio |

The `service` router still prioritizes DeepSeek, then MiniMax, Qwen, Qwen small,
Gemma, Gemma small and GPT-OSS. Use a specific model when reproducibility or
particular input types matter. The `minimax-m2` compatibility name is not a
separate checkpoint.

The [live dashboard](https://nrp.ai/llm-status/) lists the renamed chat models,
but live health requires JavaScript and was not verified. The official catalog
and lifecycle documentation are the basis for this update.
