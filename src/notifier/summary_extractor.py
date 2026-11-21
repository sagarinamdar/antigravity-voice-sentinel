"""
Signal-to-Noise Summary Extractor
Condenses verbose 120-line agent output streams into a structured,
actionable 3-line alert card for desktop and audio notifications.
"""

import re
from typing import Dict


def extract_actionable_summary(raw_stream: str) -> Dict[str, str]:
    """Extracts a structured 3-line status card from verbose agent logs."""
    if not raw_stream:
        return {
            "status": "UNKNOWN",
            "blocker": "No output available",
            "decision": "Inspect IDE"
        }

    lines = [line.strip() for line in raw_stream.strip().splitlines() if line.strip()]

    # Extract blocker cause
    blocker = "Pending user action"
    decision = "Review chat prompt"
    status = "BLOCKED_INPUT"

    for line in lines:
        if re.search(r'\[Confirm\s+\(Y/n\)\s*\]', line, re.IGNORECASE) or "[Y/n]" in line:
            blocker = "Shell execution permission requested"
            decision = f"Approve command: {line}"
            break
        elif "Do you want to proceed?" in line:
            blocker = "File modification confirmation"
            decision = "Confirm or reject proposed file edit"
            break
        elif "AddressSanitizer:" in line or "heap-use-after-free" in line:
            blocker = "Sanitizer crash detected"
            decision = "Provide fix guidance or approve auto-repair"
            status = "ERROR_HALTED"
            break
        elif "error:" in line.lower() or "failed:" in line.lower():
            blocker = line[:80]
            decision = "Inspect build log error"
            status = "ERROR_HALTED"
            break

    return {
        "status": status,
        "blocker": blocker,
        "decision": decision
    }


def format_notification_card(summary: Dict[str, str]) -> str:
    """Formats summary into a clean 3-line desktop toast notification."""
    return (
        f"⚡ Antigravity Sentinel: {summary['status']}\n"
        f"• Blocker: {summary['blocker']}\n"
        f"• Action:  {summary['decision']}"
    )
