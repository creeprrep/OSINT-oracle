"""Последовательный анализ дела с ограниченным числом ролей."""

import asyncio
import json
from typing import TypedDict

from fastapi import HTTPException
from langgraph.graph import END, START, StateGraph

from oracle_app.ai.agents import AGENTS
from oracle_app.ai.api import execute_agent
from oracle_app.models import AgentRun


class WorkflowState(TypedDict):
    runs: list[AgentRun]


PRIOR_ROLES = {
    "coordinator": set(),
    "analysis": set(),
    "verification": {"analysis"},
    "graph": {"analysis", "verification"},
    "report": {"coordinator", "analysis", "verification", "graph"},
}


def prior_result(result):
    summary = {key: value for key, value in result.items() if key != "source_ids"}
    if "proposed_relations" in summary:
        summary["proposed_relations"] = [
            {"type": relation["type"], "explanation": relation["explanation"]}
            for relation in summary["proposed_relations"]
        ]
    return summary


async def execute_workflow(case_id, payload, settings, session, report_progress):
    graph = StateGraph(WorkflowState)

    def make_node(name):
        async def run_role(state: WorkflowState):
            await report_progress(f"Анализ: {name}")
            prior = [
                {
                    "role": run.agent,
                    "result": json.dumps(prior_result(run.result), ensure_ascii=False)[:1200],
                }
                for run in state["runs"]
                if run.agent in PRIOR_ROLES[name]
            ]
            run = await execute_agent(
                case_id,
                name,
                payload,
                settings,
                session,
                commit=False,
                persist=False,
                prior_results=prior,
            )
            return {"runs": [*state["runs"], run]}

        return run_role

    previous = START
    for name in AGENTS:
        graph.add_node(name, make_node(name))
        graph.add_edge(previous, name)
        previous = name
    graph.add_edge(previous, END)
    try:
        async with asyncio.timeout(610):
            state = await graph.compile().ainvoke({"runs": []})
    except TimeoutError as error:
        raise HTTPException(504, "Превышено время совместного анализа") from error
    session.add_all(state["runs"])
    await session.flush()
