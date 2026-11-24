#!/usr/bin/env python3
"""
Antigravity Voice Sentinel Stdio MCP Server.

Zero-dependency JSON-RPC 2.0 MCP server exposing Voice Sentinel capabilities:
- normalize_voice_prompt
- analyze_stream_status
- speak_status_alert
- configure_voice_sentinel
- get_sentinel_events
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any, Final

sys.path.insert(0, str(Path(__file__).resolve().parent))

from sentinel_runtime import (  # noqa: E402
    DEFAULT_LIST_LIMIT,
    DEFAULT_SPEECH_RATE,
    DEFAULT_SPEECH_VOLUME,
    PLUGIN_NAME,
    PLUGIN_VERSION,
    analyze_log_stream,
    append_event,
    load_config,
    normalize_spoken_prompt,
    read_recent_events,
    resolve_data_dir,
    save_config,
    speak_local,
)

# ==============================================================================
# MCP Protocol Constants & Tool Definitions
# ==============================================================================

DEFAULT_PROTOCOL_VERSION: Final[str] = "2024-11-05"
SUPPORTED_PROTOCOL_VERSIONS: Final[frozenset[str]] = frozenset({
    "2024-11-05",
    "2025-03-26",
    "2025-06-18",
})

JSONRPC_INVALID_REQUEST: Final[int] = -32600
JSONRPC_METHOD_NOT_FOUND: Final[int] = -32601
JSONRPC_INVALID_PARAMS: Final[int] = -32602
JSONRPC_INTERNAL_ERROR: Final[int] = -32603


TOOL_DEFINITIONS: Final[list[dict[str, Any]]] = [
    {
        "name": "normalize_voice_prompt",
        "description": (
            "Normalize a spoken/dictated prompt into crisp developer syntax, "
            "converting phonetics (e.g. 'pie test' -> 'pytest', 'unique pointer' -> 'std::unique_ptr') "
            "and removing verbal fillers and stutters locally."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "raw_text": {
                    "type": "string",
                    "description": "Raw spoken prompt or voice transcript text.",
                }
            },
            "required": ["raw_text"],
        },
    },
    {
        "name": "analyze_stream_status",
        "description": (
            "Run StallDetector and SummaryExtractor on build or command logs to separate "
            "active compiles from real human-in-the-loop blocks and emit a 3-line summary card."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "log_text": {
                    "type": "string",
                    "description": "Terminal, compiler, or agent output stream text.",
                }
            },
            "required": ["log_text"],
        },
    },
    {
        "name": "speak_status_alert",
        "description": (
            "Speak a concise status notification aloud locally using Microsoft Zira Desktop "
            "(Windows SAPI) or OS TTS with zero network calls."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "message": {
                    "type": "string",
                    "description": "Short 1-2 sentence status or alert message to speak.",
                },
                "rate": {
                    "type": "integer",
                    "description": "Speech rate (-10 to 10; defaults to configured rate).",
                },
                "volume": {
                    "type": "integer",
                    "description": "Speech volume (0 to 100; defaults to configured volume).",
                },
            },
            "required": ["message"],
        },
    },
    {
        "name": "configure_voice_sentinel",
        "description": (
            "View or update persistent Voice Sentinel settings (auto_speak_on_stop, "
            "auto_speak_on_blocked, voice_name, rate, volume)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "auto_speak_on_stop": {"type": "boolean"},
                "auto_speak_on_blocked": {"type": "boolean"},
                "voice_name": {"type": "string"},
                "rate": {"type": "integer"},
                "volume": {"type": "integer"},
            },
        },
    },
    {
        "name": "get_sentinel_events",
        "description": "Retrieve recent Voice Sentinel lifecycle events and summary cards.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "limit": {
                    "type": "integer",
                    "description": "Maximum number of recent events to return (default 10).",
                }
            },
        },
    },
]


class VoiceSentinelMCPServer:
    """Handles MCP JSON-RPC requests cleanly using persistent PLUGIN_DATA storage."""

    def __init__(self, data_dir: Path) -> None:
        self.data_dir: Final[Path] = data_dir

    def handle_request(self, msg: dict[str, Any]) -> dict[str, Any] | None:
        msg_id = msg.get("id")
        method = msg.get("method")
        params = msg.get("params") or {}

        # Notifications carry no id and expect no reply
        if msg_id is None:
            return None

        if not isinstance(method, str):
            return self._error(msg_id, JSONRPC_INVALID_REQUEST, "Missing JSON-RPC method")

        try:
            if method == "initialize":
                req_ver = params.get("protocolVersion", DEFAULT_PROTOCOL_VERSION)
                proto = req_ver if req_ver in SUPPORTED_PROTOCOL_VERSIONS else DEFAULT_PROTOCOL_VERSION
                return self._result(msg_id, {
                    "protocolVersion": proto,
                    "capabilities": {
                        "tools": {"listChanged": False},
                    },
                    "serverInfo": {
                        "name": PLUGIN_NAME,
                        "version": PLUGIN_VERSION,
                    },
                })

            if method == "ping":
                return self._result(msg_id, {})

            if method == "tools/list":
                return self._result(msg_id, {"tools": TOOL_DEFINITIONS})

            if method == "tools/call":
                name = params.get("name", "")
                arguments = params.get("arguments") or {}
                return self._result(msg_id, self._dispatch_tool(name, arguments))

            if method == "resources/list":
                return self._result(msg_id, {"resources": []})

            return self._error(msg_id, JSONRPC_METHOD_NOT_FOUND, f"Unknown method: {method}")
        except ValueError as exc:
            return self._error(msg_id, JSONRPC_INVALID_PARAMS, str(exc))
        except Exception as exc:
            return self._error(msg_id, JSONRPC_INTERNAL_ERROR, str(exc))

    def _dispatch_tool(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        if name == "normalize_voice_prompt":
            raw_text = args.get("raw_text")
            if not isinstance(raw_text, str):
                raise ValueError("'raw_text' string parameter is required")
            normalized = normalize_spoken_prompt(raw_text)
            append_event(self.data_dir, {
                "source": "mcp:normalize_voice_prompt",
                "raw_length": len(raw_text),
                "normalized": normalized,
            })
            return self._tool_ok(normalized, {"raw_text": raw_text, "normalized": normalized})

        if name == "analyze_stream_status":
            log_text = args.get("log_text")
            if not isinstance(log_text, str):
                raise ValueError("'log_text' string parameter is required")
            analysis = analyze_log_stream(log_text)
            append_event(self.data_dir, {
                "source": "mcp:analyze_stream_status",
                "detector_state": analysis["detector_state"],
                "summary": analysis["summary"],
            })
            return self._tool_ok(analysis["notification_card"], analysis)

        if name == "speak_status_alert":
            message = args.get("message")
            if not isinstance(message, str):
                raise ValueError("'message' string parameter is required")
            cfg = load_config(self.data_dir)
            rate = args.get("rate", cfg.rate if cfg else DEFAULT_SPEECH_RATE)
            volume = args.get("volume", cfg.volume if cfg else DEFAULT_SPEECH_VOLUME)
            result = speak_local(
                message=message,
                voice_name=cfg.voice_name,
                rate=rate,
                volume=volume,
                async_mode=False,
            )
            append_event(self.data_dir, {
                "source": "mcp:speak_status_alert",
                "message": message,
                "result": result,
            })
            return self._tool_ok(json.dumps(result), result)

        if name == "configure_voice_sentinel":
            cfg = load_config(self.data_dir)
            if "auto_speak_on_stop" in args:
                cfg.auto_speak_on_stop = bool(args["auto_speak_on_stop"])
            if "auto_speak_on_blocked" in args:
                cfg.auto_speak_on_blocked = bool(args["auto_speak_on_blocked"])
            if "voice_name" in args and args["voice_name"]:
                cfg.voice_name = str(args["voice_name"])
            if "rate" in args:
                cfg.rate = int(args["rate"])
            if "volume" in args:
                cfg.volume = int(args["volume"])
            saved = save_config(self.data_dir, cfg)
            payload = asdict(saved)
            return self._tool_ok(json.dumps(payload, indent=2), payload)

        if name == "get_sentinel_events":
            limit = int(args.get("limit", DEFAULT_LIST_LIMIT))
            events = read_recent_events(self.data_dir, limit=limit)
            payload = {"count": len(events), "events": events}
            return self._tool_ok(json.dumps(payload, indent=2), payload)

        raise ValueError(f"Unknown tool: {name}")

    @staticmethod
    def _tool_ok(text: str, structured: dict[str, Any]) -> dict[str, Any]:
        return {
            "content": [{"type": "text", "text": text}],
            "structuredContent": structured,
            "isError": False,
        }

    @staticmethod
    def _result(msg_id: Any, result: dict[str, Any]) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": msg_id, "result": result}

    @staticmethod
    def _error(msg_id: Any, code: int, message: str) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}}


def run_stdio_loop(data_dir: Path) -> None:
    """Runs blocking newline-delimited JSON-RPC loop on stdin/stdout."""
    server = VoiceSentinelMCPServer(data_dir=data_dir)
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError as exc:
            err = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Parse error: {exc}"},
            }
            sys.stdout.write(json.dumps(err) + "\n")
            sys.stdout.flush()
            continue

        reply = server.handle_request(msg)
        if reply is not None:
            sys.stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
            sys.stdout.flush()


def main() -> int:
    parser = argparse.ArgumentParser(description="Antigravity Voice Sentinel MCP Server")
    parser.add_argument("--data-dir", type=str, default=None, help="Persistent plugin data directory")
    args = parser.parse_args()
    data_dir = resolve_data_dir(args.data_dir)
    run_stdio_loop(data_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
