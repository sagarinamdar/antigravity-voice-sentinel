# Antigravity Voice Sentinel

[![CI Verification](https://github.com/sagarinamdar/antigravity-voice-sentinel/actions/workflows/ci.yml/badge.svg)](https://github.com/sagarinamdar/antigravity-voice-sentinel/actions)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Speech-to-text prompting, concise summary reporting, and blocked-input stall alerts for Google Antigravity.

## Problem Statement

Agentic workflows stall silently when interactive tool prompts or human approval gates pause execution unnoticed. Naive idle timeouts produce false positives during legitimate background compilation or test execution.

**Antigravity Voice Sentinel** introduces a deterministic state machine that monitors subprocess lifecycle and prompt streaming to:
1. **Prevent false alerts** during active builds or long-running tool execution.
2. **Detect interactive prompts and approval gates** via self-canceling debounced stream analysis.
3. **Enable hands-free prompting** using lightweight phonetic normalization for technical voice input.
4. **Deliver condensed task summaries** through native desktop notifications.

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
- `src/stt/`: Lightweight speech phonetic normalizer (`engine.py`) converting voice transcriptions to agent syntax.
- `src/notifier/`: Summary extractor (`summary_extractor.py`) and cross-platform alert dispatcher (`dispatcher.py`).
- `tests/`: Automated unit test suites with native test runners (`stallStateMachine.test.ts`, `test_stall_detector.py`).
- `assets/`: Demo walkthrough scripts and reference materials.
- `docs/`: State transition notes and design documentation.
-  - `plugin/`: Packaged Google Antigravity plugin bundle and manifest configuration.
- `scripts/`: Packaging and validation scripts for local builds and release checks.

## Quickstart

Run the TypeScript state machine verification suite (Node.js 22+):

```bash
node --experimental-strip-types --test tests/stallStateMachine.test.ts
```

Run the Python component test suite:

```bash
python -m pytest tests/test_stall_detector.py
```

## Related Work

- [enterprise-skill-architecture](https://github.com/sagarinamdar/enterprise-skill-architecture): Deterministic 3-File Skill governance, Dual-Pass Context Audit, and local-first ASAN verification (VPC/local-model compatible) for legacy C++ repositories.

## License

MIT License. See [LICENSE](LICENSE) for full text.
