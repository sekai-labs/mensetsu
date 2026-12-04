import type {
  WorkflowRun,
  TaskGraphResponse,
  DelegationGraphResponse,
  RunsPageResponse,
  LogsPageResponse,
  EventsHistoryPageResponse,
  ToolInvocationsPageResponse,
  ToolOutputResponse,
  WorkflowEvent,
} from '~/models/generated/workflows.v1'

export interface ParsedSseFrame {
  id?: number
  event?: string
  data?: unknown
  rawEvent?: WorkflowEvent
}

export const KNOWN_EVENT_TYPES: Record<string, true> = {
  'workflow.created': true,
  'workflow.started': true,
  'workflow.completed': true,
  'workflow.failed': true,
  'workflow.cancelled': true,
  'plan.created': true,
  'plan.revised': true,
  'task.added': true,
  'task.removed': true,
  'task.queued': true,
  'task.started': true,
  'task.completed': true,
  'task.failed': true,
  'task.retrying': true,
  'task.blocked': true,
  'agent.started': true,
  'agent.activity': true,
  'agent.completed': true,
  'agent.failed': true,
  'agent.model_usage': true,
  'delegation.requested': true,
  'delegation.accepted': true,
  'delegation.started': true,
  'delegation.completed': true,
  'delegation.failed': true,
  'tool.started': true,
  'tool.completed': true,
  'tool.failed': true,
  'artifact.created': true,
  'finding.saved': true,
  'evidence.saved': true,
  'checkpoint.created': true,
  'execution.resumed': true,
  'worker.recovered': true,
}

export const TERMINAL_EVENT_TYPES: Record<string, true> = {
  'workflow.completed': true,
  'workflow.failed': true,
  'workflow.cancelled': true,
}

/**
 * Reports whether an event type ends the workflow lifecycle.
 *
 * @param eventType Event type from an SSE/NDJSON envelope.
 * @returns `true` for `workflow.completed`, `workflow.failed`, or
 * `workflow.cancelled`; `false` for all other (including unknown) types.
 */
export function isTerminalEventType(eventType: string): boolean {
  return Boolean(TERMINAL_EVENT_TYPES[eventType])
}


/**
 * Validates and coerces a raw SSE/NDJSON payload into a workflow event.
 *
 * Accepts either an already-parsed object or a JSON string. Rejects (with a
 * `console.warn`, never a throw) empty payloads, malformed JSON, non-objects,
 * event types outside {@link KNOWN_EVENT_TYPES}, and envelopes missing the
 * `event_id`, `run_id`, or numeric `seq` header fields.
 *
 * @param raw Untrusted event payload from the network.
 * @returns The typed event envelope, or `null` when it cannot be trusted.
 */
export function parseWorkflowEvent(raw: unknown): WorkflowEvent | null {
  if (!raw) {
    console.warn('[WorkflowContract] Received empty event payload')
    return null
  }

  let parsed: unknown = raw
  if (typeof raw === 'string') {
    try {
      parsed = JSON.parse(raw)
    } catch (err) {
      console.warn('[WorkflowContract] Failed to parse event JSON:', err, raw)
      return null
    }
  }

  if (typeof parsed !== 'object' || parsed === null) {
    console.warn('[WorkflowContract] Event payload is not an object:', parsed)
    return null
  }

  const envelope = parsed as Record<string, unknown>
  const eventType = envelope.type
  if (typeof eventType !== 'string') {
    console.warn('[WorkflowContract] Event missing "type" field:', envelope)
    return null
  }

  if (!KNOWN_EVENT_TYPES[eventType]) {
    console.warn(`[WorkflowContract] Unknown event type encountered: "${eventType}". Ignoring without crash.`, envelope)
    return null
  }

  if (typeof envelope.event_id !== 'string' || typeof envelope.run_id !== 'string' || typeof envelope.seq !== 'number') {
    console.warn('[WorkflowContract] Event envelope missing required header fields (event_id, run_id, seq):', envelope)
    return null
  }

  return envelope as unknown as WorkflowEvent
}



/**
 * Parses a single SSE frame's `id:`, `event:`, and `data:` lines.
 *
 * Comment lines (`:`) and blank lines are ignored; multiple `data:` lines are
 * joined with newlines and parsed as JSON. When the decoded data looks like a
 * workflow event it is additionally validated through
 * {@link parseWorkflowEvent} and attached as `rawEvent`.
 *
 * @param frameText Text of one SSE frame (without the blank-line delimiter).
 * @returns The decoded frame, or `null` when it has no data or the data is not
 * valid JSON.
 */
export function parseSseFrame(frameText: string): ParsedSseFrame | null {
  const lines = frameText.split(/\r?\n/)
  let id: number | undefined
  let event: string | undefined
  const dataLines: string[] = []

  for (const line of lines) {
    const trimmed = line.trim()
    if (!trimmed || trimmed.startsWith(':')) {
      continue
    }

    if (trimmed.startsWith('id:')) {
      const parsedId = Number.parseInt(trimmed.slice(3).trim(), 10)
      if (!Number.isNaN(parsedId)) {
        id = parsedId
      }
    } else if (trimmed.startsWith('event:')) {
      event = trimmed.slice(6).trim()
    } else if (trimmed.startsWith('data:')) {
      dataLines.push(trimmed.slice(5).trim())
    }
  }

  if (dataLines.length === 0) {
    return null
  }

  const rawDataStr = dataLines.join('\n')
  let data: unknown
  try {
    data = JSON.parse(rawDataStr)
  } catch (err) {
    console.warn('[WorkflowContract] Failed to parse SSE data JSON:', err, rawDataStr)
    return null
  }

  let rawEvent: WorkflowEvent | undefined
  if (data && typeof data === 'object' && 'type' in data) {
    const parsedEv = parseWorkflowEvent(data)
    if (parsedEv) {
      rawEvent = parsedEv
    }
  }

  return {
    id,
    event,
    data,
    rawEvent,
  }
}



/**
 * Parses a full SSE stream body into frames, treating one or more blank lines
 * as the frame delimiter.
 *
 * @param streamText Concatenated SSE text (e.g. a replayed history body).
 * @returns Successfully decoded frames in stream order; malformed frames are
 * dropped rather than failing the whole stream.
 */
export function parseSseStream(streamText: string): ParsedSseFrame[] {
  const blocks = streamText.split(/(?:\r?\n){2,}/)
  const frames: ParsedSseFrame[] = []

  for (const block of blocks) {
    if (!block.trim()) continue
    const frame = parseSseFrame(block)
    if (frame) {
      frames.push(frame)
    }
  }

  return frames
}



/**
 * Parses newline-delimited JSON workflow events.
 *
 * @param ndjsonText Raw NDJSON body; blank lines are skipped.
 * @returns Valid events in order, silently omitting lines rejected by
 * {@link parseWorkflowEvent}.
 */
export function parseNdjsonEvents(ndjsonText: string): WorkflowEvent[] {
  const lines = ndjsonText.split(/\r?\n/)
  const events: WorkflowEvent[] = []

  for (const line of lines) {
    const trimmed = line.trim()
    if (!trimmed) continue
    const ev = parseWorkflowEvent(trimmed)
    if (ev) {
      events.push(ev)
    }
  }

  return events
}
/**
 * Asserts that a response payload is a workflow run.
 *
 * @param raw Untrusted API response body.
 * @returns The payload cast to {@link WorkflowRun}.
 * @throws {Error} When the payload is not an object with an `id`.
 */
export function parseWorkflowRunResponse(raw: unknown): WorkflowRun {
  if (!raw || typeof raw !== 'object' || !('id' in raw)) {
    throw new Error('[WorkflowContract] Invalid WorkflowRun response')
  }
  return raw as WorkflowRun
}

/**
 * Asserts that a response payload is a paginated runs page.
 *
 * @param raw Untrusted API response body.
 * @returns The payload cast to {@link RunsPageResponse}.
 * @throws {Error} When the payload lacks an `items` array.
 */
export function parseRunsPageResponse(raw: unknown): RunsPageResponse {
  if (!raw || typeof raw !== 'object' || !Array.isArray((raw as RunsPageResponse).items)) {
    throw new Error('[WorkflowContract] Invalid RunsPageResponse')
  }
  return raw as RunsPageResponse
}

/**
 * Asserts that a response payload is a task graph.
 *
 * @param raw Untrusted API response body.
 * @returns The payload cast to {@link TaskGraphResponse}.
 * @throws {Error} When the payload lacks a `nodes` array.
 */
export function parseTaskGraphResponse(raw: unknown): TaskGraphResponse {
  if (!raw || typeof raw !== 'object' || !Array.isArray((raw as TaskGraphResponse).nodes)) {
    throw new Error('[WorkflowContract] Invalid TaskGraphResponse')
  }
  return raw as TaskGraphResponse
}

/**
 * Asserts that a response payload is a delegation graph.
 *
 * @param raw Untrusted API response body.
 * @returns The payload cast to {@link DelegationGraphResponse}.
 * @throws {Error} When the payload lacks a `nodes` array.
 */
export function parseDelegationGraphResponse(raw: unknown): DelegationGraphResponse {
  if (!raw || typeof raw !== 'object' || !Array.isArray((raw as DelegationGraphResponse).nodes)) {
    throw new Error('[WorkflowContract] Invalid DelegationGraphResponse')
  }
  return raw as DelegationGraphResponse
}

/**
 * Asserts that a response payload is an events-history page.
 *
 * @param raw Untrusted API response body.
 * @returns The payload cast to {@link EventsHistoryPageResponse}.
 * @throws {Error} When the payload lacks an `events` array.
 */
export function parseEventsHistoryResponse(raw: unknown): EventsHistoryPageResponse {
  if (!raw || typeof raw !== 'object' || !Array.isArray((raw as EventsHistoryPageResponse).events)) {
    throw new Error('[WorkflowContract] Invalid EventsHistoryPageResponse')
  }
  return raw as EventsHistoryPageResponse
}

/**
 * Asserts that a response payload is a paginated logs page.
 *
 * @param raw Untrusted API response body.
 * @returns The payload cast to {@link LogsPageResponse}.
 * @throws {Error} When the payload lacks an `items` array.
 */
export function parseLogsPageResponse(raw: unknown): LogsPageResponse {
  if (!raw || typeof raw !== 'object' || !Array.isArray((raw as LogsPageResponse).items)) {
    throw new Error('[WorkflowContract] Invalid LogsPageResponse')
  }
  return raw as LogsPageResponse
}

/**
 * Asserts that a response payload is a paginated tool-invocations page.
 *
 * @param raw Untrusted API response body.
 * @returns The payload cast to {@link ToolInvocationsPageResponse}.
 * @throws {Error} When the payload lacks an `items` array.
 */
export function parseToolInvocationsPageResponse(raw: unknown): ToolInvocationsPageResponse {
  if (!raw || typeof raw !== 'object' || !Array.isArray((raw as ToolInvocationsPageResponse).items)) {
    throw new Error('[WorkflowContract] Invalid ToolInvocationsPageResponse')
  }
  return raw as ToolInvocationsPageResponse
}

/**
 * Asserts that a response payload is a tool-output record.
 *
 * @param raw Untrusted API response body.
 * @returns The payload cast to {@link ToolOutputResponse}.
 * @throws {Error} When `tool_invocation_id` is not a string.
 */
export function parseToolOutputResponse(raw: unknown): ToolOutputResponse {
  if (!raw || typeof raw !== 'object' || typeof (raw as ToolOutputResponse).tool_invocation_id !== 'string') {
    throw new Error('[WorkflowContract] Invalid ToolOutputResponse')
  }
  return raw as ToolOutputResponse
}
