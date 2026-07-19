import type { StudyStreamEvent } from "./events.generated";

export type StreamResetReason =
  | "connection_error"
  | "invalid_event"
  | "protocol_version"
  | "stream_reset"
  | "stream_error";

type StreamCallbacks = {
  onEvent: (event: StudyStreamEvent) => number | null;
  onReset: (reason: StreamResetReason) => void;
};

type StudyEventStreamOptions = StreamCallbacks & {
  heartbeatTimeoutMs?: number;
  reconnectDelayMs?: number;
};

type ParsedSseMessage = {
  event: string;
  data: string;
};

export class StudyEventStream {
  private abortController: AbortController | null = null;
  private closed = false;
  private cursor: number;
  private heartbeatTimer: number | null = null;
  private lastActivityAt = Date.now();
  private reconnectTimer: number | null = null;

  constructor(
    private readonly studyId: string,
    cursor: number,
    private readonly options: StudyEventStreamOptions,
  ) {
    this.cursor = cursor;
  }

  connect(): void {
    this.closed = false;
    void this.open();
  }

  close(): void {
    this.closed = true;
    this.abortController?.abort();
    this.clearTimers();
  }

  private async open(): Promise<void> {
    this.abortController?.abort();
    this.abortController = new AbortController();
    this.lastActivityAt = Date.now();
    this.startHeartbeatWatch();

    try {
      const response = await fetch(`/studies/${this.studyId}/events?after=${this.cursor}`, {
        headers: { Accept: "text/event-stream" },
        signal: this.abortController.signal,
      });
      if (!response.ok || response.body === null) {
        throw new Error(`Study stream failed with ${response.status}`);
      }
      await this.consume(response.body);
      this.scheduleReconnect();
    } catch (error) {
      if (this.closed || isAbortError(error)) {
        return;
      }
      this.scheduleReconnect();
    }
  }

  private async consume(body: ReadableStream<Uint8Array>): Promise<void> {
    const reader = body.pipeThrough(new TextDecoderStream()).getReader();
    let buffer = "";
    let message: ParsedSseMessage = { event: "message", data: "" };

    try {
      while (!this.closed) {
        const result = await reader.read();
        if (result.done) {
          break;
        }
        buffer += result.value.replaceAll("\r\n", "\n").replaceAll("\r", "\n");
        const lines = buffer.split("\n");
        buffer = lines.pop() ?? "";
        for (const line of lines) {
          if (line === "") {
            if (!this.dispatch(message)) {
              return;
            }
            message = { event: "message", data: "" };
            continue;
          }
          if (line.startsWith(":")) {
            continue;
          }
          const separator = line.indexOf(":");
          const field = separator < 0 ? line : line.slice(0, separator);
          const value = separator < 0 ? "" : line.slice(separator + 1).replace(/^ /, "");
          if (field === "event") {
            message.event = value;
          }
          if (field === "data") {
            message.data = message.data === "" ? value : `${message.data}\n${value}`;
          }
        }
      }
    } finally {
      reader.releaseLock();
    }
  }

  private dispatch(message: ParsedSseMessage): boolean {
    if (message.data === "") {
      return true;
    }
    this.lastActivityAt = Date.now();
    const event = parseEvent(message.data);
    if (event === null) {
      this.reset("invalid_event");
      return false;
    }
    if (event.protocol_version !== 2) {
      this.reset("protocol_version");
      return false;
    }
    if (event.kind === "stream.reset") {
      this.reset("stream_reset");
      return false;
    }
    if (event.kind === "error" && !event.payload.retryable) {
      this.reset("stream_error");
      return false;
    }

    const nextCursor = this.options.onEvent(event);
    if (nextCursor === null) {
      this.reset("invalid_event");
      return false;
    }
    this.cursor = nextCursor;
    return true;
  }

  private reset(reason: StreamResetReason): void {
    this.abortController?.abort();
    this.clearTimers();
    if (!this.closed) {
      this.options.onReset(reason);
    }
  }

  private startHeartbeatWatch(): void {
    const heartbeatTimeoutMs = this.options.heartbeatTimeoutMs ?? 45_000;
    this.heartbeatTimer = window.setInterval(() => {
      if (Date.now() - this.lastActivityAt <= heartbeatTimeoutMs) {
        return;
      }
      this.abortController?.abort();
      this.scheduleReconnect();
    }, Math.max(1_000, heartbeatTimeoutMs / 3));
  }

  private scheduleReconnect(): void {
    if (this.closed || this.reconnectTimer !== null) {
      return;
    }
    this.clearHeartbeatTimer();
    this.reconnectTimer = window.setTimeout(() => {
      this.reconnectTimer = null;
      void this.open();
    }, this.options.reconnectDelayMs ?? 1_000);
  }

  private clearTimers(): void {
    this.clearHeartbeatTimer();
    if (this.reconnectTimer !== null) {
      window.clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
  }

  private clearHeartbeatTimer(): void {
    if (this.heartbeatTimer !== null) {
      window.clearInterval(this.heartbeatTimer);
      this.heartbeatTimer = null;
    }
  }
}

function parseEvent(data: string): StudyStreamEvent | null {
  try {
    const value: unknown = JSON.parse(data);
    if (!isRecord(value) || typeof value.protocol_version !== "number" || typeof value.kind !== "string") {
      return null;
    }
    if (!isRecord(value.payload)) {
      return null;
    }
    if (value.event_seq !== undefined && (typeof value.event_seq !== "number" || value.event_seq < 1)) {
      return null;
    }
    return value as StudyStreamEvent;
  } catch {
    return null;
  }
}

function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && error.name === "AbortError";
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}
