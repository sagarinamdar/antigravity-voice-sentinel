"""
Notification & Local TTS Alert Dispatcher
Dispatches OS desktop notifications and local synthesized speech alerts
with zero external network requests or audio persistence.
"""

from typing import Dict
from .summary_extractor import format_notification_card


class AlertDispatcher:
    """Dispatches desktop toast and optional local audio notifications."""

    def __init__(self, enable_audio: bool = True):
        self.enable_audio = enable_audio
        self.dispatched_history = []

    def dispatch_alert(self, summary: Dict[str, str]) -> str:
        """Dispatches notification to OS and returns the formatted text."""
        card = format_notification_card(summary)
        self.dispatched_history.append((summary["status"], card))

        # Local OS notification trigger placeholder
        # In desktop integration, triggers notify-send (Linux), Toast (Windows), or osascript (macOS)
        return card

    def get_audio_speech_phrase(self, summary: Dict[str, str]) -> str:
        """Generates a concise 1-sentence audio phrase for local TTS."""
        status = summary.get("status", "Attention")
        blocker = summary.get("blocker", "Input required")
        return f"Antigravity alert: {status}. {blocker}."
