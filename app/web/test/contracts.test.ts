import { describe, it, expect } from 'vitest'
import type { WorkspaceResponse, MatchAnalysisResponse } from '../features/interviews/models/interview.model'
import { buildRoleFitLedgerRows } from '../features/interviews/utils/interview.util'

describe('Web Domain Contracts and Calculations', () => {
  it('correctly models workspace response state', () => {
    const ws: WorkspaceResponse = {
      id: 'ws_test_123',
      user_id: 'user_1',
      company_name: 'Anthropic',
      role_title: 'Systems Engineer',
      status: 'ready',
      current_phase: 'ready',
      progress_percent: 100,
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
    }

    expect(ws.status).toBe('ready')
    expect(ws.progress_percent).toBe(100)
    expect(ws.company_name).toBe('Anthropic')
  })

  it('calculates match percentage accurately', () => {
    const match: MatchAnalysisResponse = {
      workspace_id: 'ws_test_123',
      overall_match_ratio: 0.85,
      strengths: [
        { skill: 'Rust', evidence_quote: '7 years Rust', relevance: 'Core requirement' }
      ],
      gaps: [
        { skill: 'Temporal', requirement_quote: 'Durable orchestration', importance: 'preferred', recommended_focus: 'Study DAG workflows' }
      ],
      risks: ['Probing on distributed transactions'],
      wording_improvements: [],
    }

    const percentage = Math.round(match.overall_match_ratio * 100)
    expect(percentage).toBe(85)
    expect(match.strengths.length).toBe(1)
    expect(match.gaps.length).toBe(1)
  })

  it('keeps role requirements, candidate proof, and recommended focus separate in the ledger', () => {
    const match: MatchAnalysisResponse = {
      workspace_id: 'ws_ledger',
      overall_match_ratio: 0.5,
      strengths: [{ skill: 'Rust', evidence_quote: 'Built Rust services', relevance: 'Required: production Rust experience' }],
      gaps: [{ skill: 'Temporal', requirement_quote: 'Required: durable workflow experience', importance: 'required', recommended_focus: 'Study workflow replay and idempotency' }],
      risks: [],
      wording_improvements: [],
    }
    const rows = buildRoleFitLedgerRows(match)
    expect(rows).toEqual([
      { id: 'match-0', label: 'Rust', state: 'supported', requirement: 'Required: production Rust experience', candidateEvidence: 'Built Rust services', assessment: null },
      { id: 'gap-0', label: 'Temporal', state: 'gap', requirement: 'Required: durable workflow experience', candidateEvidence: null, assessment: 'Study workflow replay and idempotency' },
    ])
  })

})
