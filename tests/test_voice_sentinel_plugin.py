"""
Integration and unit tests for the Antigravity Voice Sentinel plugin bundle,
stdio MCP server, lifecycle hooks, CLI, and standalone installation.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from install_plugin import install_plugin, normalize_tree_lf  # noqa: E402


class TestVoiceSentinelPlugin:
    """Validates manifest schema, MCP stdio protocol, hooks, and standalone install."""

    def test_plugin_manifests_are_valid(self) -> None:
        plugin_dir = REPO_ROOT / "plugin"
        manifest = json.loads((plugin_dir / "plugin.json").read_text(encoding="utf-8"))
        allowed_keys = {
            "name",
            "description",
            "logo",
            "suggestedPrompts",
            "displayName",
            "version",
            "author",
            "homepage",
            "repository",
            "disabled",
        }
        assert manifest["name"] == "antigravity-voice-sentinel"
        assert set(manifest.keys()).issubset(allowed_keys)
        assert len(manifest.get("suggestedPrompts", [])) == 3
        assert (plugin_dir / manifest["logo"]).is_file()

        hooks = json.loads((plugin_dir / "hooks.json").read_text(encoding="utf-8"))
        assert "SessionStart" in hooks["voice-sentinel-session"]
        assert "PostToolUse" in hooks["voice-sentinel-watcher"]
        assert "Stop" in hooks["voice-sentinel-stop"]

        mcp_cfg = json.loads((plugin_dir / "mcp_config.json").read_text(encoding="utf-8"))
        assert "sentinel" in mcp_cfg["mcpServers"]

    def test_isolated_install_and_mcp_stdio_roundtrip(self, tmp_path: Path) -> None:
        install_parent = tmp_path / "plugins"
        data_dir = tmp_path / "plugin_data"
        installed_dir = install_plugin(target_parent=install_parent, run_validate=False)
        # Verify idempotent in-place upgrade over existing install directory
        installed_dir = install_plugin(target_parent=install_parent, run_validate=False)

        assert (installed_dir / "plugin.json").is_file()
        assert (installed_dir / "src" / "stt" / "engine.py").is_file()
        assert (installed_dir / "bin" / "sentinel_mcp.py").is_file()

        requests = [
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"protocolVersion": "2025-03-26"},
            },
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "ping"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/list"},
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {
                    "name": "normalize_voice_prompt",
                    "arguments": {"raw_text": "um run pie test on dot py"},
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 5,
                "method": "tools/call",
                "params": {
                    "name": "analyze_stream_status",
                    "arguments": {"log_text": "Execute build? [Confirm (Y/n)]"},
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 6,
                "method": "tools/call",
                "params": {
                    "name": "configure_voice_sentinel",
                    "arguments": {"auto_speak_on_stop": True, "volume": 90},
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 7,
                "method": "tools/call",
                "params": {
                    "name": "get_sentinel_events",
                    "arguments": {"limit": 5},
                },
            },
        ]
        stdin_payload = "\n".join(json.dumps(r) for r in requests) + "\n"

        proc = subprocess.run(
            [
                sys.executable,
                str(installed_dir / "bin" / "sentinel_mcp.py"),
                "--data-dir",
                str(data_dir),
            ],
            input=stdin_payload,
            text=True,
            capture_output=True,
            cwd=str(tmp_path),
            check=True,
            timeout=15,
        )
        responses = [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]
        by_id = {r["id"]: r for r in responses}

        assert by_id[1]["result"]["serverInfo"]["name"] == "antigravity-voice-sentinel"
        assert by_id[2]["result"] == {}
        tool_names = {t["name"] for t in by_id[3]["result"]["tools"]}
        assert {
            "normalize_voice_prompt",
            "analyze_stream_status",
            "speak_status_alert",
            "configure_voice_sentinel",
            "get_sentinel_events",
        }.issubset(tool_names)

        norm_res = by_id[4]["result"]
        assert norm_res["structuredContent"]["normalized"] == "run pytest on .py"

        ana_res = by_id[5]["result"]
        assert ana_res["structuredContent"]["detector_state"] == "BLOCKED_WAITING_USER"

        cfg_res = by_id[6]["result"]
        assert cfg_res["structuredContent"]["auto_speak_on_stop"] is True
        assert cfg_res["structuredContent"]["volume"] == 90

        ev_res = by_id[7]["result"]
        assert ev_res["structuredContent"]["count"] >= 2

    def test_hooks_lifecycle_contracts(self, tmp_path: Path) -> None:
        installed_dir = install_plugin(target_parent=tmp_path / "plugins", run_validate=False)
        data_dir = tmp_path / "hook_data"
        env = os.environ.copy()
        env["PLUGIN_DATA"] = str(data_dir)

        for event_name, payload in [
            ("SessionStart", {"conversationId": "conv-1", "modelName": "gemini"}),
            (
                "PostToolUse",
                {
                    "conversationId": "conv-1",
                    "toolCall": {"name": "run_command"},
                    "error": "Prompt waiting [Confirm (Y/n)]",
                },
            ),
            ("Stop", {"conversationId": "conv-1", "terminationReason": "NO_TOOL_CALL"}),
        ]:
            proc = subprocess.run(
                [sys.executable, "bin/sentinel_hook.py", "--event", event_name],
                input=json.dumps(payload),
                text=True,
                capture_output=True,
                cwd=str(installed_dir),
                env=env,
                check=True,
                timeout=10,
            )
            assert json.loads(proc.stdout.strip()) == {}

        events_lines = (data_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()
        assert len(events_lines) == 3

    def test_user_cli_commands(self, tmp_path: Path) -> None:
        installed_dir = install_plugin(target_parent=tmp_path / "plugins", run_validate=False)
        data_dir = tmp_path / "cli_data"

        norm = subprocess.run(
            [
                sys.executable,
                "bin/voice_sentinel_cli.py",
                "--data-dir",
                str(data_dir),
                "normalize",
                "um use unique pointer and pie test",
            ],
            text=True,
            capture_output=True,
            cwd=str(installed_dir),
            check=True,
        )
        assert norm.stdout.strip() == "use std::unique_ptr and pytest"

        normalize_tree_lf(REPO_ROOT / "plugin")
