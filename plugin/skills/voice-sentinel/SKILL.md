---
name: voice-sentinel
description: Use when normalizing spoken/dictated prompts (e.g. Win+H voice transcripts), analyzing noisy terminal/build output for blocked-input stalls or 3-line summaries, managing Voice Sentinel audio alert preferences, or speaking local TTS status briefings.
---

# Antigravity Voice Sentinel

Antigravity Voice Sentinel exposes local, zero-egress voice prompt normalization, blocked-input stall detection, 3-line summary generation, and local Windows/macOS/Linux TTS status alerts via MCP tools and lifecycle hooks.

## Available MCP Tools (`antigravity-voice-sentinel_sentinel`)

1. **`normalize_voice_prompt(raw_text)`**:
   - Converts dictated speech transcripts into clean technical commands and identifiers (e.g. `pie test` -> `pytest`, `cmake dash b` -> `cmake -B`, `unique pointer` -> `std::unique_ptr`), removing stutters and fillers.
   - Pair seamlessly with Windows voice typing (`Win+H`) or pasted voice notes.
2. **`analyze_stream_status(log_text)`**:
   - Runs `StallDetector` and `extract_actionable_summary` to separate active compilation (`BUSY_EXECUTING`) from true blocked-input gates (`BLOCKED_WAITING_USER`) and produces a compact 3-line summary card.
3. **`speak_status_alert(message, rate=-1, volume=85)`**:
   - Speaks a concise status/action update locally via `Microsoft Zira Desktop` on Windows (`say` on macOS, `spd-say`/`espeak` on Linux) without external network calls.
4. **`configure_voice_sentinel(auto_speak_on_stop, auto_speak_on_blocked, rate, volume)`**:
   - Reads or updates persistent preferences in `PLUGIN_DATA/config.json`.
   - Use this to enable/disable automatic spoken alerts when an agent stalls or finishes a turn.
5. **`get_sentinel_events(limit=10)`**:
   - Reads the bounded recent event log captured by Voice Sentinel lifecycle hooks (`SessionStart`, `PostToolUse`, `Stop`).

## Local CLI Usage

Users can also invoke Voice Sentinel directly from a terminal inside the plugin directory:

```powershell
python bin/voice_sentinel_cli.py normalize "um run pie test on dot py"
python bin/voice_sentinel_cli.py status --speak-test
```
