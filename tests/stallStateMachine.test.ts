import { describe, it } from "node:test";
import assert from "node:assert/strict";
import { StallStateMachine } from "../src/watcher/stallStateMachine.ts";

describe("StallStateMachine — False-Positive Protection", () => {
  it("stays silent during a 10-minute quiet C++ compile/link subprocess", () => {
    const fsm = new StallStateMachine();
    fsm.transition({ type: "TASK_STARTED", nowMs: 0 });
    fsm.transition({
      type: "SUBPROCESS_STARTED",
      command: "cmake --build build -j8",
      nowMs: 1_000,
    });

    // Simulate 10 minutes (600,000 ms) of zero stdout during LTO linking.
    for (let t = 2_000; t <= 601_000; t += 10_000) {
      const action = fsm.transition({ type: "TICK", nowMs: t });
      assert.equal(action.type, "NONE");
    }
    assert.equal(fsm.getState(), "SUBPROCESS_RUNNING");
  });

  it("ignores compiler warnings containing '?' or 'confirm' inside build logs", () => {
    const fsm = new StallStateMachine();
    fsm.transition({ type: "TASK_STARTED", nowMs: 0 });
    fsm.transition({
      type: "SUBPROCESS_STARTED",
      command: "ninja",
      nowMs: 1_000,
    });
    fsm.transition({
      type: "SUBPROCESS_OUTPUT",
      text: "src/fixture.cpp:88: warning: operator '?' precedence in confirm_state()\n",
      nowMs: 2_000,
    });

    const action = fsm.transition({ type: "TICK", nowMs: 30_000 });
    assert.equal(action.type, "NONE");
    assert.equal(fsm.getState(), "SUBPROCESS_RUNNING");
  });

  it("self-cancels debounce when test logs echo '[y/N]' and keep running", () => {
    const fsm = new StallStateMachine({ explicitGateDebounceMs: 2_000 });
    fsm.transition({ type: "TASK_STARTED", nowMs: 0 });
    fsm.transition({
      type: "SUBPROCESS_STARTED",
      command: "ctest --output-on-failure",
      nowMs: 1_000,
    });
    fsm.transition({
      type: "SUBPROCESS_OUTPUT",
      text: "[TEST LOG] Mock prompt rendered: Overwrite file? [y/N]\n",
      nowMs: 2_000,
    });
    assert.equal(fsm.getState(), "STALL_DEBOUNCE");

    // 500 ms later, the test runner prints the next test result.
    fsm.transition({
      type: "SUBPROCESS_OUTPUT",
      text: "[  PASSED  ] 12 tests.\n",
      nowMs: 2_500,
    });
    assert.equal(fsm.getState(), "SUBPROCESS_RUNNING");

    const action = fsm.transition({ type: "TICK", nowMs: 10_000 });
    assert.equal(action.type, "NONE");
  });

  it("does not alert on a '?' inside an unclosed Markdown code fence", () => {
    const fsm = new StallStateMachine({ questionQuietMs: 5_000 });
    fsm.transition({ type: "TASK_STARTED", nowMs: 0 });
    fsm.transition({
      type: "STREAM_CHUNK",
      text: "```cpp\nauto val = isReady ?\n",
      nowMs: 1_000,
    });

    // Network jitter pauses stream for 8 seconds mid-code-block.
    const action = fsm.transition({ type: "TICK", nowMs: 9_000 });
    assert.equal(action.type, "NONE");
    assert.equal(fsm.getState(), "ACTIVE_STREAMING");
  });

  it("emits summary cleanly on task completion without firing a stall alert", () => {
    const fsm = new StallStateMachine();
    fsm.transition({ type: "TASK_STARTED", nowMs: 0 });
    fsm.transition({
      type: "STREAM_CHUNK",
      text: "All ASAN checks passed.",
      nowMs: 1_000,
    });

    const action = fsm.transition({
      type: "TASK_COMPLETED",
      summary: "Fixed heap-use-after-free with std::unique_ptr; 0 ASAN errors.",
      nowMs: 2_000,
    });

    assert.equal(action.type, "EMIT_TASK_SUMMARY");
    assert.equal(fsm.getState(), "IDLE");
  });
});

describe("StallStateMachine — True Blocked-Input Detection", () => {
  it("alerts exactly once on an Antigravity approval gate after debounce", () => {
    const fsm = new StallStateMachine({ explicitGateDebounceMs: 2_000 });
    fsm.transition({ type: "TASK_STARTED", nowMs: 0 });
    fsm.transition({
      type: "STREAM_CHUNK",
      text: "Ready to execute ./scripts/verify.sh. Approve command execution?",
      nowMs: 1_000,
    });
    assert.equal(fsm.getState(), "STALL_DEBOUNCE");

    // Too early (1,500 ms elapsed) — still debouncing.
    assert.equal(fsm.transition({ type: "TICK", nowMs: 2_500 }).type, "NONE");

    // Threshold crossed (2,000 ms elapsed) — alert fires once.
    const alert = fsm.transition({ type: "TICK", nowMs: 3_000 });
    assert.equal(alert.type, "EMIT_STALL_ALERT");
    if (alert.type === "EMIT_STALL_ALERT") {
      assert.equal(alert.reason, "APPROVAL_GATE");
      assert.equal(alert.waitedMs, 2_000);
    }

    // Subsequent ticks must not spam duplicate notifications.
    assert.equal(fsm.transition({ type: "TICK", nowMs: 10_000 }).type, "NONE");
    assert.equal(fsm.transition({ type: "TICK", nowMs: 30_000 }).type, "NONE");
  });

  it("catches a real interactive stdin prompt inside a running subprocess", () => {
    const fsm = new StallStateMachine({ explicitGateDebounceMs: 2_000 });
    fsm.transition({ type: "TASK_STARTED", nowMs: 0 });
    fsm.transition({
      type: "SUBPROCESS_STARTED",
      command: "git rebase -i HEAD~3",
      nowMs: 1_000,
    });
    fsm.transition({
      type: "SUBPROCESS_OUTPUT",
      text: "Overwrite existing config.json? [y/N] ",
      nowMs: 2_000,
    });
    // Trailing empty flush must not cancel the prompt.
    fsm.transition({ type: "SUBPROCESS_OUTPUT", text: "   ", nowMs: 2_200 });

    const alert = fsm.transition({ type: "TICK", nowMs: 4_000 });
    assert.equal(alert.type, "EMIT_STALL_ALERT");
    if (alert.type === "EMIT_STALL_ALERT") {
      assert.equal(alert.reason, "INTERACTIVE_STDIN");
    }
  });

  it("detects an open-ended clarifying question once prose stops streaming", () => {
    const fsm = new StallStateMachine({ questionQuietMs: 5_000 });
    fsm.transition({ type: "TASK_STARTED", nowMs: 0 });
    fsm.transition({
      type: "STREAM_CHUNK",
      text: "Should I target C++17 or C++20 for the refactored fixture?",
      nowMs: 1_000,
    });

    assert.equal(fsm.transition({ type: "TICK", nowMs: 5_999 }).type, "NONE");
    const alert = fsm.transition({ type: "TICK", nowMs: 6_000 });
    assert.equal(alert.type, "EMIT_STALL_ALERT");
    if (alert.type === "EMIT_STALL_ALERT") {
      assert.equal(alert.reason, "AGENT_QUESTION");
    }
  });

  it("re-arms cleanly after USER_RESPONDED to catch a second stall", () => {
    const fsm = new StallStateMachine({ explicitGateDebounceMs: 1_000 });
    fsm.transition({ type: "TASK_STARTED", nowMs: 0 });
    fsm.transition({
      type: "STREAM_CHUNK",
      text: "Waiting for user approval",
      nowMs: 1_000,
    });
    assert.equal(
      fsm.transition({ type: "TICK", nowMs: 2_000 }).type,
      "EMIT_STALL_ALERT"
    );

    // User approves -> resumes -> hits second gate.
    fsm.transition({ type: "USER_RESPONDED", nowMs: 2_500 });
    assert.equal(fsm.getState(), "ACTIVE_STREAMING");

    fsm.transition({
      type: "STREAM_CHUNK",
      text: "Confirm changes before git push?",
      nowMs: 3_000,
    });
    const secondAlert = fsm.transition({ type: "TICK", nowMs: 4_000 });
    assert.equal(secondAlert.type, "EMIT_STALL_ALERT");
  });
});
