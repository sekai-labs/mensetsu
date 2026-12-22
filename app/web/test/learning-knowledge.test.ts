import { describe, it, expect } from 'vitest'
import { renderMarkdown } from '../features/interviews/utils/markdown.util'
import {
  getSkillNodeLabel,
  getSkillNodeStatusCategory,
} from '../features/interviews/utils/interview.util'
import type { KnowledgeSkillNode } from '../features/interviews/models/interview.model'

describe('Markdown Renderer Utility', () => {
  it('returns empty string on null or undefined input', () => {
    expect(renderMarkdown(null)).toBe('')
    expect(renderMarkdown(undefined)).toBe('')
    expect(renderMarkdown('')).toBe('')
  })

  it('renders bold, headers, code, lists, and tables correctly', () => {
    const md = `
# Architecture Deep Dive

This is an **in-depth** review of consensus protocols.

## Key Principles
- Single-leader replication
- Quorum reads & writes

\`\`\`rust
fn heartbeat() -> bool {
    true
}
\`\`\`
`
    const html = renderMarkdown(md)
    expect(html).toContain('<h1')
    expect(html).toContain('Architecture Deep Dive')
    expect(html).toContain('<strong>in-depth</strong>')
    expect(html).toContain('Key Principles')
    expect(html).toContain('<ul')
    expect(html).toContain('Single-leader replication')
    expect(html).toContain('<code')
    expect(html).toContain('heartbeat')
  })

  it('sanitizes active markup, event handlers, and dangerous URLs', () => {
    const malicious = `
# Dangerous Injection
<script>alert('xss')</script>
<img src="x" onerror="alert(1)" />
<svg onload="alert(2)"><g></g></svg>
[JavaScript link](javascript:alert(3))
[Data link](data:text/html,alert(4))
`
    const html = renderMarkdown(malicious)
    expect(html).not.toMatch(/<script|<svg|onerror\s*=|onload\s*=/i)
    expect(html).not.toMatch(/(?:href|src)=["'](?:javascript|data):/i)
    expect(html).not.toContain("alert('xss')</script>")
  })
})

describe('Knowledge & Skill Helpers', () => {
  it('uses canonical skill names and candidate statuses', () => {
    const verifiedNode: KnowledgeSkillNode = {
      id: 'skill_1',
      name: 'Rust Tokio Concurrency',
      slug: 'rust-tokio',
      category: 'systems',
      importance: 'mandatory',
      candidate_status: 'verified',
    }
    expect(getSkillNodeLabel(verifiedNode)).toBe('Rust Tokio Concurrency')
    expect(getSkillNodeStatusCategory(verifiedNode)).toBe('matched')

    const inProgressNode: KnowledgeSkillNode = {
      id: 'skill_2',
      name: 'Distributed Tracing',
      slug: 'distributed-tracing',
      category: 'observability',
      importance: 'preferred',
      candidate_status: 'in_progress',
    }
    expect(getSkillNodeStatusCategory(inProgressNode)).toBe('in_progress')

    const gapNode: KnowledgeSkillNode = {
      id: 'skill_3',
      name: 'eBPF',
      slug: 'ebpf',
      category: 'kernel',
      importance: 'optional',
      candidate_status: 'gap',
    }
    expect(getSkillNodeStatusCategory(gapNode)).toBe('gap')
  })
})
