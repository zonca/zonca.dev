---
title: "Gemma 4 12B on the Berkeley Function Calling Leaderboard: seventh on multi-turn tool use"
date: '2026-12-15'
categories: [ai, llm, jetstream]
layout: post
image: img/gemma4-12b-bfcl-scores.png
description: "I ran the Berkeley Function Calling Leaderboard V4 on Gemma 4 12B, served from llama.cpp on a 10 GB A100 slice and from vLLM on NRP. Per-category scores against 109 leaderboard entries, a calibration control with Qwen3-8B, and an 18 point gap between the two serving stacks on parallel calls."
---

Tool calling is the line between a chat model and an agent. A model that can turn a sentence into
the right function call with the right arguments, keep that up across several turns, and stop and
ask when a call is missing a parameter, is a model you can put behind an agent loop. One that
cannot is a model that produces plausible text about calling a function.

The [Berkeley Function Calling Leaderboard](https://gorilla.cs.berkeley.edu/leaderboard.html)
(BFCL) is the reference public benchmark for this. Version 4 runs about a dozen categories with
different weights (Live 10%, Non-Live 10%, Irrelevance 10%, Multi Turn 30%, Agentic 40%) and
publishes every per-category number next to the overall score, which makes it possible to compare
one model honestly against another without buying API credits.

Gemma 4 12B is the model I have been deploying on small GPUs, so I ran BFCL V4's non-live,
irrelevance and multi-turn categories on it, on two completely different serving stacks, plus one
control model whose leaderboard scores are known. This post is the numbers.

![Berkeley Function Calling Leaderboard V4, non-live AST and multi-turn base, Gemma 4 12B against 13 leaderboard models](img/gemma4-12b-bfcl-scores.png)

## What was actually run

The harness is [bfcl-eval](https://pypi.org/project/bfcl-eval/) 2026.3.23, using its own test
cases and its own checkers, so the scores below are directly comparable to the published ones. I
ran eight categories, 1590 cases in total:

| Category | Cases | What it measures |
|---|---|---|
| simple_python | 400 | one call, Python-style arguments |
| simple_java | 100 | one call, Java-style arguments |
| simple_javascript | 50 | one call, JavaScript-style arguments |
| multiple | 200 | one call, chosen from several candidate functions in scope |
| parallel | 200 | 2 to 8 calls to the same function, in one response |
| parallel_multiple | 200 | 2 to 5 calls, drawn from several functions |
| irrelevance | 240 | correctly *not* calling a tool when no tool applies |
| multi_turn_base | 200 | multi-step conversations, recorded tool results fed back |

All of these are scored by AST comparison against a reference call (or against the recorded
conversation state, for multi-turn), with BFCL's own checker, not by an LLM judge.

What is *not* here matters too: I did not run the live categories (they need per-provider API
keys for the websites being called), web search, memory, format sensitivity, the agentic
categories, or the three other multi-turn subcategories (miss function, miss parameter, long
context). The agentic block alone is 40% of the V4 overall, so I do not report an overall score
for these runs. Everything below is category by category.

## The two serving stacks

The local stack is the one from my
[llama.cpp on Jetstream post](./2026-03-11-jetstream-llm-llama-cpp-review.md): a `g3.medium`
instance, which is a 10 GB MIG slice of an A100 (`GRID A100X-10C`) with 8 vCPUs and 30 GB of RAM.
The weights are `gemma-4-12b-it-Q4_K_M.gguf`, 7.1 GB, so the model plus a 32k context fits with
room to spare. llama.cpp is at commit `e0c4891` (December 2026), built with CUDA 12.5, running
`-ngl 99 -c 32768 -b 256 -ub 256`. Thinking is on, and llama.cpp constrains tool call output to
the JSON schema of the tool being called.

The remote stack is the NRP LLM service (`https://ellm.nrp-nautilus.io/v1`), which is an
OpenAI-compatible gateway in front of vLLM. The alias `gemma4-12b` resolves to
[google/gemma-4-12B-it-qat-w4a16-ct](https://huggingface.co/google/gemma-4-12B-it-qat-w4a16-ct),
the 4-bit weight-only quantized weights with a 262k context, and it does not return a separate
reasoning channel. Same model family, different quantization, different runtime, different
batching, different prompt handling.

Both runs used temperature 0.001. One harness detail cost me an hour and is worth recording: BFCL
sends no `max_tokens` in its OpenAI-compatible requests, and llama-server with `n_predict = -1`
then generates until the model stops. With thinking on that meant 30 to 40 seconds per case. I
patched the handler to send `max_tokens = 1024` from an environment variable and the rate went to
2.3 seconds per case on the simple categories.

## Results

Both stacks, same 1590 cases:

| Category | Cases | llama.cpp, Q4_K_M | NRP, vLLM w4a16 |
|---|---|---|---|
| simple_python | 400 | 92.75 | 92.50 |
| simple_java | 100 | 60.00 | 63.00 |
| simple_javascript | 50 | 68.00 | 60.00 |
| **simple average** | 550 | **73.58** | **71.83** |
| multiple | 200 | 94.00 | 93.50 |
| parallel | 200 | 58.50 | 76.50 |
| parallel_multiple | 200 | 76.50 | 80.50 |
| **Non-Live AST** | 1150 | **75.65** | **80.58** |
| irrelevance | 240 | 72.92 | 76.25 |
| multi_turn_base | 200 | 72.00 | 72.50 |

`Non-Live AST` is the official aggregate over the five non-live categories, with the simple
categories averaged over the three languages first.

Latency, over the 1390 single-turn cases (BFCL does not record per-case latency for multi-turn):
median 2.79 seconds and p95 11.10 seconds on llama.cpp, which is about 73 output tokens per
second on `simple_python`; median 4.68 seconds and p95 18.79 seconds on the NRP endpoint, about
44 tokens per second. The whole suite took 1.5 hours locally and 2.6 hours against NRP, which
runs on shared hardware and includes network time.

Two things stand out. The syntax side reproduces across stacks almost exactly: `simple_python`
differs by a quarter of a point, `multiple` by half a point. And the same weights score 18 points
*higher* on parallel calls when served by vLLM. The cause is visible in the responses: on
llama.cpp, 68 of the 200 parallel cases came back with a single call where the reference expected
two or more, against 31 of 200 on vLLM. llama.cpp constrains tool call arguments to the schema of
the function being called, and that constraint makes it far less likely to emit several calls at
once. I would take the vLLM number as the model's parallel score and read the llama.cpp one as a
limitation of that deployment.

## Where that places it among 109 models

The leaderboard publishes all of its numbers as
[data_overall.csv](https://gorilla.cs.berkeley.edu/data_overall.csv), 109 entries, which makes a
like for like comparison easy. The rows below are the function-calling entries for models you are
likely to have used, plus both Gemma 4 12B runs:

| Model | Non-Live AST | Multi Turn Base | Irrelevance | V4 overall |
|---|---|---|---|---|
| **Gemma 4 12B, vLLM** | **80.58** | **72.50** | **76.25** | not run |
| **Gemma 4 12B, llama.cpp** | **75.65** | **72.00** | **72.92** | not run |
| Claude Opus 4.5 | 88.58 | 81.00 | 84.72 | 77.47 |
| Claude Sonnet 4.5 | 88.65 | 69.00 | 86.61 | 73.24 |
| GLM-4.6 (thinking) | 87.56 | 74.50 | 84.96 | 72.38 |
| Gemini 3 Pro | 85.75 | 69.00 | 77.85 | 68.14 |
| Gemini 2.5 Flash | 84.96 | 41.50 | 93.67 | 56.24 |
| GPT-5.2 | 81.85 | 36.50 | 79.42 | 55.87 |
| xLAM-2-70b | 88.44 | 82.50 | 79.11 | 53.07 |
| Qwen3 32B | 88.77 | 56.00 | 76.37 | 48.71 |
| Qwen3 8B | 87.58 | 50.50 | 79.07 | 42.57 |
| Qwen3 30B A3B | 85.77 | 43.50 | 79.90 | 41.39 |
| Qwen3 14B | 84.94 | 39.00 | 81.94 | 41.03 |
| Mistral Small 2506 | 73.60 | 17.50 | 87.94 | 37.15 |
| Llama 3.3 70B | 88.02 | 26.00 | 53.53 | 31.90 |
| Gemma 3 12B | 79.44 | 6.50 | 70.29 | 30.43 |
| Gemma 3 27B | 87.17 | 16.50 | 73.67 | 29.47 |

Sorted by multi-turn, the column that separates agents from text generators:

- **Multi-turn base: 7th of 109.** Only three entries are clearly ahead: xLAM-2-70b (82.5),
  xLAM-2-32b (81.5) and Claude Opus 4.5 (81.0), the first two being Salesforce models built
  specifically for tool use. Then xLAM-2-8b (76.0), BitAgent-Bounty-8B (75.0) and GLM-4.6 (74.5),
  and then Gemma 4 12B at 72.0 and 72.5. That is ahead of Claude Sonnet 4.5 and Gemini 3 Pro
  (69.0 each), Qwen3 32B (56.0), GPT-5.2 (36.5), Llama 3.3 70B (26.0) and both Gemma 3 models
  (16.5 and 6.5).
- **Non-Live AST: 76th of 109** on vLLM, 80th on llama.cpp. This is the opposite picture: single
  call syntax is where the big models are strongest, and 81 points is mid field, just above
  Mistral Small 2506 (73.6) and Gemma 3 12B (79.4), and well below the 85 to 89 cluster of Qwen3,
  Llama 3.3 70B and the frontier models.
- **Irrelevance: 69th of 109** on vLLM, 81st on llama.cpp. Learning when *not* to call a tool is
  the weakest of the three; Gemini 2.5 Flash (93.67) and Mistral Small (87.94) are much better at
  holding back.

The generational jump is the headline. On the same benchmark, on the same kind of task, multi-turn
tool use goes from 16.5 for Gemma 3 27B to 72.0 for a model less than half its size. That is not a
benchmark artifact: Google's [own model card](https://huggingface.co/google/gemma-4-12B-it)
reports 69.0% average on the Tau2 agentic benchmark for Gemma 4 12B against 16.2% for Gemma 3 27B,
which is the same jump measured by a different suite.

Two caveats on the table. Gemma 3 has no native function-calling entry on the board, so its rows
are prompting-mode runs, while everything I ran is native tool calling. And the Qwen models I use
most are not on the board at all: there is no Qwen3 27B entry and no Qwen4 entry of any size, so
Qwen3 32B and Qwen3 30B A3B are the nearest proxies.

## Why I believe the numbers

A 12B model landing seventh on multi-turn tool use, ahead of Sonnet 4.5, is exactly the kind of
result that is usually a harness bug. I checked it three ways.

**A calibration control.** I ran Qwen3 8B Q4_K_M on the identical rig and compared against its
published function-calling row. On the syntax side the rig reproduces the leaderboard: non-live
85.75 against 87.58 published, with `multiple` 94.00 against 96.50, `parallel_multiple` 87.00
against 89.00, and `parallel` 86.00 against 92.00. Irrelevance came out 6.8 points optimistic
(85.83 against 79.07), and multi-turn 22 points pessimistic (28.50 against 50.50). So the rig is
slightly conservative on non-live, a bit generous on irrelevance, and it badly understates
multi-turn tool use for that model. If anything it penalises Gemma 4 as well, which makes the
multi-turn placement a floor rather than a ceiling.

**Cross-stack agreement.** The multi-turn score is 72.0 from llama.cpp with Q4_K_M weights and
72.5 from vLLM with the w4a16 QAT weights. Two runtimes, two quantizations, two prompt paths, one
result. The non-live aggregate moved 5 points between the stacks because of the parallel grammar
issue; multi-turn did not move at all.

**The cases themselves.** I re-scored `simple_python` with BFCL's own AST checker to be sure the
failures were real, and they are: disagreements like `human` against `Homo sapiens`, `single
room` against `Single`, `New York, NY` against `New York City, NY`. I also read a sample of the
multi-turn successes: they are genuine solves, a median of 7 tool calls per case and up to 17 in
the longest one, with the conversation state actually carried from turn to turn.

## Caveats worth keeping

- llama.cpp constrains tool call output to the function schema, so a llama.cpp run cannot emit
  syntactically invalid JSON. Leaderboard entries are not constrained that way. This flatters the
  llama.cpp syntax columns in kind, though the measured parallel deficit shows the constraint also
  costs points.
- The 1024 token cap is a real limit on long calls. One multi-turn case in each run failed with a
  tool call JSON cut mid string; with a larger cap that case would probably pass.
- Single run, temperature 0.001, no seeding. Expect a point or two of run to run noise.
- The NRP endpoint is shared infrastructure, so its latency numbers say more about the queue than
  about vLLM.

## What I take from it

For anything that needs an agent loop on a small GPU, Gemma 4 12B is now a reasonable default.
It fits in 7 GB of weights, it runs at 73 output tokens per second on a 10 GB A100 slice, and its
multi-turn tool use is better than most of the leaderboard, including models five times its size.
The weak spots are single-call syntax outside Python (60 to 63 on Java, 60 to 68 on JavaScript)
and parallel calls. If you need parallel calls, serve it with vLLM rather than llama.cpp: the same
weights gain 18 points there.

## Reproducing it

The only non-obvious step is registering a local OpenAI-compatible endpoint as a model in the
harness: add an entry to `bfcl_eval/constants/model_config.py` that uses
`OpenAICompletionsHandler` with `is_fc_model=True` and `underscore_to_dot=True`, then drive it
with the endpoint in the environment.

```bash
pip install bfcl-eval==2026.3.23
export BFCL_PROJECT_ROOT=$PWD/bfcl-work
export OPENAI_API_KEY=sk-local
export OPENAI_BASE_URL=http://127.0.0.1:8000/v1
CATEGORIES=simple_python,simple_java,simple_javascript,multiple,parallel,parallel_multiple,irrelevance,multi_turn_base
bfcl generate --model gemma-4-12b-q4km-FC --test-category $CATEGORIES --num-threads 4
bfcl evaluate --model gemma-4-12b-q4km-FC --test-category $CATEGORIES
```

If your server does not cap generation on its own, set `max_tokens` in the request handler as
described above, otherwise thinking models will run long on every case.
