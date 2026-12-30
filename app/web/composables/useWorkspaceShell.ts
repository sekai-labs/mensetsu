import { inject, provide } from 'vue'
import type { ComputedRef, InjectionKey } from 'vue'
import type { WorkspaceResponse } from '~/features/interviews/models/interview.model'

/** Minimal error shape surfaced by the workspace layout's `useAsyncData`. */
export interface WorkspaceShellError {
  statusCode?: number
  status?: number
  message?: string
}

/**
 * Workspace data already loaded by `layouts/workspace.vue`, shared with the
 * child page so it does not fetch the workspace and latest run again.
 */
export interface WorkspaceShellContext {
  workspaceId: ComputedRef<string>
  workspace: ComputedRef<WorkspaceResponse | null>
  workspaceError: ComputedRef<WorkspaceShellError | undefined>
  workspacePending: ComputedRef<boolean>
  refreshWorkspace: () => Promise<void>
  /** Latest workflow run id for this workspace, or `''` when none exists. */
  activeRunId: ComputedRef<string>
}

export const workspaceShellKey: InjectionKey<WorkspaceShellContext> = Symbol('workspace-shell')

/** Registers the shell context; call synchronously from the layout setup. */
export function provideWorkspaceShell(context: WorkspaceShellContext): void {
  provide(workspaceShellKey, context)
}

/**
 * Reads the workspace data loaded by the workspace layout.
 * Must be called from a page rendered by that layout.
 */
export function useWorkspaceShell(): WorkspaceShellContext {
  const context = inject(workspaceShellKey, null)
  if (!context) {
    throw new Error('useWorkspaceShell() must be called inside the workspace layout')
  }
  return context
}
