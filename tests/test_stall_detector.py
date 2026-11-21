"""
Unit Test Suite for Antigravity Voice Sentinel
Verifies zero false alerts on active builds and instant alerts on user gates.
"""

import sys
import os
import pytest

# Add src to pythonpath
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.stt.engine import normalize_spoken_prompt
from src.watcher.stall_detector import StallDetector, AgentState
from src.notifier.summary_extractor import extract_actionable_summary, format_notification_card


class TestSttEngine:
    def test_phonetic_normalization(self):
        raw = "run pie test on this file and check dot py"
        assert normalize_spoken_prompt(raw) == "run pytest on this file and check .py"

    def test_compiler_and_jargon_mapping(self):
        raw = "configure with cmake dash b and check with clang tidy and a san"
        assert normalize_spoken_prompt(raw) == "configure with cmake -B and check with clang-tidy and ASAN"

    def test_stutter_and_filler_reduction(self):
        raw = "um I I basically want to use unique pointer"
        assert normalize_spoken_prompt(raw) == "I want to use std::unique_ptr"


class TestStallDetector:
    def test_long_running_compilation_does_not_trigger_stall(self):
        detector = StallDetector()
        
        # Simulating active multi-file C++ build
        chunks = [
            "[  5%] Building CXX object CMakeFiles/core.dir/main.cpp.o",
            "[ 25%] Building CXX object CMakeFiles/core.dir/parser.cpp.o",
            "[ 50%] Linking CXX static library libcore.a",
            "[100%] Built target core"
        ]
        
        for chunk in chunks:
            state = detector.process_output_chunk(chunk)
            assert state == AgentState.BUSY_EXECUTING, "Compiling must never trigger a stall alert"

    def test_blocked_on_permission_triggers_instant_stall(self):
        detector = StallDetector()
        
        gate_chunk = "Execute shell command 'rm -rf build'? [Confirm (Y/n)]"
        state = detector.process_output_chunk(gate_chunk)
        
        assert state == AgentState.BLOCKED_WAITING_USER
        assert "Confirm (Y/n)" in detector.last_blocker_reason

    def test_clarifying_question_triggers_stall(self):
        detector = StallDetector()
        
        question_chunk = "Would you like me to run the AddressSanitizer suite or just compile?"
        state = detector.process_output_chunk(question_chunk)
        
        assert state == AgentState.BLOCKED_WAITING_USER

    def test_completion_detection(self):
        detector = StallDetector()
        done_chunk = ">>> VERIFICATION PASSED: Build, tests, and Sanitizers are 100% CLEAN. <<<"
        state = detector.process_output_chunk(done_chunk)
        
        assert state == AgentState.TASK_COMPLETED


class TestSummaryExtractor:
    def test_verbose_stream_condensation(self):
        raw_verbose_log = """
        [1/50] Initializing environment...
        Checking compiler dependencies: found clang-17
        CMake Warning: CMP0115 is not set
        Running command: ctest --output-on-failure
        Agent requires authorization:
        Execute command 'ctest' on local host? [Confirm (Y/n)]
        """
        summary = extract_actionable_summary(raw_verbose_log)
        
        assert summary["status"] == "BLOCKED_INPUT"
        assert "permission" in summary["blocker"].lower()
        
        card = format_notification_card(summary)
        assert "Antigravity Sentinel: BLOCKED_INPUT" in card
        assert "Blocker:" in card
        assert "Action:" in card
