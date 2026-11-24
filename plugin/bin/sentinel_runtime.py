#!/usr/bin/env python3
"""
Shared runtime for Antigravity Voice Sentinel plugin binaries (MCP server, lifecycle hooks, CLI).
Maintains persistent configuration, bounded event bookkeeping, and local zero-egress TTS dispatch.
"""

from __future__ import annotations

import json
import os
import platform
import subprocess
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Final, Optional

# ==============================================================================
# Centrally Defined Constants
# ==============================================================================

PLUGIN_NAME: Final[str] = "antigravity-voice-sentinel"
PLUGIN_VERSION: Final[str] = "0.2.0"

DEFAULT_SPEECH_VOICE: Final[str] = "Microsoft Zira Desktop"
DEFAULT_SPEECH_RATE: Final[int] = -1
DEFAULT_SPEECH_VOLUME: Final[int] = 85
MIN_SPEECH_RATE: Final[int] = -10
MAX_SPEECH_RATE: Final[int] = 10
MIN_SPEECH_VOLUME: Final[int] = 0
MAX_SPEECH_VOLUME: Final[int] = 100

MAX_EVENTS_RETAINED: Final[int] = 100
MAX_SPEAK_CHARS: Final[int] = 320
CONFIG_FILENAME: Final[str] = "config.json"
EVENTS_FILENAME: Final[str] = "events.jsonl"
DEFAULT_LIST_LIMIT: Final[int] = 10


def resolve_import_root() -> Path:
    """Resolves the root directory containing the bundled `src` package."""
    bin_dir = Path(__file__).resolve().parent
    plugin_root = bin_dir.parent
    candidates = [
        plugin_root,           # Deployed plugin bundle: <plugin_dir>/src/
        plugin_root.parent,    # Source repository checkout: <repo>/src/
    ]
    for candidate in candidates:
        if (candidate / "src" / "stt" / "engine.py").is_file():
            return candidate
    raise FileNotFoundError(
        "Unable to locate Voice Sentinel 'src/' modules relative to plugin root."
    )


_IMPORT_ROOT = resolve_import_root()
if str(_IMPORT_ROOT) not in sys.path:
    sys.path.insert(0, str(_IMPORT_ROOT))

from src.stt.engine import normalize_spoken_prompt  # noqa: E402
from src.watcher.stall_detector import AgentState, StallDetector  # noqa: E402
from src.notifier.summary_extractor import (  # noqa: E402
    extract_actionable_summary,
    format_notification_card,
)
from src.notifier.dispatcher import AlertDispatcher  # noqa: E402


@dataclass
class SentinelConfig:
    """User configuration persisted under PLUGIN_DATA/config.json."""

    auto_speak_on_stop: bool = False
    auto_speak_on_blocked: bool = False
    voice_name: str = DEFAULT_SPEECH_VOICE
    rate: int = DEFAULT_SPEECH_RATE
    volume: int = DEFAULT_SPEECH_VOLUME
    max_events_retained: int = MAX_EVENTS_RETAINED

    def clamped(self) -> SentinelConfig:
        return SentinelConfig(
            auto_speak_on_stop=bool(self.auto_speak_on_stop),
            auto_speak_on_blocked=bool(self.auto_speak_on_blocked),
            voice_name=str(self.voice_name or DEFAULT_SPEECH_VOICE),
            rate=max(MIN_SPEECH_RATE, min(MAX_SPEECH_RATE, int(self.rate))),
            volume=max(MIN_SPEECH_VOLUME, min(MAX_SPEECH_VOLUME, int(self.volume))),
            max_events_retained=max(10, int(self.max_events_retained)),
        )


def resolve_data_dir(explicit_dir: Optional[str] = None) -> Path:
    """Resolves persistent plugin data directory via arg, PLUGIN_DATA env, or fallback."""
    if explicit_dir:
        path = Path(explicit_dir)
    elif os.environ.get("PLUGIN_DATA"):
        path = Path(os.environ["PLUGIN_DATA"])
    else:
        path = Path.home() / ".gemini" / "config" / "plugin-data" / PLUGIN_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def load_config(data_dir: Path) -> SentinelConfig:
    """Loads persisted SentinelConfig or returns clean defaults."""
    cfg_path = data_dir / CONFIG_FILENAME
    if not cfg_path.is_file():
        return SentinelConfig()
    try:
        raw = json.loads(cfg_path.read_text(encoding="utf-8"))
        allowed = {f for f in SentinelConfig.__dataclass_fields__}
        filtered = {k: v for k, v in raw.items() if k in allowed}
        return SentinelConfig(**filtered).clamped()
    except Exception:
        return SentinelConfig()


def save_config(data_dir: Path, config: SentinelConfig) -> SentinelConfig:
    """Atomically persists SentinelConfig with Unix LF formatting."""
    data_dir.mkdir(parents=True, exist_ok=True)
    clean = config.clamped()
    cfg_path = data_dir / CONFIG_FILENAME
    tmp_path = cfg_path.with_suffix(".tmp")
    tmp_path.write_bytes((json.dumps(asdict(clean), indent=2) + "\n").encode("utf-8"))
    tmp_path.replace(cfg_path)
    return clean


def append_event(data_dir: Path, event: dict[str, Any], max_retained: int = MAX_EVENTS_RETAINED) -> None:
    """Appends an event record to events.jsonl while preserving bounded capacity."""
    data_dir.mkdir(parents=True, exist_ok=True)
    events_path = data_dir / EVENTS_FILENAME
    entry = dict(event)
    entry.setdefault("timestamp_epoch", round(time.time(), 3))

    existing: list[str] = []
    if events_path.is_file():
        existing = [
            line for line in events_path.read_text(encoding="utf-8", errors="replace").splitlines()
            if line.strip()
        ]
    existing.append(json.dumps(entry, ensure_ascii=False))
    if len(existing) > max_retained:
        existing = existing[-max_retained:]
    events_path.write_bytes(("\n".join(existing) + "\n").encode("utf-8"))


def read_recent_events(data_dir: Path, limit: int = DEFAULT_LIST_LIMIT) -> list[dict[str, Any]]:
    """Reads the most recent sentinel events (newest first)."""
    events_path = data_dir / EVENTS_FILENAME
    if not events_path.is_file():
        return []
    lines = [
        line for line in events_path.read_text(encoding="utf-8", errors="replace").splitlines()
        if line.strip()
    ]
    selected = lines[-max(1, limit) :]
    parsed: list[dict[str, Any]] = []
    for line in reversed(selected):
        try:
            parsed.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return parsed


def analyze_log_stream(log_text: str) -> dict[str, Any]:
    """Evaluates raw build/tool output through StallDetector and SummaryExtractor."""
    detector = StallDetector()
    last_state = AgentState.IDLE
    for line in log_text.splitlines():
        if line.strip():
            last_state = detector.process_output_chunk(line)

    summary = extract_actionable_summary(log_text)
    card = format_notification_card(summary)
    return {
        "detector_state": last_state.value,
        "blocker_reason": detector.last_blocker_reason,
        "summary": summary,
        "notification_card": card,
    }


def speak_local(
    message: str,
    voice_name: str = DEFAULT_SPEECH_VOICE,
    rate: int = DEFAULT_SPEECH_RATE,
    volume: int = DEFAULT_SPEECH_VOLUME,
    async_mode: bool = False,
) -> dict[str, Any]:
    """Speaks a concise message locally with zero external network egress.

    Uses environment variables to pass text to Windows PowerShell so special characters
    cannot cause shell parsing errors or command injection.
    """
    clean_text = " ".join(str(message).splitlines()).strip()[:MAX_SPEAK_CHARS]
    if not clean_text:
        return {"spoken": False, "reason": "Empty message"}

    clamped_rate = max(MIN_SPEECH_RATE, min(MAX_SPEECH_RATE, int(rate)))
    clamped_vol = max(MIN_SPEECH_VOLUME, min(MAX_SPEECH_VOLUME, int(volume)))
    os_name = platform.system().lower()

    if os_name == "windows":
        ps_script = (
            "Add-Type -AssemblyName System.Speech; "
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            "try { $s.SelectVoice($env:SENTINEL_VOICE) } catch {}; "
            "$s.Rate = [int]$env:SENTINEL_RATE; "
            "$s.Volume = [int]$env:SENTINEL_VOLUME; "
            "$s.Speak($env:SENTINEL_SPEAK_TEXT)"
        )
        env = os.environ.copy()
        env["SENTINEL_SPEAK_TEXT"] = clean_text
        env["SENTINEL_VOICE"] = str(voice_name or DEFAULT_SPEECH_VOICE)
        env["SENTINEL_RATE"] = str(clamped_rate)
        env["SENTINEL_VOLUME"] = str(clamped_vol)
        cmd = ["powershell", "-NoProfile", "-Command", ps_script]
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        if async_mode:
            subprocess.Popen(
                cmd,
                env=env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=creationflags,
            )
            return {"spoken": True, "mode": "async", "platform": os_name}
        res = subprocess.run(
            cmd,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            timeout=45,
            creationflags=creationflags,
        )
        return {
            "spoken": res.returncode == 0,
            "mode": "sync",
            "platform": os_name,
            "error": res.stderr.strip() if res.returncode != 0 else "",
        }

    if os_name == "darwin":
        cmd = ["say", clean_text]
    else:
        cmd = ["spd-say", clean_text]

    try:
        if async_mode:
            subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return {"spoken": True, "mode": "async", "platform": os_name}
        res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, timeout=15)
        return {"spoken": res.returncode == 0, "mode": "sync", "platform": os_name}
    except FileNotFoundError:
        return {"spoken": False, "mode": "noop", "platform": os_name, "error": f"{cmd[0]} not installed"}


def run_hotkey_listener(combo: str = "ctrl+shift+space") -> None:
    """Listens for a global hotkey on Windows and simulates Win+H to open dictation."""
    if platform.system() != "Windows":
        raise RuntimeError("Global dictation hotkey forwarding is only supported on Windows.")

    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    MOD_ALT = 0x0001
    MOD_CONTROL = 0x0002
    MOD_SHIFT = 0x0004
    MOD_WIN = 0x0008
    MOD_NOREPEAT = 0x4000

    VK_SPACE = 0x20
    VK_CONTROL = 0x11
    VK_SHIFT = 0x10
    VK_LWIN = 0x5B
    VK_H = 0x48
    KEYEVENTF_KEYUP = 0x0002
    WM_HOTKEY = 0x0312

    tokens = [t.strip().lower() for t in combo.split("+")]
    modifiers = MOD_NOREPEAT
    if "ctrl" in tokens or "control" in tokens:
        modifiers |= MOD_CONTROL
    if "shift" in tokens:
        modifiers |= MOD_SHIFT
    if "alt" in tokens:
        modifiers |= MOD_ALT
    if "win" in tokens:
        modifiers |= MOD_WIN

    key_token = tokens[-1]
    if key_token == "space":
        vk = VK_SPACE
    elif len(key_token) == 1 and key_token.isalpha():
        vk = ord(key_token.upper())
    elif len(key_token) == 1 and key_token.isdigit():
        vk = ord(key_token)
    else:
        vk = VK_SPACE

    hotkey_id = 991
    if not user32.RegisterHotKey(None, hotkey_id, modifiers, vk):
        raise RuntimeError(f"Failed to register global hotkey for combo: '{combo}'. Key may be reserved.")

    print(f"[*] Voice Sentinel Hotkey Daemon Active: Press [{combo.upper()}] anywhere to trigger Voice Typing (Win+H).")
    print("[*] Press Ctrl+C to exit.")
    sys.stdout.flush()

    try:
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
            if msg.message == WM_HOTKEY and msg.wParam == hotkey_id:
                user32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)
                user32.keybd_event(VK_SHIFT, 0, KEYEVENTF_KEYUP, 0)
                time.sleep(0.04)
                user32.keybd_event(VK_LWIN, 0, 0, 0)
                user32.keybd_event(VK_H, 0, 0, 0)
                user32.keybd_event(VK_H, 0, KEYEVENTF_KEYUP, 0)
                user32.keybd_event(VK_LWIN, 0, KEYEVENTF_KEYUP, 0)
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
    except KeyboardInterrupt:
        pass
    finally:
        user32.UnregisterHotKey(None, hotkey_id)
        print("\n[*] Voice Sentinel Hotkey Daemon stopped.")


__all__ = [
    "AlertDispatcher",
    "AgentState",
    "DEFAULT_LIST_LIMIT",
    "DEFAULT_SPEECH_RATE",
    "DEFAULT_SPEECH_VOICE",
    "DEFAULT_SPEECH_VOLUME",
    "MAX_EVENTS_RETAINED",
    "PLUGIN_NAME",
    "PLUGIN_VERSION",
    "SentinelConfig",
    "analyze_log_stream",
    "append_event",
    "load_config",
    "normalize_spoken_prompt",
    "read_recent_events",
    "resolve_data_dir",
    "run_hotkey_listener",
    "save_config",
    "speak_local",
]
