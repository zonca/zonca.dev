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

- **Single-turn** (13 categories, deterministic scoring): simple, multiple, parallel and parallel-multiple calls in Python, Java and JavaScript, plus "live" functions contributed by real users and irrelevance detection. These are graded by AST matching against the reference calls — no judge, no opinion, no execution.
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

*Status (Dec 18, 14:30 PT): all five NRP gateway models, the Mac mini thinking-on run, and the Mac mini thinking-off single-turns and multi-turn are complete; only the thinking-off memory family is still running. Every number below is final except where marked.*

### Core overall (the headline)

The like-for-like metric: 10% non-live + 10% live + 10% irrelevance + 30% multi-turn + 40% memory, recomputed identically for my models and the official snapshot (web search excluded, since I do not run it).

| Run | Core overall |
|---|---|
| `glm-5` (NRP gateway) | **76.63%** |
| Claude Opus 4.5 (official) | 75.33% |
| `qwen3-small` (NRP gateway) | 74.97% |
| `deepseek-v4-flash` (NRP gateway) | 70.97% |
| Claude Sonnet 4.5 (official) | 70.03% |
| `qwen4-35b-a3b` (NRP gateway) | 69.79% |
| `qwen3` (NRP gateway) | 69.25% |
| Mac mini `qwen4-35b-a3b-nvfp4`, thinking on | 68.89% |
| GLM-4.6 thinking (official) | 68.02% |
| Gemini 3 Pro Preview (official) | 65.41% |
| GPT-5.2 (official) | 49.93% |

The headline result: **glm-5 beats Claude Opus 4.5 on the like-for-like categories** — 76.63% vs 75.33% — with the best memory score of anything I measured, mine or official (85.81%, twelve points above Opus). qwen3-small, the compact 27B model on the free community gateway, lands within half a point of Opus and ahead of Claude Sonnet 4.5, GLM-4.6 and every GPT. deepseek-v4-flash edges past Sonnet as well. Every model in my fleet clears GPT-5.2 by nearly 19 points.

### Single-turn core

3,641 of the 5,010 entries: AST-style calls, parallel and multiple calls across three languages, the live user-contributed functions, and irrelevance detection. This is where a model shows whether it nails the mechanics of tool calling.

| Run | Non-live | Live | Irrelevance |
|---|---|---|---|
| `glm-5` (NRP gateway) | 88.19% | 80.16% | 70.97% |
| `qwen3-small` (NRP gateway) | 86.40% | 79.79% | 77.65% |
| `qwen3` (NRP gateway) | 85.44% | 75.35% | 74.91% |
| Mac mini `qwen4-35b-a3b-nvfp4`, thinking on | 85.17% | 77.35% | 74.13% |
| `qwen4-35b-a3b` (NRP gateway) | 84.44% | 77.05% | 75.96% |
| `deepseek-v4-flash` (NRP gateway) | 83.48% | 75.94% | 74.60% |
| Mac mini `qwen4-35b-a3b-nvfp4`, thinking off | 74.58% | 73.43% | 74.34% |

glm-5 tops both calling-accuracy families but has the fleet's worst irrelevance detection — it would rather call a tool than admit none applies. The most striking row is the last one: the same Mac mini weights with thinking off lose 10.6 points on non-live and 3.9 on live compared to thinking on, while irrelevance is unchanged. Thinking mode, not the weights, is doing the mechanical work.

### Multi-turn and memory: the agentic score

Multi-turn (30% of the core overall) re-executes the model's calls against the same simulated APIs the ground truth uses and compares the conversation state turn by turn; memory (40%) checks exact answers written through and read back from key-value, vector and recursive-summarization backends.

| Run | Multi-turn | Memory |
|---|---|---|
| `glm-5` (NRP gateway) | 61.25% | **85.81%** |
| `qwen3-small` (NRP gateway) | 62.25% | 79.78% |
| Mac mini `qwen4-35b-a3b-nvfp4`, thinking on | 59.00% | 68.82% |
| `qwen4-35b-a3b` (NRP gateway) | 55.12% | 73.76% |
| `deepseek-v4-flash` (NRP gateway) | 52.75% | 79.35% |
| `qwen3` (NRP gateway) | 49.62% | 76.99% |
| Mac mini `qwen4-35b-a3b-nvfp4`, thinking off | 45.62% | — |

For scale on the official snapshot: glm-5's multi-turn (61.25%) sits right at Claude Sonnet 4.5 (61.37%) — though a tier below its own official predecessor GLM-4.6 (68.00%) and Opus (68.38%) — while its memory score beats everything official by twelve points. qwen3-small's multi-turn lands between Sonnet 4.5 and Gemini 3 Pro (63.12%), ahead of GPT-4.1 (38.88%), from a 27B model. deepseek-v4-flash beats its official predecessor DeepSeek-V3.2-Exp (37.38%) by 15 points and GPT-5.2 (28.12%) by 25. Every fleet model's memory score clears the best official candle (Opus, 73.76%) except the two qwen4-35b-a3b variants, which tie (NRP gateway, exactly 73.76%) or trail (Mac mini, 68.82%).

### Same weights, different serving: NRP versus the Mac mini

The full comparison, same qwen4-35b-a3b weights both sides:

| | NRP gateway | Mac mini, nvfp4 + thinking on |
|---|---|---|
| Non-live | 84.44% | 85.17% |
| Live | 77.05% | 77.35% |
| Irrelevance | 75.96% | 74.13% |
| Multi-turn | 55.12% | 59.00% |
| Memory | 73.76% | 68.82% |
| **Core overall** | **69.79%** | **68.89%** |

Single-turn accuracy is within half a point either way — serving stack and 4-bit quantization barely move tool-calling mechanics. The interesting split is agentic: the Mac mini is four points better on multi-turn state tracking, while the gateway is five points better on memory. The Mac mini serves a 32K context, and the memory family's prerequisite conversations are the longest in the benchmark — the same context limit that rules out some multi-turn long-context entries for it plausibly costs it here. One point of core overall apart: for tool use, the model matters, the serving stack mostly does not.

### Thinking on versus off

The single-turn and multi-turn verdicts are in (Mac mini, same weights and quantization):

| | Thinking on | Thinking off |
|---|---|---|
| Non-live | 85.17% | 74.58% |
| Live | 77.35% | 73.43% |
| Irrelevance | 74.13% | 74.34% |
| Multi-turn | 59.00% | 45.62% |

Thinking mode is worth **10.6 points on non-live call accuracy** and 3.9 on live, with irrelevance unchanged — and the gap widens as the task gets more agentic: **13.4 points on multi-turn** state tracking. Reasoning effort is where the mechanical tool-calling ability lives for these weights, and it counts for still more when the model has to keep track of a running conversation. The memory comparison lands when that final family finishes. Single-turn latency is essentially unchanged by thinking mode (8.5 s on, 8.8 s off mean per call): the nvfp4 model thinks fast, it just thinks better.

### Latency and throughput

Mean per-call latency over the full runs, measured inside my own serving stacks (gateway queuing included, so it is what an agent actually experiences):

| Run | Mean per-call latency |
|---|---|
| `qwen3-small` (NRP gateway) | 5.1 s |
| `deepseek-v4-flash` (NRP gateway) | 8.9 s |
| `qwen4-35b-a3b` (NRP gateway) | 11.3 s |
| `glm-5` (NRP gateway) | 11.6 s |
| Mac mini, thinking off (memory still running) | 18.5 s |
| `qwen3` (NRP gateway) | 19.2 s |
| Mac mini, thinking on | 20.5 s |

The compact qwen3-small is simultaneously the fleet's most accurate and its fastest — an unusual combination. The slow rows have separate causes: qwen3 thinks at `xhigh` reasoning effort by default on the gateway, and both Mac mini means are pulled up by long agentic entries — a multi-turn conversation is many calls long even when each call is fast.

## Takeaways

*Complete except the Mac mini thinking-off memory family, still running.*

- **glm-5 beats Claude Opus 4.5 on the like-for-like core overall** (76.63% vs 75.33%), driven by the best memory score of anything I measured, official models included (85.81%). Its weakness is real too: the worst irrelevance detection in the fleet — it would rather call a tool than admit none applies.
- **The free community gateway models compete with the frontier on tool use.** Every model in my fleet clears GPT-5.2 by nearly 19 points; the compact, free-to-use qwen3-small lands within half a point of Opus and ahead of Claude Sonnet 4.5.
- **The flagship is not the best tool caller in its own family.** qwen3 — the gateway's flagship, thinking at `xhigh`, 19.2 s per call — scores 69.25%, six points behind the compact qwen3-small at 74.97% and 5.1 s. Bigger and slower is not better at tool use here.
- **Thinking mode is worth 10.6 points of call accuracy and 13.4 of multi-turn state tracking** on the same Mac mini weights (non-live: 85.17% on, 74.58% off; multi-turn: 59.00% on, 45.62% off) at unchanged single-turn latency. Reasoning effort, not the weights, does the mechanical work — and the longer the conversation, the more it matters.
- **Serving stack and quantization barely move the result**: the same weights score within one core-overall point through the NRP gateway and quantized to nvfp4 on a Mac mini. The one visible gap is memory (73.76% vs 68.82%), consistent with the Mac mini's 32K context against the benchmark's longest prerequisite conversations.
- **A benchmark harness is itself software, and it had a bug.** The colon in Ollama's `qwen4:35b-a3b-nvfp4` name broke the execution of every Mac mini multi-turn call until I fixed the harness's identifier sanitization (documented, with the fix, in the repo's run log). Reproducibility is what made catching it possible: the same categories scored normally through the NRP runs flagged the anomaly.

## Reproducibility

The harness is the official `bfcl` package from the Gorilla repository, checked out at commit `f7cf735` — the same checkpoint the official leaderboard page names for reproducing its results. The local additions on top of it are the seven model registrations (two small handler modules, an NRP gateway handler and an Ollama handler with its thinking-off variant, plus their model-config entries) and one bug fix to the multi-turn execution naming so model names containing a colon work — everything is in [zonca/bfcl-ai-fleet](https://github.com/zonca/bfcl-ai-fleet) together with the run scripts, raw results, the dated run log and the analysis. BFCL's code and data are Apache 2.0.
