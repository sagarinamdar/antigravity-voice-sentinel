#!/usr/bin/env python3
"""
Antigravity Voice Sentinel User CLI Companion.
Allows users to directly test phonetic normalization, inspect stall status,
toggle audio alerts, and view recent event cards.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from sentinel_runtime import (  # noqa: E402
    DEFAULT_LIST_LIMIT,
    analyze_log_stream,
    load_config,
    normalize_spoken_prompt,
    read_recent_events,
    resolve_data_dir,
    run_hotkey_listener,
    save_config,
    speak_local,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Antigravity Voice Sentinel CLI")
    parser.add_argument("--data-dir", default=None, help="Override PLUGIN_DATA directory")
    sub = parser.add_subparsers(dest="cmd", required=True)

    norm_p = sub.add_parser("normalize", help="Normalize dictated voice text into code syntax")
    norm_p.add_argument("text", help="Spoken transcript text")

    ana_p = sub.add_parser("analyze", help="Analyze build/terminal log text or stdin")
    ana_p.add_argument("text", nargs="?", default=None, help="Log text (reads stdin if omitted)")

    spk_p = sub.add_parser("speak", help="Speak a message locally via OS TTS")
    spk_p.add_argument("message", help="Short message to speak")

    cfg_p = sub.add_parser("config", help="View or update persistent Voice Sentinel config")
    cfg_p.add_argument("--auto-speak-on-stop", choices=["true", "false"], default=None)
    cfg_p.add_argument("--auto-speak-on-blocked", choices=["true", "false"], default=None)
    cfg_p.add_argument("--rate", type=int, default=None)
    cfg_p.add_argument("--volume", type=int, default=None)

    ev_p = sub.add_parser("events", help="List recent captured sentinel events")
    ev_p.add_argument("--limit", type=int, default=DEFAULT_LIST_LIMIT)

    sub.add_parser("status", help="Show config, recent events, and optional spoken check")

    hk_p = sub.add_parser("hotkey", help="Run background hotkey listener forwarding an easy shortcut (e.g. Ctrl+Shift+Space) to Win+H")
    hk_p.add_argument("--combo", default="ctrl+shift+space", help="Key combination to listen for (default: ctrl+shift+space)")

    args = parser.parse_args()
    data_dir = resolve_data_dir(args.data_dir)

    if args.cmd == "hotkey":
        run_hotkey_listener(combo=args.combo)
        return 0

    if args.cmd == "normalize":
        print(normalize_spoken_prompt(args.text))
        return 0

    if args.cmd == "analyze":
        text = args.text if args.text is not None else sys.stdin.read()
        print(json.dumps(analyze_log_stream(text), indent=2))
        return 0

    if args.cmd == "speak":
        cfg = load_config(data_dir)
        print(json.dumps(speak_local(args.message, cfg.voice_name, cfg.rate, cfg.volume), indent=2))
        return 0

    if args.cmd == "config":
        cfg = load_config(data_dir)
        if args.auto_speak_on_stop is not None:
            cfg.auto_speak_on_stop = args.auto_speak_on_stop == "true"
        if args.auto_speak_on_blocked is not None:
            cfg.auto_speak_on_blocked = args.auto_speak_on_blocked == "true"
        if args.rate is not None:
            cfg.rate = args.rate
        if args.volume is not None:
            cfg.volume = args.volume
        saved = save_config(data_dir, cfg)
        print(json.dumps(asdict(saved), indent=2))
        return 0

    if args.cmd == "events":
        print(json.dumps(read_recent_events(data_dir, limit=args.limit), indent=2))
        return 0

    if args.cmd == "status":
        cfg = load_config(data_dir)
        events = read_recent_events(data_dir, limit=5)
        print(json.dumps({"data_dir": str(data_dir), "config": asdict(cfg), "recent_events": events}, indent=2))
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
