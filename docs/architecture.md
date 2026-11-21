# Architecture: Antigravity Voice Sentinel

## Pipeline Overview

1. Developer Voice Stream -> Noise Suppression -> Technical Normalization -> Prompt Insertion.
2. IDE Agent Stream -> Stall State Machine -> 3-Line Summary Card -> Desktop Alert.

## State Transitions

- BUSY_EXECUTING: Stream contains active build markers (e.g. Building CXX object, CTest execution).
- BLOCKED_WAITING_USER: Stream hits input gate (Confirm Y/n, clarifying questions, permission checks).
- TASK_COMPLETED: Stream emits verification completion token.

## Latency & Privacy Bounds

- Latency target: Sub-400ms end-to-end voice-to-prompt turnaround.
- Audio privacy: Transient in-memory processing. No audio files persisted to disk.
- Data boundary: Local OS notification APIs. Zero telemetry egress.
