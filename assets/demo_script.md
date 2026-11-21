# 60-Second Demo Walkthrough: Antigravity Voice Sentinel

This walkthrough demonstrates Human-in-the-Loop latency elimination during agentic development.

## Timeline

- **00:00 - 00:15 (Subprocess Immunity)**:
  Agent triggers a multi-minute compilation (cmake --build .).
  Silence timers are muted. Zero false alerts while the build is progressing.

- **00:15 - 00:30 (Approval Prompt Detection)**:
  Agent finishes build and asks: Proceed with deploying refactored binary to staging? [y/N].
  Debounce window validates the stream has paused, then alerts the engineer via desktop notification.

- **00:30 - 00:45 (Hands-Free Voice Prompt Injection)**:
  Developer speaks approval: Yes proceed and run validation suite.
  Audio normalizer maps speech tokens and injects the response directly into the agent input.

- **00:45 - 01:00 (Structured Completion Summary)**:
  Task finishes. Sentinel extracts the final status and delivers a concise one-line audio summary.
