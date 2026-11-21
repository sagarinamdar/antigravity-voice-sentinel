"""
Blocked-Input & Stall Detection State Machine
Distinguishes between legitimate long-running tasks (e.g. 3-minute C++ builds)
and true Human-in-the-Loop stalls (permission gates, clarifying questions).
"""

from enum import Enum
import re
import time
from typing import Optional, Dict, Any


class AgentState(Enum):
    IDLE = "IDLE"
    BUSY_EXECUTING = "BUSY_EXECUTING"
    BLOCKED_WAITING_USER = "BLOCKED_WAITING_USER"
    TASK_COMPLETED = "TASK_COMPLETED"


# Signatures indicating an agent is blocked on user confirmation or input
BLOCKED_SIGNATURES = [
    re.compile(r'\[Confirm\s+\(Y/n\)\s*\]', re.IGNORECASE),
    re.compile(r'Do you want to proceed\?', re.IGNORECASE),
    re.compile(r'Would you like me to (run|execute|delete|modify)', re.IGNORECASE),
    re.compile(r'Please choose one of the following', re.IGNORECASE),
    re.compile(r'Waiting for user input', re.IGNORECASE),
    re.compile(r'requires human authorization', re.IGNORECASE),
    re.compile(r'Type your response below', re.IGNORECASE),
    re.compile(r'\[Y/n\]', re.IGNORECASE),
]

# Signatures indicating active computational execution (not a stall)
ACTIVE_COMPUTE_SIGNATURES = [
    re.compile(r'\[\s*\d+%\s*\]\s+(Building|Linking|Compiling)', re.IGNORECASE),
    re.compile(r'\d+/\d+\s+Test\s+#\d+:', re.IGNORECASE),
    re.compile(r'Downloading\s+.*\s+\d+(\.\d+)?\s*(MB|KB|GB)', re.IGNORECASE),
    re.compile(r'Scanning dependencies', re.IGNORECASE),
    re.compile(r'Running\s+cmake', re.IGNORECASE),
]


class StallDetector:
    """State machine tracking agent output streams to catch Human-in-the-Loop stalls."""

    def __init__(self, heartbeat_timeout_sec: float = 30.0):
        self.state = AgentState.IDLE
        self.last_output_time = time.time()
        self.heartbeat_timeout_sec = heartbeat_timeout_sec
        self.last_blocker_reason = ""

    def process_output_chunk(self, chunk: str) -> AgentState:
        """Processes an incoming stdout/stderr chunk from the IDE agent stream."""
        now = time.time()
        self.last_output_time = now

        # Check 1: Explicit blocked-on-user gate
        for pattern in BLOCKED_SIGNATURES:
            match = pattern.search(chunk)
            if match:
                self.state = AgentState.BLOCKED_WAITING_USER
                self.last_blocker_reason = match.group(0).strip()
                return self.state

        # Check 2: Active compilation / testing / download
        for pattern in ACTIVE_COMPUTE_SIGNATURES:
            if pattern.search(chunk):
                self.state = AgentState.BUSY_EXECUTING
                self.last_blocker_reason = ""
                return self.state

        # Check 3: Task completion marker
        if ">>> VERIFICATION PASSED" in chunk or "All tasks successfully completed" in chunk:
            self.state = AgentState.TASK_COMPLETED
            self.last_blocker_reason = ""
            return self.state

        # Default: Agent remains in executing state if output is streaming
        self.state = AgentState.BUSY_EXECUTING
        return self.state

    def check_idle_timeout(self) -> AgentState:
        """Evaluates whether silence on an active task indicates an unannounced stall."""
        now = time.time()
        elapsed = now - self.last_output_time

        if self.state == AgentState.BUSY_EXECUTING and elapsed > self.heartbeat_timeout_sec:
            self.state = AgentState.BLOCKED_WAITING_USER
            self.last_blocker_reason = f"Agent silent for {int(elapsed)}s while waiting for input"

        return self.state
