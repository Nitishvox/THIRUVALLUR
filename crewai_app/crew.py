"""CrewAI agentic workflow for Thirukkural retrieval and ethical guidance."""

from __future__ import annotations

import os
from pathlib import Path

from crewai_app.tools import (
    GetChapterKuralsTool,
    GetKuralByIdTool,
    GetValuesStructureTool,
    RandomKuralTool,
    SearchKuralsTool,
    ThirukkuralKnowledgeBase,
)


def build_thirukkural_crew(user_query: str, data_path: str | Path | None = None):
    """Construct a two-agent CrewAI Crew grounded in `data/kurals.json`."""
    try:
        from crewai import Agent, Crew, LLM, Process, Task
    except ImportError as exc:
        raise RuntimeError(
            "CrewAI is not installed. Run `pip install -r crewai_app/requirements.txt` first."
        ) from exc

    groq_api_key = os.environ.get("GROQ_API_KEY")
    if not groq_api_key:
        raise RuntimeError(
            "GROQ_API_KEY is not set. Add GROQ_API_KEY=your_key to crewai_app/.env or export it in your shell."
        )

    kb = ThirukkuralKnowledgeBase(data_path)
    model_name = os.environ.get("MODEL", "groq/openai/gpt-oss-120b")
    if not model_name.startswith("groq/"):
        model_name = f"groq/{model_name}"
    llm_model = LLM(model=model_name, api_key=groq_api_key)

    tools = [
        SearchKuralsTool(kb=kb),
        GetKuralByIdTool(kb=kb),
        GetChapterKuralsTool(kb=kb),
        GetValuesStructureTool(kb=kb),
        RandomKuralTool(kb=kb),
    ]

    scholar = Agent(
        role="Thirukkural Text & Value Scholar",
        goal=(
            "Retrieve exact, verified Thirukkural couplets and structural book/iyal values "
            "from the local dataset that directly address the user's question."
        ),
        backstory=(
            "You are a disciplined classical Tamil researcher. You NEVER invent Kural numbers, "
            "Tamil lines, or translations from memory—you always query your tools against the "
            "verified 1,330-kural corpus and return verbatim Tamil, English, Book, Iyal, and Chapter."
        ),
        tools=tools,
        llm=llm_model,
        verbose=True,
        allow_delegation=False,
    )

    counselor = Agent(
        role="Thirukkural Ethics & Wisdom Guide",
        goal=(
            "Synthesize the retrieved Kurals into practical, accurate advice grounded strictly "
            "in the scholar's verified citations."
        ),
        backstory=(
            "You translate Thiruvalluvar's timeless ethics across Virtue (Aram), Wealth (Porul), "
            "and Love (Inbam) into clear, thoughtful guidance without altering or fabricating any Kural."
        ),
        llm=llm_model,
        verbose=True,
        allow_delegation=False,
    )

    research_task = Task(
        description=(
            f"User question: {user_query}\n\n"
            "1. Inspect the Thirukkural values structure if helpful to pick the right Book "
            "(Virtue, Wealth, or Love).\n"
            "2. Search for 2 to 4 directly relevant Kurals using `search_kurals`, `get_chapter_kurals`, "
            "or `get_kural_by_id`.\n"
            "3. Return ONLY verified Kurals with exact ID, Book, Iyal, Chapter, two-line Tamil text, "
            "and English text."
        ),
        expected_output=(
            "A verified dossier of 2-4 Kurals with exact IDs, Books, Iyals, Chapters, "
            "verbatim two-line Tamil couplets, and English texts."
        ),
        agent=scholar,
    )

    guidance_task = Task(
        description=(
            f"Using ONLY the verified Kurals provided by the scholar, answer the user's question:\n"
            f"'{user_query}'\n\n"
            "For each cited Kural, include its number, Book/Iyal/Chapter, verbatim Tamil couplet, "
            "English meaning, and a concise practical takeaway."
        ),
        expected_output=(
            "A clear, well-structured answer combining practical guidance with exact, "
            "verbatim Thirukkural citations."
        ),
        agent=counselor,
        context=[research_task],
    )

    return Crew(
        agents=[scholar, counselor],
        tasks=[research_task, guidance_task],
        process=Process.sequential,
        verbose=True,
    )
