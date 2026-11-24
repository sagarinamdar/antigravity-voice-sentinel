#!/usr/bin/env python3
"""
Antigravity Lifecycle Hook Handler for Voice Sentinel (`SessionStart`, `PostToolUse`, `Stop`).
Reads JSON hook context from stdin, logs compact state cards, and optionally dispatches
non-blocking local TTS alerts when configured by the user.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from sentinel_runtime import (  # noqa: E402
    AlertDispatcher,
    AgentState,
    analyze_log_stream,
    append_event,
    load_config,
    resolve_data_dir,
    speak_local,
)


def handle_hook_event(event_name: str, payload: dict[str, Any], data_dir: Path) -> dict[str, Any]:
    """Processes an Antigravity lifecycle hook payload and returns valid JSON output."""
    cfg = load_config(data_dir)
    conv_id = str(payload.get("conversationId", "unknown"))

    if event_name == "SessionStart":
        append_event(
            data_dir,
            {
                "event": "SessionStart",
                "conversationId": conv_id,
                "modelName": payload.get("modelName", ""),
            },
            max_retained=cfg.max_events_retained,
        )
        return {}

    if event_name == "PostToolUse":
        tool_call = payload.get("toolCall") or {}
        tool_name = str(tool_call.get("name", ""))
        tool_error = str(payload.get("error", "") or "")
        if tool_error:
            analysis = analyze_log_stream(tool_error)
            append_event(
                data_dir,
                {
                    "event": "PostToolUse",
                    "conversationId": conv_id,
                    "tool": tool_name,
                    "detector_state": analysis["detector_state"],
                    "summary": analysis["summary"],
                },
                max_retained=cfg.max_events_retained,
            )
            if cfg.auto_speak_on_blocked and analysis["detector_state"] == AgentState.BLOCKED_WAITING_USER.value:
                dispatcher = AlertDispatcher(enable_audio=True)
                phrase = dispatcher.get_audio_speech_phrase(analysis["summary"])
                speak_local(phrase, cfg.voice_name, cfg.rate, cfg.volume, async_mode=True)
        return {}

    if event_name == "Stop":
        reason = str(payload.get("terminationReason", "NO_TOOL_CALL"))
        error_msg = str(payload.get("error", "") or "")
        continuation_active = bool(payload.get("continuationActive", False))
        append_event(
            data_dir,
            {
                "event": "Stop",
                "conversationId": conv_id,
                "terminationReason": reason,
                "error": error_msg,
            },
            max_retained=cfg.max_events_retained,
        )
        # Speak concise local alert only when user enabled auto_speak_on_stop
        if cfg.auto_speak_on_stop and not continuation_active:
            if error_msg or reason == "ERROR":
                phrase = f"Antigravity stopped with an error: {error_msg[:120] or reason}."
            else:
                phrase = "Antigravity task turn completed and is ready for your review."
            speak_local(phrase, cfg.voice_name, cfg.rate, cfg.volume, async_mode=True)
        return {}

    return {}


def main() -> int:
    parser = argparse.ArgumentParser(description="Antigravity Voice Sentinel Hook Runner")
    parser.add_argument("--event", required=True, choices=["SessionStart", "PostToolUse", "Stop"])
    parser.add_argument("--data-dir", default=None)
    args = parser.parse_args()

    raw_stdin = sys.stdin.read() if not sys.stdin.isatty() else ""
    try:
        payload = json.loads(raw_stdin) if raw_stdin.strip() else {}
    except json.JSONDecodeError:
        payload = {}

    data_dir = resolve_data_dir(args.data_dir)
    response = handle_hook_event(args.event, payload, data_dir)
    sys.stdout.write(json.dumps(response) + "\n")
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
