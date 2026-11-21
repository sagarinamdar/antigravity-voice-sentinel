export type WatcherState =
  | "IDLE"
  | "ACTIVE_STREAMING"
  | "SUBPROCESS_RUNNING"
  | "STALL_DEBOUNCE"
  | "BLOCKED_ALERTED";

export type StallReason =
  | "APPROVAL_GATE"
  | "INTERACTIVE_STDIN"
  | "AGENT_QUESTION";

export type WatcherEvent =
  | { type: "TASK_STARTED"; nowMs: number }
  | { type: "STREAM_CHUNK"; text: string; nowMs: number }
  | { type: "SUBPROCESS_STARTED"; command: string; nowMs: number }
  | { type: "SUBPROCESS_OUTPUT"; text: string; nowMs: number }
  | { type: "SUBPROCESS_EXITED"; exitCode: number; nowMs: number }
  | { type: "USER_RESPONDED"; nowMs: number }
  | { type: "TASK_COMPLETED"; summary: string; nowMs: number }
  | { type: "TICK"; nowMs: number };

export type WatcherAction =
  | { type: "NONE" }
  | {
      type: "EMIT_STALL_ALERT";
      reason: StallReason;
      excerpt: string;
      waitedMs: number;
    }
  | { type: "EMIT_TASK_SUMMARY"; summary: string };

export interface WatcherConfig {
  /** Debounce for explicit [y/N] or tool-approval prompts (ms). */
  explicitGateDebounceMs: number;
  /** Quiet duration before an unclosed agent question triggers an alert (ms). */
  questionQuietMs: number;
}

export const DEFAULT_CONFIG: WatcherConfig = {
  explicitGateDebounceMs: 2_000,
  questionQuietMs: 5_000,
};

// Strict end-of-line anchors prevent false matches on compiler warnings or code comments.
const APPROVAL_GATE_PATTERNS: RegExp[] = [
  /\b(approve|allow|confirm|accept)\s+(command|tool|action|execution|changes?)\b[^.\n]*[?:]?\s*$/i,
  /\bwaiting\s+for\s+(user\s+)?(input|approval|confirmation)\b\s*$/i,
  /\brequires?\s+(your\s+)?(approval|confirmation)\b\s*$/i,
];

const INTERACTIVE_STDIN_PATTERNS: RegExp[] = [
  /\[\s*(y\/n|yes\/no)\s*\]\s*:?\s*$/i,
  /\(\s*(y\/n|yes\/no)\s*\)\s*:?\s*$/i,
  /\b(password|passphrase|enter\s+token|press\s+enter\s+to\s+continue)\s*:?\s*$/i,
  /\b(overwrite|proceed|continue)\?\s*$/i,
];

const MAX_TAIL_CHARS = 500;

export class StallStateMachine {
  private state: WatcherState = "IDLE";
  private readonly config: WatcherConfig;

  private subprocessActive = false;
  private lastActivityMs = 0;
  private debounceSinceMs = 0;
  private pendingReason: StallReason | null = null;
  private tailBuffer = "";
  private codeFenceCount = 0;

  constructor(config: Partial<WatcherConfig> = {}) {
    this.config = { ...DEFAULT_CONFIG, ...config };
  }

  public getState(): WatcherState {
    return this.state;
  }

  public transition(event: WatcherEvent): WatcherAction {
    switch (event.type) {
      case "TASK_STARTED":
        this.resetSession(event.nowMs);
        this.state = "ACTIVE_STREAMING";
        return { type: "NONE" };

      case "STREAM_CHUNK":
        return this.handleStreamChunk(event.text, event.nowMs);

      case "SUBPROCESS_STARTED":
        this.subprocessActive = true;
        this.lastActivityMs = event.nowMs;
        this.pendingReason = null;
        this.tailBuffer = "";
        this.state = "SUBPROCESS_RUNNING";
        return { type: "NONE" };

      case "SUBPROCESS_OUTPUT":
        return this.handleSubprocessOutput(event.text, event.nowMs);

      case "SUBPROCESS_EXITED":
        this.subprocessActive = false;
        this.lastActivityMs = event.nowMs;
        this.pendingReason = null;
        this.tailBuffer = "";
        if (this.state !== "IDLE") {
          this.state = "ACTIVE_STREAMING";
        }
        return { type: "NONE" };

      case "USER_RESPONDED":
        this.pendingReason = null;
        this.lastActivityMs = event.nowMs;
        this.tailBuffer = "";
        this.codeFenceCount = 0;
        this.state = this.subprocessActive
          ? "SUBPROCESS_RUNNING"
          : "ACTIVE_STREAMING";
        return { type: "NONE" };

      case "TASK_COMPLETED":
        this.resetSession(event.nowMs);
        this.state = "IDLE";
        return { type: "EMIT_TASK_SUMMARY", summary: event.summary };

      case "TICK":
        return this.handleTick(event.nowMs);
    }
  }

  private handleStreamChunk(text: string, nowMs: number): WatcherAction {
    if (this.state === "IDLE") {
      this.resetSession(nowMs);
      this.state = "ACTIVE_STREAMING";
    }

    if (text.trim().length === 0) {
      return { type: "NONE" };
    }

    this.lastActivityMs = nowMs;
    this.appendTail(text);
    this.codeFenceCount += (text.match(/```/g) ?? []).length;

    const lastLine = this.extractLastLine();
    const isCodeBlock = this.codeFenceCount % 2 === 1;

    if (!isCodeBlock && this.matchesAny(lastLine, APPROVAL_GATE_PATTERNS)) {
      this.state = "STALL_DEBOUNCE";
      this.pendingReason = "APPROVAL_GATE";
      this.debounceSinceMs = nowMs;
      return { type: "NONE" };
    }

    // Any normal follow-up prose cancels a pending debounce.
    if (this.state === "STALL_DEBOUNCE" || this.state === "BLOCKED_ALERTED") {
      this.state = "ACTIVE_STREAMING";
      this.pendingReason = null;
    }

    return { type: "NONE" };
  }

  private handleSubprocessOutput(text: string, nowMs: number): WatcherAction {
    if (!this.subprocessActive) {
      return { type: "NONE" };
    }

    // Ignore empty flushes so they do not cancel a real interactive prompt.
    if (text.trim().length === 0) {
      return { type: "NONE" };
    }

    this.lastActivityMs = nowMs;
    this.appendTail(text);

    const lastLine = this.extractLastLine();
    if (this.matchesAny(lastLine, INTERACTIVE_STDIN_PATTERNS)) {
      this.state = "STALL_DEBOUNCE";
      this.pendingReason = "INTERACTIVE_STDIN";
      this.debounceSinceMs = nowMs;
      return { type: "NONE" };
    }

    // Non-prompt output arrived: self-cancel debounce (e.g., echoed log line).
    if (this.state === "STALL_DEBOUNCE") {
      this.state = "SUBPROCESS_RUNNING";
      this.pendingReason = null;
    }

    return { type: "NONE" };
  }

  private handleTick(nowMs: number): WatcherAction {
    if (this.state === "IDLE" || this.state === "BLOCKED_ALERTED") {
      return { type: "NONE" };
    }

    // Subprocess running quietly without an interactive prompt is normal build work.
    if (this.state === "SUBPROCESS_RUNNING") {
      return { type: "NONE" };
    }

    if (this.state === "STALL_DEBOUNCE" && this.pendingReason !== null) {
      const waitedMs = nowMs - this.debounceSinceMs;
      if (waitedMs >= this.config.explicitGateDebounceMs) {
        const reason = this.pendingReason;
        this.state = "BLOCKED_ALERTED";
        this.pendingReason = null;
        return {
          type: "EMIT_STALL_ALERT",
          reason,
          excerpt: this.extractExcerpt(),
          waitedMs,
        };
      }
      return { type: "NONE" };
    }

    if (this.state === "ACTIVE_STREAMING") {
      const quietMs = nowMs - this.lastActivityMs;
      const isCodeBlock = this.codeFenceCount % 2 === 1;
      const lastLine = this.extractLastLine();

      if (
        quietMs >= this.config.questionQuietMs &&
        !isCodeBlock &&
        lastLine.endsWith("?")
      ) {
        this.state = "BLOCKED_ALERTED";
        return {
          type: "EMIT_STALL_ALERT",
          reason: "AGENT_QUESTION",
          excerpt: this.extractExcerpt(),
          waitedMs: quietMs,
        };
      }
    }

    return { type: "NONE" };
  }

  private resetSession(nowMs: number): void {
    this.subprocessActive = false;
    this.lastActivityMs = nowMs;
    this.debounceSinceMs = 0;
    this.pendingReason = null;
    this.tailBuffer = "";
    this.codeFenceCount = 0;
  }

  private appendTail(chunk: string): void {
    this.tailBuffer = (this.tailBuffer + chunk).slice(-MAX_TAIL_CHARS);
  }

  private extractLastLine(): string {
    const lines = this.tailBuffer
      .split(/\r?\n/)
      .map((l) => l.trim())
      .filter((l) => l.length > 0);
    return lines.at(-1) ?? "";
  }

  private extractExcerpt(): string {
    return this.extractLastLine().slice(0, 160);
  }

  private matchesAny(line: string, patterns: RegExp[]): boolean {
    return patterns.some((re) => re.test(line));
  }
}
