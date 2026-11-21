# Antigravity Voice Sentinel

[![CI Verification](https://github.com/sagarinamdar/antigravity-voice-sentinel/actions/workflows/ci.yml/badge.svg)](https://github.com/sagarinamdar/antigravity-voice-sentinel/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

Speech-to-text prompting, concise summary reporting, and blocked-input stall alerts for Google Antigravity.

## Problem Statement

Agentic workflows stall when long-running tool runs or human approval gates pause execution unnoticed. Naive idle timeouts produce false positives during legitimate background compilation or test execution.

Antigravity Voice Sentinel introduces a deterministic state machine that monitors tool subprocess states and prompt streaming to:
1. Prevent false alerts during active builds or tool execution.
2. Detect interactive prompts and human approval gates via debounced streaming analysis.
3. Facilitate hands-free interaction using phonetic normalization for voice input.
4. Deliver condensed task completion summaries through native desktop alerts.

## Architecture

```mermaid
stateDiagram-v2
    [*] --> IDLE
    IDLE --> ACTIVE_STREAMING: TASK_STARTED
    ACTIVE_STREAMING --> SUBPROCESS_RUNNING: SUBPROCESS_STARTED
    SUBPROCESS_RUNNING --> ACTIVE_STREAMING: SUBPROCESS_EXITED
    ACTIVE_STREAMING --> STALL_DEBOUNCE: Approval Pattern Detected
    STALL_DEBOUNCE --> ACTIVE_STREAMING: Stream Output Resumed
    STALL_DEBOUNCE --> BLOCKED_ALERTED: Debounce Window Elapsed
    BLOCKED_ALERTED --> ACTIVE_STREAMING: USER_RESPONDED
    ACTIVE_STREAMING --> IDLE: TASK_COMPLETED
```

## Repository Structure

- `src/watcher/`: Deterministic state machine (`stallStateMachine.ts`, `stall_detector.py`) managing subprocess immunity and debounce windows.
- `src/stt/`: Lightweight speech phonetic normalizer (`engine.py`) converting common voice transcriptions to agent syntax.
- `src/notifier/`: Summary extractor (`summary_extractor.py`) and cross-platform alert dispatcher (`dispatcher.py`).
- `tests/`: Automated unit test suites with native test runners (`stallStateMachine.test.ts`, `test_stall_detector.py`).
- `assets/`: Demo walkthrough scripts and reference materials.

## Quickstart

Run state machine verification suite with Node.js 22+:

```bash
node --experimental-strip-types --test tests/stallStateMachine.test.ts
```

Run Python component test suite:

```bash
python -m pytest tests/test_stall_detector.py
```

## Related Work

- [enterprise-skill-architecture](https://github.com/sagarinamdar/enterprise-skill-architecture): Dual-pass deterministic governance, local-first ASAN verification and minimal-context governance (VPC/local-model compatible).
