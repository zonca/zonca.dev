---
title: "Testing a cloud tutorial end to end with three parallel LLM agents"
date: 2026-12-18
categories: [ai, llm, automation, documentation]
layout: post
description: "How I checked a Jetstream LLM tutorial from a fresh GPU VM with a small purpose-built agent harness, and why I did not use an AI coding CLI."
---

When the [Jetstream LLM tutorial](https://docs.jetstream-cloud.org/general/llm/) was refreshed
for Gemma 4 12B, I wanted more evidence than a careful read-through. I wanted to know whether a
reader with a brand new cloud account, a fresh GPU virtual machine and no prior context could
actually finish every step. Over a series of rounds I ran the page end to end 14 times with an
LLM agent, three runs in parallel at a time, and the resulting fixes are in the merge request
[Fix LLM tutorial issues found in live runs](https://gitlab.com/jetstream-cloud/jetstream2/docs/-/merge_requests/238).

This post is about the testing strategy rather than the individual fixes: how the runs were set
up, what an LLM agent can and cannot tell you, and why I wrote a small Python harness instead of
installing an AI coding CLI on the machine. The earlier post on
[keeping interactive tutorials up to date with an orchestrator and AI subagents](./2026-11-03-keep-interactive-tutorials-up-to-date-with-subagents.md)
covers the browser-based variant; this one is the terminal-only case.

## A tutorial is a program that runs on a fresh machine

The LLM tutorial is a sequence of shell commands on a new Ubuntu instance: install packages,
build a server, configure a systemd unit, open a port, install a web interface and put it behind
HTTPS. Each line assumes that a package repository still has the expected version, that a command
does not stop to ask a question, and that the next step works in the state the previous one left
behind.

Those assumptions fail silently, and they fail on fresh machines. A tutorial that works on the
author's laptop can break because a fixed port is already in use, because `master` moved under
the compiler flags, or because a web interface changed where a menu lives. Reading the page
cannot catch any of that, and a fixed shell test script only checks the steps the author
remembered to write down. The interesting failures are exactly the ones nobody thought to test.

## Why a literal LLM agent

The job of the agent is to behave like a careful reader who follows the page literally. It gets
the page, a shell on a fresh machine and nothing else. It runs the commands in order, reads the
output, and when something fails it records the failing command, the error and what could have
made the instruction clearer. That finds two different classes of problem: a broken environment
or version drift, and prose that is technically correct but ambiguous enough to send a reader down
the wrong path.

I do not treat this as a replacement for human review. The agent is not judging whether the
tutorial is pedagogically good, and it is not allowed to publish or merge anything. It is a
reader simulator that produces evidence: the commands actually run, their output, and a final
report. Those evidence trails are the useful part.

## What one run looks like

The experiment needs a clean environment and a narrow interface:

- **A new virtual machine per run.** Create a fresh Ubuntu 24 `g3.medium` instance and a
  floating IP, wait for SSH, and delete both at the end. This reproduces the first part of the
  tutorial for a new user: no leftover files, no cached package, no open port.
- **A frozen snapshot of the page.** The page is rendered once to Markdown and that file is the
  only prompt. The document does not move under the run, and two runs see exactly the same text.
- **One tool: bash over SSH.** Each command starts a fresh non-interactive login shell on the
  remote machine. There is no editor, no browser and no local filesystem access. Output is
  clipped so a large build log does not overflow the context.
- **Hard limits and a structured ending.** The loop caps turns and output tokens, uses a low
  sampling temperature, and asks for a report with three sections: blockers, confusing or
  incorrect instructions, and suggested fixes.
- **Parallelism.** Three runs start at the same time on three independent instances. That is
  enough to expose timing flakiness and differences in model behavior without burning a large
  budget on repetitions.

The harness itself is a single Python file of about 400 lines that talks to an OpenAI-compatible
API. I ran a hosted Qwen 3 model on the NRP endpoint, with the API key read from the environment
and never written to the logs or the repository. The code is public in a
[gist with the harness and report recovery script](https://gist.github.com/zonca/75e50c854a5ede3ad5d003d3c6ffc7b3),
with a short README; it needs only the Python standard library and `ssh`.

## Why not an AI coding CLI?

This is the question I get most often, and it is a fair one. OpenCode, Claude Code, Codex and
Gemini CLI are already good at running commands and reading files, so why reinvent the loop?

The short answer is that the tutorial, not the agent, is the thing under test. A coding CLI is
built for editing a repository: it arrives with a system prompt and tools tuned for that job, it
loads project configuration, and its behavior changes with every release. That is useful when
you want a coding assistant, but it adds variables that have nothing to do with the page a reader
will see. With the custom harness the prompt is the page, the tool list is one bash call,
every request and command output is written to a JSON log, and the model settings and limits are
logged with the run.

There is also a placement problem. If the CLI runs locally, its shell needs access to the remote
machine and to local files that the tutorial never mentions. If it is installed inside the VM, it
changes the environment the tutorial is supposed to be tested in, needs its own credentials on an
ephemeral machine, and adds setup steps that a reader does not perform. The harness keeps that
boundary clean: the local process speaks to the API and to SSH, and the agent only sees the
remote shell the tutorial describes.

Least privilege is the third reason. The testing agent should not edit the page, browse the web
or delete resources outside its instance. Those capabilities are denied by construction, not by
asking the model nicely in a prompt. Two small guards turned out to be important too: block
`reboot`, `shutdown` and the other ways to corrupt a run, and refuse a command after the same
line has been retried twice. A coding CLI can often auto-approve more than that by default.

None of this makes an AI coding CLI a bad tool. It is the right choice when the work is editing a
codebase, or when the agent needs a browser or multimodal input. For this test the core of the
tutorial is a terminal session, and the value is in having exactly one controlled read-and-execute
path. The web interface steps were checked separately with a Playwright script on a fresh
database, because a terminal-only agent cannot click through the Open WebUI settings dialog and
should not pretend that it did. When I needed browser interaction in the browser-based tutorials,
I used subagents with explicit capabilities as described in the earlier post.

## Freeze what you are testing, and never pass hints

After a round produces reports and I fix the page, I render a new snapshot and start the next
round from that fixed text. I do not tell the new agent what broke last time or what was just
changed. If the instructions are now unambiguous, the agent should succeed without knowing the
history; a hint lets it skip the exact confusion the next reader will hit. The messages to the
agent are just the page.

Three parallel runs are useful precisely because agents are not deterministic. Even at a low
temperature, command timing, network hiccups and interpretation of an ambiguous sentence vary.
In one round two instances succeeded while the third exposed a stuck port or a missing library
path. If I had run only one agent I might have seen a clean report and moved on, or spent a day
chasing an environment artifact that appeared only once.

## What the runs actually found

Most findings were ordinary maintenance problems that only appear when the whole chain is
executed:

- Upstream version drift: building the latest llama.cpp failed under the compiler installed by
  the tutorial, so the page now pins a release that works and documents why.
- Service details: the systemd unit needed the right working user and a restart delay, and the
  server had to bind to localhost behind Caddy rather than every interface.
- Environment assumptions: a test server from an earlier step still held the port, and a command
  that opened an editor stopped with "Error opening terminal: unknown." because the harness has
  no TTY.
- Web interface drift: Open WebUI 0.14 moved the OpenAI-compatible connection flow to Settings
  then Connections, with a verification dialog that the old instructions did not describe.
- Numbers that had aged: memory use, KV cache savings and token rates in the prose were
  refreshed from what the GPU node actually reported during a run.

## A report is a lead, not a verdict

The agent is fallible in both directions, so every claim goes through a quick verification before
it changes the page. A few examples from these rounds: an agent reported that `sensible-editor`
was missing, when the real problem was that the harness gave the command no terminal; another
claimed that "Verify Connection" routed to the wrong endpoint, which the Playwright check did not
confirm; and one suggested enabling an API feature that turned out to be unnecessary. All of
those were artifacts of the simplified environment or of a misinterpretation, not documentation
defects.

The harness also had to become robust enough to keep the evidence. Non-UTF-8 bytes in SSH output
killed one run until the SSH helper decoded with replacement; an empty model response needed one
retry with thinking disabled; a gateway 502 truncated a final report, which I recovered from the
saved log with a small script. The lesson is not that the model is unreliable. It is that a
testing run has to treat its own infrastructure as suspect, keep a log of every tool call and
output, and separate "the tutorial failed" from "the harness failed".

## What I would reuse

The portable parts of this setup are not about Jetstream or about a particular model:

1. Test from a fresh environment, because that is the only one that matches the reader.
2. Freeze the text under test and treat each run as a fresh experiment, with no hints.
3. Give the agent the smallest tool that matches the task, and deny everything else.
4. Use a custom loop when the subject is a document and you need a controlled reader; use an AI
   coding CLI when the subject is a codebase or a browser UI.
5. Run at least three copies in parallel to separate a real defect from a one-off flake.
6. Verify every report before editing, and keep the raw logs as the source of truth.

The fixes from the final round are in
[Fix LLM tutorial issues found in live runs](https://gitlab.com/jetstream-cloud/jetstream2/docs/-/merge_requests/238),
and the live page is the canonical
[Deploy a ChatGPT-like LLM service on Jetstream](https://docs.jetstream-cloud.org/general/llm/).
