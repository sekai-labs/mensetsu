import { ref, onMounted, onUnmounted, getCurrentInstance, toValue, watch } from 'vue'
import type { MaybeRefOrGetter } from 'vue'
import type { PipelinePhase, WorkspaceStatus } from '~/models/common.model'
import type { ProgressEventPayload } from '../models/interview.model'

/**
 * Composable that streams workspace pipeline progress over SSE.
 *
 * Exposes reactive phase/progress/status/message state and connection helpers.
 * When called inside a component it auto-connects on mount, disconnects on
 * unmount, and resets + reconnects when `workspaceId` changes.
 *
 * @param workspaceId Workspace id as a ref/getter (tolerates `workspace:` prefix).
 * @param onPhaseChange Optional callback invoked for every progress payload.
 * @param eventSourceFactory Optional EventSource factory override (tests/SSR).
 * @returns Reactive progress state plus `connect`/`disconnect` controls.
 */
export const useInterviewEventsService = (
  workspaceId: MaybeRefOrGetter<string>,
  onPhaseChange?: (payload: ProgressEventPayload) => void,
  eventSourceFactory?: (url: string) => EventSource
) => {
  const currentPhase = ref<PipelinePhase>('preparing_input')
  const progressPercent = ref<number>(0)
  const status = ref<WorkspaceStatus>('pending')
  const isConnected = ref<boolean>(false)
  const message = ref<string>('')
  const hasReceivedEvent = ref<boolean>(false)

  let eventSource: EventSource | null = null
  let isTerminalReached = false

  /**
   * Parses and applies a progress event payload.
   *
   * Maps `phase` to `status` (ready/failed/processing), stores progress percent
   * and message, forwards the payload to `onPhaseChange`, and disconnects on
   * terminal phases. Malformed JSON is ignored.
   *
   * @param dataStr Raw SSE `data` string containing JSON.
   */
  const handleProgressData = (dataStr: string) => {
    try {
      const data = JSON.parse(dataStr) as ProgressEventPayload & { status?: WorkspaceStatus }
      hasReceivedEvent.value = true
      const isTerminalReady =
        data.phase === 'ready' ||
        data.phase === 'completed' ||
        data.status === 'ready'
      const isTerminalFailed =
        data.phase === 'failed' ||
        data.status === 'failed'

      if (data.phase) {
        currentPhase.value = data.phase
      }
      if (isTerminalReady) {
        status.value = 'ready'
      } else if (isTerminalFailed) {
        status.value = 'failed'
      } else if (data.phase) {
        status.value = 'processing'
      }
      if (typeof data.progress_percent === 'number') {
        progressPercent.value = data.progress_percent
      }
      if (data.message) {
        message.value = data.message
      }

      if (onPhaseChange) {
        onPhaseChange(data)
      }

      if (isTerminalReady || isTerminalFailed) {
        isTerminalReached = true
        disconnect()
      }
    } catch {
    }
  }

  /**
   * Opens (or reopens) the SSE connection for the current workspace.
   *
   * No-op without a workspace id, after a terminal phase, or on the server.
   * Closes any existing connection first. Registers listeners for the named
   * `progress` event and generic messages.
   */
  const connect = () => {
    const id = toValue(workspaceId)
    if (!id || isTerminalReached || typeof window === 'undefined') return

    const cleanId = id.replace(/^workspace:/, '').replace(/`/g, '')
    const url = `/api/backend/workspaces/${encodeURIComponent(cleanId)}/events`

    disconnect()
    eventSource = eventSourceFactory ? eventSourceFactory(url) : new EventSource(url)

    eventSource.onopen = () => {
      isConnected.value = true
    }

    eventSource.addEventListener('progress', (event: MessageEvent) => {
      handleProgressData(event.data)
    })

    eventSource.onmessage = (event: MessageEvent) => {
      handleProgressData(event.data)
    }

    eventSource.onerror = () => {
      isConnected.value = false
      if (isTerminalReached) {
        disconnect()
      }
    }
  }

  /**
   * Closes the active SSE connection and marks the stream disconnected.
   * No-op when no connection is open.
   */
  const disconnect = () => {
    if (eventSource) {
      eventSource.close()
      eventSource = null
      isConnected.value = false
    }
  }

  if (getCurrentInstance()) {
    watch(() => toValue(workspaceId), () => {
      disconnect()
      isTerminalReached = false
      hasReceivedEvent.value = false
      currentPhase.value = 'preparing_input'
      progressPercent.value = 0
      status.value = 'pending'
      message.value = ''
      connect()
    })

    onMounted(() => {
      connect()
    })

    onUnmounted(() => {
      disconnect()
    })
  }
  return {
    currentPhase,
    progressPercent,
    status,
    isConnected,
    message,
    hasReceivedEvent,
    connect,
    disconnect,
  }
}

