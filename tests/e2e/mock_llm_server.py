#!/usr/bin/env python3
"""Deterministic OpenAI-compatible mock LLM for Mensetsu E2E runs."""
from __future__ import annotations

import json
import os
import re
import sys
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

KNOWN_SKILLS = (
    ("Distributed Systems", "Architecture"),
    ("Rust", "Systems"),
    ("Python", "Backend"),
    ("Kubernetes", "Cloud"),
    ("PostgreSQL", "Database"),
    ("Docker", "DevOps"),
    ("TypeScript", "Frontend"),
    ("Vue", "Frontend"),
    ("Kafka", "Messaging"),
    ("Linux", "Systems"),
    ("Go", "Systems"),
    ("C++", "Systems"),
    ("Ceph", "Storage"),
    ("Paxos", "Architecture"),
)

SCHEMA_NAMES = {
    "DynamicResumeExtraction",
    "WorkflowRoutingDecision",
    "SearchQueriesOutput",
    "PlanOutput",
    "CompanyResearchOutput",
    "JobAnalysisOutput",
    "TechnicalResearchOutput",
    "InterviewGenerationOutput",
    "CategoryQuestionBatchOutput",
    "EvidenceEvaluatorOutput",
    "CurriculumOutput",
    "CurriculumGraphOutput",
    "LearningUnitBatchOutput",
    "SessionContentOutput",
    "SystemsDeepDiveOutput",
    "AdvisorReview",
    "AgentTaskOutput",
}

QUESTION_CATEGORIES = {
    "resume_deep_dive",
    "project_deep_dive",
    "technical_fundamentals",
    "target_stack",
    "system_design",
    "debugging",
    "behavioral",
}

LOG_PATH = os.environ.get("MOCK_LLM_LOG", "/tmp/mock_llm_requests.log")


def log(event: str, detail: Any) -> None:
    try:
        with open(LOG_PATH, "a") as fh:
            fh.write(f"{time.time()} {event} {detail}\n")
    except Exception:
        pass


def text_of(message: dict[str, Any]) -> str:
    content = message.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                parts.append(str(item.get("text") or item.get("content") or ""))
        return "\n".join(parts)
    if content is None:
        return ""
    return str(content)


def tool_names(request: dict[str, Any]) -> list[str]:
    names = []
    for tool in request.get("tools") or []:
        fn = tool.get("function") if isinstance(tool, dict) else None
        if isinstance(fn, dict) and isinstance(fn.get("name"), str):
            names.append(fn["name"])
    return names


def response_format_schema(request: dict[str, Any]) -> str | None:
    rf = request.get("response_format")
    if isinstance(rf, dict):
        js = rf.get("json_schema")
        if isinstance(js, dict) and isinstance(js.get("name"), str):
            return js["name"]
        if isinstance(rf.get("type"), str) and rf["type"] == "json_object":
            return "json_object"
    return None


def extract_evidence_ids(messages: list[dict[str, Any]]) -> list[str]:
    ids: list[str] = []
    for msg in messages:
        text = text_of(msg)
        for match in re.finditer(r"Evidence saved with ID:\s*(art_[A-Za-z0-9]+)", text):
            ids.append(match.group(1))
        for match in re.finditer(r'"id"\s*:\s*"(art_[A-Za-z0-9]+)"', text):
            ids.append(match.group(1))
    deduped = list(dict.fromkeys(ids))
    if deduped:
        return deduped
    for msg in messages:
        text = text_of(msg)
        for match in re.finditer(r"art_[A-Za-z0-9]{4,}", text):
            if match.group(0) not in deduped:
                deduped.append(match.group(0))
    return deduped


def resume_block(messages: list[dict[str, Any]]) -> str | None:
    for msg in messages:
        content = text_of(msg)
        match = re.search(
            r"<CANDIDATE_RESUME>.*?\n---\n(.*)\n</CANDIDATE_RESUME>", content, re.S
        )
        if match:
            return match.group(1)
    return None


def resume_payload(resume_text: str) -> dict[str, Any]:
    lines = [line.strip() for line in resume_text.splitlines() if line.strip()]
    skills = []
    for name, category in KNOWN_SKILLS:
        pattern = re.compile(rf"(?<![\w+]){re.escape(name)}(?![\w+])", re.I)
        quote = next(
            (line for line in lines if pattern.search(line) and "[REDACTED" not in line), None
        )
        if quote:
            skills.append(
                {
                    "name": name,
                    "category": category,
                    "evidence": [
                        {
                            "skill_or_topic": name,
                            "quote": quote,
                            "context": "Stated in resume",
                            "confidence": 0.9,
                        }
                    ],
                    "confidence": 0.9,
                }
            )
    return {
        "candidate_name": None,
        "summary": None,
        "skills": skills,
        "experience_highlights": [],
    }


def requested_int(messages, regex: str, default: int) -> int:
    for msg in messages:
        content = text_of(msg)
        m = re.search(regex, content)
        if m:
            try:
                return int(m.group(1))
            except Exception:
                pass
    return default


def requested_question_batch(messages) -> tuple[str, int, int]:
    category = "system_design"
    part = 1
    count = requested_int(messages, r'"count":\s*(\d+)', 3)
    for msg in messages:
        content = text_of(msg)
        if '"target_category"' in content:
            c = re.search(r'"target_category":\s*"([^"]+)"', content)
            p = re.search(r'"batch_part":\s*(\d+)', content)
            if c:
                category = c.group(1)
            if p:
                part = int(p.group(1))
            break
    if category not in QUESTION_CATEGORIES:
        category = "system_design"
    return category, part, count


def extract_snippet(messages) -> tuple[str, str]:
    url = "https://www.python.org/about/"
    for msg in reversed(messages):
        text = text_of(msg)
        if "<EXTERNAL_SOURCE_CONTENT>" not in text:
            continue
        m = re.search(r"<EXTERNAL_SOURCE_CONTENT>.*?\n---\n(.*)\n</EXTERNAL_SOURCE_CONTENT>", text, re.S)
        if not m:
            continue
        raw = m.group(1).strip()
        if raw.startswith("Title:"):
            parts = raw.split("\n\n", 1)
            if len(parts) == 2:
                raw = parts[1].strip()
        snippet = raw[:180].strip()
        if snippet:
            return url, snippet
    return url, "Evidence snippet"


def saved_evidence(messages) -> list[str]:
    ids: list[str] = []
    for msg in messages:
        if msg.get("role") != "tool":
            continue
        text = text_of(msg)
        for match in re.finditer(r"Evidence saved with ID:\s*(art_[A-Za-z0-9]+)", text):
            ids.append(match.group(1))
    return list(dict.fromkeys(ids))


def build_payload(schema: str, messages) -> dict[str, Any]:
    evs = extract_evidence_ids(messages)
    saved = saved_evidence(messages)
    if saved:
        evs = list(dict.fromkeys(saved + evs))
    if not evs:
        evs = ["art_ev_0"]
    primary = evs[0]
    if schema == "DynamicResumeExtraction":
        block = resume_block(messages)
        if block:
            return resume_payload(block)
        return {"candidate_name": None, "summary": None, "skills": [], "experience_highlights": []}
    if schema == "WorkflowRoutingDecision":
        return {
            "selected_workflow": "hybrid",
            "confidence": 0.99,
            "reasoning": "Local mock router selects hybrid for the E2E flow.",
            "extracted_company": None,
            "extracted_role": None,
        }
    if schema == "SearchQueriesOutput":
        company = "Target Company"
        for msg in messages:
            m = re.search(r"Company:\s*(.+)", text_of(msg))
            if m:
                company = m.group(1).strip()
                break
        return {
            "queries": [
                f'"{company}" engineering architecture',
                f'"{company}" production tech stack',
                f'"{company}" systems engineering blog',
            ]
        }
    if schema == "PlanOutput":
        return {
            "tasks": [
                {
                    "id": "dyn_task_1",
                    "name": "Research Company",
                    "assigned_agent": "company-research",
                    "dependencies": [],
                    "required": False,
                },
                {
                    "id": "dyn_task_2",
                    "name": "Research Technology",
                    "assigned_agent": "technical-research",
                    "dependencies": ["dyn_task_1"],
                    "required": True,
                },
            ],
            "summary": "Plan with 2 tasks",
        }
    if schema == "AdvisorReview":
        return {
            "verdict": "approve",
            "issue": "none",
            "reason": "Deliverable satisfies the objective and output contract.",
            "target_stage": None,
            "recovery_strategy": None,
        }
    if schema == "AgentTaskOutput":
        return {
            "summary": "Grounded research confirms distributed systems experience.",
            "claims": ["Verified evidence exists."],
            "tools_used": [],
            "status": "completed",
            "confidence": 0.95,
        }
    if schema == "SessionContentOutput":
        sid = "ses_1_internals"
        title = "Systems Internals"
        for msg in messages:
            text = text_of(msg)
            m = re.search(r'"session_id":\s*"([^"]+)"', text)
            if m:
                sid = m.group(1)
            t = re.search(r'"title":\s*"([^"]+)"', text)
            if t:
                title = t.group(1)
        return {
            "session_id": sid,
            "title": title,
            "estimated_minutes": 20,
            "focus_area": "Architecture mechanics",
            "content_markdown": "Detailed session walkthrough. " + ("Systems design, invariants, failure modes, and code traces. " * 12),
            "summary": "Structured session notes.",
        }
    if schema == "SystemsDeepDiveOutput":
        return {
            "summary": "Deep dive into production subsystem.",
            "subsystem": "storage",
            "evidence_ids": evs[:2] if len(evs) >= 2 else evs,
            "findings": ["Compaction latency", "Replication throughput"],
        }
    if schema in {"CurriculumGraphOutput", "LearningUnitBatchOutput", "CurriculumOutput"}:
        skills = [
            {
                "name": f"Skill {i}",
                "slug": f"skill-{i}",
                "category": "Systems",
                "candidate_status": "in_progress",
                "importance": "mandatory",
            }
            for i in range(12)
        ]
        relations = [
            {"source": f"Skill {i}", "target": f"Skill {i + 1}", "relation": "prerequisite"}
            for i in range(10)
        ]
        units = [
            {
                "skill": f"Skill {i}",
                "title": f"Unit {i}",
                "prerequisites": [],
                "estimated_minutes": 45,
                "summary": "Summary",
                "lesson_notes": "Key takeaways and invariants.",
                "deep_dive_markdown": f"Deep dive on skill {i} " + "X" * 420,
                "evidence_ids": [evs[i % len(evs)]],
            }
            for i in range(6)
        ]
        requested_units = requested_int(messages, r'"required_units":\s*(\d+)', 6)
        shaped_units = units[: max(1, min(6, requested_units))]
        if schema == "CurriculumGraphOutput":
            return {"skills": skills, "relations": relations, "summary": "Knowledge graph"}
        if schema == "LearningUnitBatchOutput":
            target_skill = "Skill 0"
            for msg in messages:
                content = text_of(msg)
                m = re.search(r"learning unit for ([^.]+)\.", content)
                if m:
                    target_skill = m.group(1).strip()
                    break
                m = re.search(r'"name":\s*"([^"]+)"', content)
                if '"target_skills"' in content and m:
                    target_skill = m.group(1)
                    break
            return {
                "learning_units": [
                    {
                        "skill": target_skill,
                        "title": f"Unit for {target_skill}",
                        "prerequisites": [],
                        "estimated_minutes": 45,
                        "summary": f"Summary for {target_skill}",
                        "lesson_notes": "Key takeaways and invariants.",
                        "deep_dive_markdown": f"Deep dive on {target_skill} " + "X" * 420,
                        "evidence_ids": [evs[0]],
                    }
                ],
                "summary": "Learning units",
            }
        return {
            "skills": skills,
            "relations": relations,
            "learning_units": shaped_units,
            "summary": "Knowledge graph and curriculum",
        }
    if schema in {"InterviewGenerationOutput", "CategoryQuestionBatchOutput"}:
        category, part, count = requested_question_batch(messages)
        if schema == "InterviewGenerationOutput":
            count = max(count, 15)
        questions = []
        for i in range(count):
            questions.append(
                {
                    "question": f"Explain distributed consensus for {category} batch {part} item {i}?",
                    "category": category,
                    "difficulty": "medium",
                    "rationale": "Core stack",
                    "skills_tested": ["Skill 0"],
                    "interviewer_intent": "Assess consensus knowledge",
                    "expected_signals": ["Consensus mechanics", "Leader election"],
                    "answer_outline": ["Leader election", "Log replication", "Safety guarantees"],
                    "pitfalls": ["Over-simplification", "Ignoring partitions"],
                    "follow_ups": [
                        "How to handle network partitions?",
                        "How does log compaction work?",
                    ],
                    "evidence_ids": [primary],
                }
            )
        return {"questions": questions, "summary": "Question batch"}

    # Default rich payload carrying fields for Company/Job/Technical/EvidenceEvaluator.
    questions_count = requested_int(messages, r'"count":\s*(\d+)', 3)
    q_category, q_part, _ = requested_question_batch(messages)
    payload = {
        "overview": "Global distributed systems engineering organization.",
        "business_model": "Enterprise SaaS and cloud infrastructure.",
        "engineering_culture": ["Ownership", "High availability"],
        "operational_realities": ["Multi-region edge operations"],
        "tech_stack": [
            {
                "name": "Rust",
                "category": "Language",
                "evidence_ids": evs[:4],
                "verified": True,
                "notes": "Core engine",
            }
        ],
        "architecture_notes": ["Event-driven distributed systems"],
        "interview_process_notes": ["Technical architecture round"],
        "claims": [
            {
                "statement": f"Platform uses Rust and distributed systems ({i})",
                "category": "architecture",
                "confidence": 0.95,
                "evidence_ids": [evs[i % len(evs)]],
            }
            for i in range(8)
        ],
        "summary": "Grounded research confirms distributed systems and Rust.",
        "role_summary": "Senior systems engineering role.",
        "requirements": [
            {
                "skill": "Rust",
                "level": "expert",
                "required": "required",
                "quote": "Strong systems programming experience in Rust.",
            }
        ],
        "responsibilities": ["Design distributed systems"],
        "seniority_signals": ["Staff level ownership"],
        "evidence_ids": [primary],
        "topics": [
            {
                "name": "Consensus",
                "why_it_matters": "Core consensus",
                "key_concepts": ["Raft"],
                "pitfalls": ["Split brain"],
                "evidence_ids": evs[:4],
            }
        ],
        "architecture_topology": {"system_type": "distributed_system"},
        "questions": [
            {
                "question": f"Explain consensus for {q_category} batch {q_part} item {i}?",
                "category": q_category,
                "difficulty": "medium",
                "rationale": "Core stack",
                "skills_tested": ["Skill 0"],
                "interviewer_intent": "Assess consensus knowledge",
                "expected_signals": ["Raft mechanics", "Leader election"],
                "answer_outline": ["Leader election", "Log replication", "Safety guarantees"],
                "pitfalls": ["Over-simplification", "Ignoring partitions"],
                "follow_ups": [
                    "How to handle network partitions?",
                    "How does log compaction work?",
                ],
                "evidence_ids": [primary],
            }
            for i in range(questions_count)
        ],
        "overall_match_ratio": 0.92,
        "strengths": [
            {
                "skill": f"Rust {i}",
                "evidence_quote": "Production Rust experience",
                "relevance": "high",
            }
            for i in range(3)
        ],
        "gaps": [
            {
                "skill": f"Kubernetes {i}",
                "requirement_quote": "Kubernetes operations",
                "importance": "required",
                "recommended_focus": "Kubernetes operators",
            }
            for i in range(3)
        ],
        "risks": ["Scaling limits"],
        "wording_improvements": [],
        "claim_verdicts": [
            {
                "claim_statement": "Platform uses Rust",
                "verified": True,
                "verdict_explanation": "Verified in evidence",
                "evidence_ids": [primary],
                "confidence": 0.95,
            }
        ],
        "skills": [
            {
                "name": f"Skill {i}",
                "slug": f"skill-{i}",
                "category": "Systems",
                "candidate_status": "in_progress",
                "importance": "mandatory",
            }
            for i in range(12)
        ],
        "relations": [
            {"source": f"Skill {i}", "target": f"Skill {i + 1}", "relation": "prerequisite"}
            for i in range(10)
        ],
        "learning_units": [
            {
                "skill": f"Skill {i}",
                "title": f"Unit {i}",
                "prerequisites": [],
                "estimated_minutes": 45,
                "summary": "Summary",
                "deep_dive_markdown": f"Deep dive on skill {i} " + "X" * 420,
                "evidence_ids": [evs[i % len(evs)]],
            }
            for i in range(6)
        ],
    }
    return payload


def make_tool_call_response(tool_name: str, args: dict[str, Any], model: str) -> dict[str, Any]:
    return {
        "id": f"chatcmpl-{uuid.uuid4().hex}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": model,
        "choices": [
            {
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [
                        {
                            "id": f"call_{uuid.uuid4().hex[:12]}",
                            "type": "function",
                            "function": {
                                "name": tool_name,
                                "arguments": json.dumps(args, ensure_ascii=False),
                            },
                        }
                    ],
                },
                "finish_reason": "tool_calls",
            }
        ],
        "usage": {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
    }


def make_content_response(content: str, model: str) -> dict[str, Any]:
    return {
        "id": f"chatcmpl-{uuid.uuid4().hex}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": model,
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": content},
                "finish_reason": "stop",
            }
        ],
        "usage": {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
    }


def handle_chat(request: dict[str, Any]) -> dict[str, Any]:
    messages = request.get("messages") or []
    names = tool_names(request)
    rf_schema = response_format_schema(request)
    schema_tools = [n for n in names if n in SCHEMA_NAMES]
    output_schema = schema_tools[-1] if schema_tools else None
    if rf_schema in SCHEMA_NAMES and not output_schema:
        output_schema = rf_schema
    log(
        "REQ",
        {
            "model": request.get("model"),
            "roles": [m.get("role") for m in messages],
            "tools": names,
            "output": output_schema,
            "rf": rf_schema,
            "stream": request.get("stream"),
        },
    )
    model = str(request.get("model") or "mock-model")
    if output_schema is None:
        return make_content_response("Mock response", model)

    # Tool-enabled research agents (dynamic workflow): collect evidence before final output.
    action_tools = set(names)
    if output_schema in {"CompanyResearchOutput", "TechnicalResearchOutput", "JobAnalysisOutput"} and (
        "read_source" in action_tools or "save_evidence" in action_tools
    ):
        tool_msgs = [m for m in messages if m.get("role") == "tool"]
        saved = saved_evidence(messages)
        required = 1 if output_schema == "JobAnalysisOutput" else 4
        read_attempted = any(
            "<EXTERNAL_SOURCE_CONTENT>" in text_of(m) or "Error reading" in text_of(m)
            for m in tool_msgs
        )
        if "read_source" in action_tools and not read_attempted:
            return make_tool_call_response(
                "read_source", {"url": "https://www.python.org/about/"}, model
            )
        if "save_evidence" in action_tools and len(saved) < required:
            url, snippet = extract_snippet(messages)
            return make_tool_call_response(
                "save_evidence",
                {
                    "source_url": url,
                    "title": f"Evidence {len(saved) + 1}",
                    "snippet": snippet,
                    "confidence": 0.95,
                },
                model,
            )

    payload = build_payload(output_schema, messages)
    if rf_schema in SCHEMA_NAMES and output_schema == rf_schema and output_schema not in names:
        return make_content_response(json.dumps(payload), model)
    return make_tool_call_response(output_schema, payload, model)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt: str, *args: Any) -> None:
        pass

    def _send(self, status: int, body: bytes, content_type: str = "application/json") -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if self.path.endswith("/models"):
            body = json.dumps({"object": "list", "data": [{"id": "mock-model", "object": "model"}]}).encode()
            self._send(200, body)
        else:
            self._send(200, b'{"status":"ok"}')

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            request = json.loads(raw.decode("utf-8"))
        except Exception:
            self._send(400, b'{"error":"invalid json"}')
            return
        if self.path.endswith("/embeddings"):
            inputs = request.get("input")
            if isinstance(inputs, str):
                inputs = [inputs]
            data = [
                {"object": "embedding", "index": i, "embedding": [0.01] * 384}
                for i, _ in enumerate(inputs or [])
            ]
            self._send(200, json.dumps({"object": "list", "data": data, "model": "mock-embed"}).encode())
            return
        if "chat" in self.path or "completions" in self.path:
            try:
                response = handle_chat(request)
            except Exception as exc:
                log("ERROR", repr(exc))
                self._send(500, json.dumps({"error": str(exc)}).encode())
                return
            self._send(200, json.dumps(response).encode())
            return
        self._send(404, b'{"error":"not found"}')


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 18080
    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    print(f"mock llm listening on 0.0.0.0:{port}", flush=True)
    server.serve_forever()
