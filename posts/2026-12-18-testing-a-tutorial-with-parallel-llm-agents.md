---
title: "Testing a cloud tutorial end to end with three parallel LLM agents"
date: 2026-12-18
categories: [ai, llm, automation, documentation]
layout: post
description: "How I checked a Jetstream LLM tutorial from a fresh GPU VM with a small purpose-built agent harness, and why I did not use an AI coding CLI."
---

When the [Jetstream LLM tutorial](https://docs.jetstream-cloud.org/general/llm/) was refreshed
for Gemma 4 12B, a careful read-through was not enough. I wanted to know whether a reader with a
new cloud account, a fresh GPU virtual machine and no prior context could finish every step. I
ran the page end to end 14 times with an LLM agent, three runs in parallel at a time, and the
fixes are in the merge request
[Fix LLM tutorial issues found in live runs](https://gitlab.com/jetstream-cloud/jetstream2/docs/-/merge_requests/238).

This post is about the strategy: what one run does, why I built a small Python harness instead of
using an AI coding CLI, and how to read the reports. The earlier post on
[keeping interactive tutorials up to date with an orchestrator and AI subagents](./2026-11-03-keep-interactive-tutorials-up-to-date-with-subagents.md)
covers the browser-based variant; this one is terminal-only.

## A fresh machine, a frozen page, one tool

A tutorial is a program that runs on a fresh machine. The page assumes that package repositories
still have the expected versions, that no command stops to ask a question, and that every step
works in the state the previous one left behind. Those assumptions break silently on a new
machine: a port is already busy, `master` moved under the compiler flags, or a web interface
moved a menu. Reading the page cannot catch that, and a fixed shell test script only checks the
steps its author remembered.

Each of my runs had the same narrow setup:

- **A new virtual machine:** a fresh Ubuntu 24 `g3.medium` instance and floating IP, deleted
  after the run. No leftover files, cached packages or open ports.
- **A frozen snapshot of the page:** the rendered Markdown is the only prompt, identical for
  every run in a round.
- **One tool, bash over SSH:** each command starts a fresh non-interactive login shell on the
  remote machine. No editor, browser or local filesystem access; output is clipped.
- **Hard limits and a structured report:** capped turns and tokens, low temperature, and a final
  report listing blockers, confusing or incorrect instructions, and suggested fixes.
- **Three runs in parallel:** independent instances expose timing flakiness and differences
  between runs without a large budget.

The agent behaves like a careful reader who follows the page literally and records the error
when something fails. It is not a replacement for human review: it does not judge whether the
tutorial is good, and it cannot publish anything. It is a reader simulator that produces an
evidence trail of commands and outputs.

The harness is one Python file of about 400 lines using only the standard library and `ssh`. I
ran a hosted Qwen 3 model on the NRP endpoint, with the API key read from the environment and
never logged. The code and a report recovery script are in a
[gist](https://gist.github.com/zonca/75e50c854a5ede3ad5d003d3c6ffc7b3).

## Why not an AI coding CLI?

OpenCode, Claude Code, Codex and Gemini CLI already run commands and read files, so why
reinvent the loop? Because the tutorial, not the agent, is the thing under test.

- **No extra variables.** A coding CLI arrives with a system prompt and tools tuned for editing
  a repository, loads project configuration and changes behavior between releases. With a custom
  loop the prompt is the page, there is one tool, and the model settings and every request and
  command output are logged.
- **Clean placement.** A local CLI needs a shell on the remote machine plus access to local
  files the tutorial never mentions. A CLI installed inside the VM changes the environment under
  test, needs credentials on an ephemeral machine, and adds setup a reader does not perform. The
  harness keeps the boundary at SSH.
- **Least privilege.** The agent must not edit the page, browse the web or touch anything
  outside its instance. The harness enforces that in code: one bash call per turn, no editor or
  browser, `reboot` and `shutdown` blocked, and an identical command refused after two repeats.

None of this makes an AI coding CLI a bad tool. It is the right choice for editing a codebase or
when the agent needs a browser. Here the tutorial is a terminal session, so one controlled
read-and-execute path is what I wanted. The Open WebUI browser steps were checked separately
with Playwright on a fresh database, because a terminal-only agent cannot click through settings
and should not pretend it did.

## Freeze the page, never pass hints

After a round I fix the page, render a new snapshot and start the next round from that fixed
text. I never tell the new agent what broke or what changed: a hint lets it skip the exact
confusion the next reader will hit. Three parallel runs are useful because agents are not
deterministic; in one round two instances succeeded while the third hit a stuck port or a
missing library path.

## What the runs found

Mostly ordinary maintenance problems that only appear when the whole chain runs:

- Building the latest llama.cpp failed under the tutorial's compiler, so the page pins a working
  release.
- The systemd unit needed the right user and a restart delay, and the server had to bind to
  localhost behind Caddy.
- A test server from an earlier step still held the port, and an editor command failed with
  `Error opening terminal: unknown.` because the harness has no TTY.
- Open WebUI 0.14 put the OpenAI-compatible connection flow under Settings then Connections,
  with a verification dialog the old instructions did not describe.
- Memory use, KV cache savings and token rates in the prose were refreshed from the GPU node.

## A report is a lead, not a verdict

The agent is fallible in both directions, so every claim gets checked before changing the page.
One agent said `sensible-editor` was missing when the real issue was the missing terminal;
another claimed "Verify Connection" routed to the wrong endpoint, which the Playwright check did
not confirm. The harness also needed robustness around non-UTF-8 SSH output, empty model
responses and truncated reports, recovered from the saved log. A test run must treat its own
infrastructure as suspect and separate "the tutorial failed" from "the harness failed".

## What I would reuse

1. Test from a fresh environment, because that is what matches the reader.
2. Freeze the text under test and never pass hints between rounds.
3. Give the agent the smallest tool for the job and deny everything else.
4. Use a custom loop for checking a document; use an AI coding CLI for a codebase or a browser.
5. Run three copies in parallel, and verify every report before editing.

The fixes are in
[Fix LLM tutorial issues found in live runs](https://gitlab.com/jetstream-cloud/jetstream2/docs/-/merge_requests/238),
and the live page is the canonical
[Deploy a ChatGPT-like LLM service on Jetstream](https://docs.jetstream-cloud.org/general/llm/).
