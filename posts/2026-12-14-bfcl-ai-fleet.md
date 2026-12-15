---
title: "Ranking my own AI fleet with the Berkeley Function Calling Benchmark"
date: '2026-12-14'
categories: [ai, llm, macmini]
layout: post
draft: true
description: "An objective ranking of the LLMs I actually use — the NRP community gateway's DeepSeek, GLM and Qwen models and a Mac mini Qwen4 — with the Berkeley Function Calling Leaderboard: the same harness as the official leaderboard, published reference numbers for Claude, Gemini and GPT, and built-in experiments on quantization and thinking mode."
---

<!-- Draft: benchmark runs are in progress. The Results sections are being filled in as
     runs complete; final polish (and the publication date) happens at the end.
     Companion repo: https://github.com/zonca/bfcl-ai-fleet -->

My coding agents run on models I can actually reach: five models on the [NRP](https://nrp.ai/documentation/userdocs/ai/llm-managed/) community LLM gateway (a free, fair-use GPU cluster service run for research users), and one on my own Mac mini through [Ollama](https://ollama.com). Which of these is the smartest at tool use — the thing that actually decides whether a coding agent gets things done? Vendor marketing does not answer that, and neither does my impression after a week of use.

The [Berkeley Function Calling Leaderboard (BFCL)](https://gorilla.cs.berkeley.edu/leaderboard.html), from UC Berkeley's [Gorilla project](https://github.com/ShishirPatil/gorilla), is the field's standard yardstick for exactly this. It is fully open source: the harness, the test data and the current published results. The official leaderboard compares the frontier APIs, but none of my models are on its current snapshot, so I ran the official harness myself — pinned to the exact commit behind the live leaderboard — and framed the results with the published numbers for the popular Claude, Gemini and GPT models, which need no rerunning.

Everything in this post is reproducible from [zonca/bfcl-ai-fleet](https://github.com/zonca/bfcl-ai-fleet): the custom model handlers, the run scripts, the raw results, and the analysis.

## What BFCL measures

BFCL tests whether a model can call functions accurately: picking the right tool, filling arguments correctly, issuing several calls in sequence or in parallel, refusing to call anything when nothing applies, and holding a multi-step conversation where tool results feed the next decision. The categories split into three scoring families:

- **Single-turn** (13 categories, deterministic scoring): simple, multiple, parallel and parallel-multiple calls in Python, Java and JavaScript, plus "live" functions contributed by real users and irrelevance detection. These are graded by AST matching and by actually executing the generated calls — no judge, no opinion.
- **Multi-turn** (4 categories): agentic conversations with missing functions, missing parameters and long contexts, graded deterministically — the model's calls are re-executed against the same simulated APIs the ground truth uses, and the conversation state is compared turn by turn.
- **Memory** (3 categories): reading and writing through key-value, vector-database and recursive-summarization memory backends, graded by exact-answer checking. The vector backend runs a small local sentence-transformer model, so nothing outside my fleet is involved.

At the commit I use, the entire evaluation is deterministic: there is no LLM judge anywhere, which means every number in this post is exactly reproducible.

I run every scoring category except web search (it needs an external search API and measures search, not tool use) and format sensitivity (it only applies to prompt-mode models; all of mine use native function calling). Latency I measure myself, within my own fleet: the official latency numbers are measured on Berkeley's infrastructure and are not comparable.

## The fleet

| Run | Serving | Notes |
|---|---|---|
| `deepseek-v4-flash` | NRP gateway, datacenter GPUs | thinking defaults to `max` |
| `glm-5` | NRP gateway | thinking always on, no off switch |
| `qwen3` | NRP gateway | the gateway's flagship Qwen (Qwen3.8-Flash-Next per the NRP catalog), thinking defaults to `xhigh` |
| `qwen3-small` | NRP gateway | compact tier (Qwen3.8-27B) |
| `qwen4-35b-a3b` | NRP gateway | same weights as the Mac mini rows |
| `qwen4:35b-a3b-nvfp4` | Ollama on my Mac mini, nvfp4 quantization | thinking ON, as deployed |
| `qwen4:35b-a3b-nvfp4` | Ollama on my Mac mini, nvfp4 quantization | thinking OFF |

The last three rows are a designed experiment, not just more rows: `qwen4-35b-a3b` through the NRP gateway versus the same weights quantized to nvfp4 on the Mac mini isolates the serving stack and quantization, and thinking ON versus OFF on the Mac mini isolates the reasoning mode. The NRP runs respect the gateway's [fair-use policy](https://nrp.ai/documentation/userdocs/ai/llm-managed/fair-use/): per-model concurrency caps and the heavy runs scheduled overnight.

## The reference frame: published numbers

The official leaderboard snapshot I compare against is dated 2026-04-12, evaluated at the same commit my runs use. Two reference groups, both in native function-calling mode (FC), because that is how my models run.

**Standard candles** — the popular Claude, Gemini and GPT models, straight from the official leaderboard:

| Model | Overall | Multi-turn | Memory |
|---|---|---|---|
| Claude Opus 4.5 | 77.47% | 68.38% | 73.76% |
| Claude Sonnet 4.5 | 73.24% | 61.37% | 64.95% |
| Claude Haiku 4.5 | 68.70% | 53.62% | 54.41% |
| Gemini 3 Pro Preview | 68.14% | 63.12% | 54.84% |
| Gemini 2.5 Flash | 56.24% | 36.25% | 41.29% |
| Gemini 2.5 Flash Lite | 36.87% | 13.50% | 20.65% |
| GPT-5.2 | 55.87% | 28.12% | 45.81% |
| GPT-5-mini | 55.46% | 27.50% | 44.30% |
| GPT-4.1 | 53.96% | 38.88% | 23.87% |

**Same family, previous generation** — the nearest published relatives of my models:

| Model | Overall | Multi-turn | Memory |
|---|---|---|---|
| GLM-4.6 (thinking) | 72.38% | 68.00% | 55.70% |
| DeepSeek-V3.2-Exp | 54.12% | 37.38% | 54.19% |
| Qwen3-235B-A22B-Instruct-2507 | 47.99% | 45.38% | 23.87% |
| Qwen3-30B-A3B-Instruct-2507 | 41.39% | 30.00% | 17.63% |

GLM-4.6 was the best open-weights entry on that snapshot, ahead of every GPT — so the bar for `glm-5` is high. One fairness note: the official "Overall" averages over categories that include web search, which I do not run, so every comparison table in the results section uses a like-for-like overall recomputed over the categories actually run, applied identically to my models and the published ones.

## Results

*Overnight status (06:00 PT): two complete core overalls — qwen3-small 74.97%, deepseek-v4-flash 70.97%. Found and fixed a harness bug overnight: the Mac mini's Ollama model name (`qwen4:35b-a3b-nvfp4`) contains a colon that broke the execution of its multi-turn tool calls, so its multi-turn/memory families are being regenerated with the fix (its single-turn scores were never affected). glm-5 and qwen4-35b-a3b are still grinding through their long families.*

### Core overall (the headline)

The like-for-like metric: 10% non-live + 10% live + 10% irrelevance + 30% multi-turn + 40% memory, recomputed identically for my models and the official snapshot (web search excluded, since I do not run it).

| Run | Core overall |
|---|---|
| Claude Opus 4.5 (official) | 75.33% |
| `qwen3-small` (NRP gateway) | **74.97%** |
| Claude Sonnet 4.5 (official) | 70.03% |
| `deepseek-v4-flash` (NRP gateway) | 70.97% |
| GLM-4.6 thinking (official) | 68.02% |
| Gemini 3 Pro Preview (official) | 65.41% |
| GPT-5.2 (official) | 49.93% |

The compact 27B model on the free community gateway lands within half a point of Claude Opus 4.5 on the same categories — ahead of every other standard candle, including Claude Sonnet 4.5 and every GPT. Its memory family score (79.78%) actually beats Opus 4.5's official 73.76%. deepseek-v4-flash edges past Claude Sonnet 4.5 as well, with a memory score (79.35%) in the same territory.

### Single-turn core

3,641 of the 5,010 entries: AST-style calls, parallel and multiple calls across three languages, the live user-contributed functions, and irrelevance detection. This is where a model shows whether it nails the mechanics of tool calling.

| Run | Non-live | Live | Irrelevance |
|---|---|---|---|
| Mac mini `qwen4-35b-a3b-nvfp4`, thinking on | 85.17% | 77.35% | 74.13% |
| `qwen3-small` (NRP gateway) | 86.40% | 79.79% | 77.65% |
| `deepseek-v4-flash` (NRP gateway) | 83.48% | 75.94% | 74.60% |
| `glm-5` (NRP gateway) | 88.19% | 80.16% | 70.97% |
| `qwen4-35b-a3b` (NRP gateway) | 84.44% | — | — |

glm-5 tops both calling-accuracy families but has the fleet's worst irrelevance detection so far — it would rather call a tool than admit none applies. The NRP gateway's `qwen4-35b-a3b` lands within a point of the same weights on the Mac mini (85.17% non-live), a nice cross-platform consistency check.

*Rows for the five NRP gateway models land as their runs complete overnight.*

### Multi-turn and memory: the agentic score

Multi-turn (30% of the core overall) re-executes the model's calls against the same simulated APIs the ground truth uses and compares the conversation state turn by turn; memory (40%) checks exact answers written through and read back from key-value, vector and recursive-summarization backends.

| Run | Multi-turn |
|---|---|
| `qwen3-small` (NRP gateway) | 62.25% |
| `deepseek-v4-flash` (NRP gateway) | 52.75% |

For scale, on the official snapshot qwen3-small lands between Claude Sonnet 4.5 (61.37%) and Gemini 3 Pro (63.12%), ahead of GPT-4.1 (38.88%) — from a 27B model at 4.8 s mean per-call latency. deepseek-v4-flash beats its own official predecessor DeepSeek-V3.2-Exp (37.38%) by 15 points and GPT-5.2 (28.12%) by 25.

### Same weights, different serving: NRP versus the Mac mini

*Run in progress.*

### Thinking on versus off

*Run in progress.*

### Latency and throughput

*Run in progress.*

## Takeaways

*To be written once the runs land.*

## Reproducibility

The harness is the official `bfcl` package from the Gorilla repository, checked out at commit `f7cf735` — the same checkpoint the official leaderboard page names for reproducing its results. The seven model registrations are the only additions: two small handler modules (an NRP gateway handler and an Ollama handler with its thinking-off variant) plus their model-config entries, all in [zonca/bfcl-ai-fleet](https://github.com/zonca/bfcl-ai-fleet) together with the run scripts, raw results and analysis. BFCL's code and data are Apache 2.0.
