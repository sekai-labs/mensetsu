# Product

## Platform

web

## Users

A mixed audience: candidates preparing for technical interviews, workspace owners and administrators, and developers/operators who deploy or maintain Mensetsu. Candidates are the primary product users; the documentation provides distinct paths for all three groups.

## Product Purpose

Mensetsu organizes preparation for a specific candidate, target company, role, and job description in a durable workspace. It analyzes candidate evidence, researches the company with source provenance, identifies role-fit gaps, and assembles learning and interview-practice material.

## Positioning

Mensetsu is a structured, evidence-backed preparation workspace rather than a generic interview-coaching chat.

## Operating Context

Candidates provide a resume, target company and role, job-description text or URL, and optionally company URLs and preparation constraints. Workflow execution is asynchronous. Users follow progress and then review match analysis, source-backed company research, a knowledge graph, a learning path, and an interview question book. Workspace owners and operators use account, administration, deployment, and diagnostics workflows documented separately.

## Capabilities and Constraints

- The Rust API owns identity, authorization, workspace state, and persistence; the Python intelligence service owns extraction, research, and workflow execution.
- External company claims require source provenance; generated material must not be presented as verified without review and supporting evidence.
- User-supplied URLs require SSRF protections; uploaded documents are untrusted input and contain personally identifiable information.
- Product capabilities and operational instructions in documentation match the implementation and contracts without fabricated metrics, testimonials, or unverified claims.

## Product Principles

- Ground consequential company and role claims in inspectable evidence.
- Make preparation actionable through visible gaps, ordered learning, and practice materials.
- Explain asynchronous progress and failure states without implying completion that did not occur.
- Keep authorization, privacy, and data ownership explicit across user and operator workflows.

## Accessibility & Inclusion

The interface targets WCAG AA minimum contrast and keyboard-operable navigation and controls across light and dark themes.
