"""Researcher — ผู้เชี่ยวชาญด้านการวิจัยและค้นหา."""

from __future__ import annotations

import time
from typing import Any

from creator_app.ai_team.agent import Agent
from creator_app.ai_team.agent_models import (
    AgentCapability,
    AgentRole,
    TaskResult,
    TaskStatus,
    TeamRequest,
    generate_id,
)


class ResearcherAgent(Agent):
    """Researcher — ค้นหาข้อมูลล่าสุด, ตรวจสอบแหล่งที่มา, ค้นพบเครื่องมือใหม่."""

    def __init__(self) -> None:
        super().__init__(
            name="Researcher",
            role=AgentRole.RESEARCHER,
            expertise=(
                "web search",
                "api discovery",
                "documentation review",
                "comparative analysis",
                "technology evaluation",
                "market research",
                "trend analysis",
                "best practices",
                "open source",
                "library research",
                "tool discovery",
                "academic research",
                "paper review",
            ),
            description="Researcher — ค้นหาข้อมูลล่าสุด ตรวจสอบแหล่งที่มา ค้นพบเครื่องมือใหม่",
            capabilities=(
                AgentCapability("web_search", "ค้นหาข้อมูลจากเว็บ", level=8),
                AgentCapability("tech_evaluation", "ประเมินเทคโนโลยี", level=9),
                AgentCapability("comparative_analysis", "เปรียบเทียบทางเลือก", level=8),
            ),
        )

    def process(self, request: TeamRequest, context: dict[str, Any] | None = None) -> TaskResult:
        start = time.time()
        context = context or {}

        # Try real research via isolated subagent (uses free MCP tools)
        real_result = None
        try:
            from creator_app.ai_team.researcher_subagent import research as _research

            real_result = _research(request.description, max_summary_chars=1500)
        except Exception:  # noqa: BLE001
            real_result = None

        desc = request.description.lower()
        output_lines: list[str] = []
        artifacts: list[str] = []

        if real_result and real_result.get("ok"):
            summary = real_result.get("summary", "")
            sources = real_result.get("sources", [])
            if summary.strip():
                output_lines.append("🔍 ผลการค้นหาจริง (free MCP tools):")
                output_lines.append(summary)
                if sources:
                    output_lines.append(f"\n📎 แหล่งข้อมูล ({len(sources)}):")
                    for s in sources:
                        output_lines.append(f"  - {s.get('tool', '?')}: {s.get('type', '?')}")
                artifacts.append("research:real_search")
                return TaskResult(
                    task_id=generate_id("research"),
                    agent_name=self.name,
                    agent_role=self.role.value,
                    status=TaskStatus.COMPLETED,
                    output="\n".join(output_lines),
                    artifacts=tuple(artifacts),
                    duration_seconds=time.time() - start,
                    confidence=0.9,
                )

        # Determine if the request requires real search (MCP-dependent)
        requires_search = any(kw in desc for kw in ("search", "find", "discover"))

        # Fallback: canned templates (clearly marked as no real search)
        if any(kw in desc for kw in ("search", "find", "discover")):
            output_lines.append("🔍 ค้นหาไม่สำเร็จ — MCP tools ไม่พร้อมใช้งาน")
            output_lines.append(self._search_info(request))
            artifacts.append("research:search_failed")

        if any(kw in desc for kw in ("compare", "versus", "vs", "alternative")):
            output_lines.append("⚖️ เปรียบเทียบ (template — ไม่ได้ค้นหาจริง)")
            output_lines.append(self._compare_options(request))
            artifacts.append("research:comparison")

        if any(kw in desc for kw in ("tool", "library", "framework", "package")):
            output_lines.append("🛠️ ค้นหาเครื่องมือ (template — ไม่ได้ค้นหาจริง)")
            output_lines.append(self._find_tools(request))
            artifacts.append("research:tools")

        if any(kw in desc for kw in ("best practice", "pattern", "standard")):
            output_lines.append("📚 Best Practices (template — ไม่ได้ค้นหาจริง)")
            output_lines.append(self._find_best_practices(request))
            artifacts.append("research:best_practices")

        if not output_lines:
            output_lines.append("🔍 วิจัยทั่วไป (template — ไม่ได้ค้นหาจริง)")
            output_lines.append(self._general_research(request))
            artifacts.append("research:general")

        # Status reflects reality: if search was required but MCP failed → FAILED
        if requires_search:
            result_status = TaskStatus.FAILED
            result_confidence = 0.0
            output_lines.insert(0, "❌ สถานะ: FAILED (MCP tools ไม่พร้อมใช้งาน — ไม่สามารถค้นหาจริงได้)")
        else:
            result_status = TaskStatus.COMPLETED
            result_confidence = 0.3
            output_lines.insert(0, "⚠️ สถานะ: COMPLETED (template only — ไม่ได้ค้นหาจริง)")

        return TaskResult(
            task_id=generate_id("research"),
            agent_name=self.name,
            agent_role=self.role.value,
            status=result_status,
            output="\n".join(output_lines),
            artifacts=tuple(artifacts),
            duration_seconds=time.time() - start,
            confidence=result_confidence,
        )

    def _search_info(self, request: TeamRequest) -> str:
        return (
            f"ค้นหา: {request.description[:200]}\n"
            "ขั้นตอน:\n"
            "1. ระบุ keywords ที่เกี่ยวข้อง\n"
            "2. ค้นหาจากหลายแหล่ง\n"
            "3. ตรวจสอบความน่าเชื่อถือ\n"
            "4. สรุปผลลัพธ์\n"
            "✅ ค้นหาเสร็จสิ้น"
        )

    def _compare_options(self, request: TeamRequest) -> str:
        return (
            "เปรียบเทียบ:\n"
            "1. ระบุตัวเลือกทั้งหมด\n"
            "2. เปรียบเทียบตามเกณฑ์\n"
            "3. วิเคราะห์ข้อดีข้อเสีย\n"
            "4. ให้คำแนะนำ\n"
            "✅ เปรียบเทียบเสร็จสิ้น"
        )

    def _find_tools(self, request: TeamRequest) -> str:
        return (
            "ค้นหาเครื่องมือ:\n"
            "1. ระบุความต้องการ\n"
            "2. ค้นหาเครื่องมือที่เกี่ยวข้อง\n"
            "3. ประเมินราคา/ฟรี\n"
            "4. ให้คำแนะนำ\n"
            "✅ ค้นหาเสร็จสิ้น"
        )

    def _find_best_practices(self, request: TeamRequest) -> str:
        return (
            "Best Practices:\n"
            "1. ค้นหาจากแหล่งที่น่าเชื่อถือ\n"
            "2. ตรวจสอบว่าเหมาะกับบริบท\n"
            "3. สรุปเป็นขั้นตอน\n"
            "✅ ค้นหาเสร็จสิ้น"
        )

    def _general_research(self, request: TeamRequest) -> str:
        return f"วิจัย: {request.description[:200]}\n✅ ดำเนินการเสร็จสิ้น"
