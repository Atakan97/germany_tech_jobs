"""Extract -> validate -> retry once, then return an explicit result."""

import hashlib
import time
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context
from pydantic import ValidationError

from .extraction import ModelExtraction, build_analysis, validate_skill_coverage
from .cloudflare_client import CloudflareClient, CloudflareError
from .prompts import PROMPT_VERSION
from .preparation import PreparedJob, prepare_job
from .request_budget import RequestBudget
from .schemas import AnalysisResult, JobAnalysis, JobInput


class AnalysisState(TypedDict, total=False):
    job: JobInput
    prepared_job: PreparedJob
    raw_extraction: str
    analysis: JobAnalysis | None
    attempts: int
    errors: list[str]
    fatal: bool
    prompt_tokens: int | None
    output_tokens: int | None


def build_analysis_graph(client, request_budget: RequestBudget | None = None):
    def prepare(state: AnalysisState):
        return {"prepared_job": prepare_job(state["job"])}

    def extract(state: AnalysisState):
        try:
            raw_extraction, metadata = client.extract(
                state["prepared_job"], state.get("errors", []), request_budget=request_budget,
            )
            if state.get("attempts", 0) > 0:
                for field in ("prompt_tokens", "output_tokens"):
                    previous_tokens = state.get(field)
                    if previous_tokens is None or metadata[field] is None:
                        metadata[field] = None
                    else:
                        metadata[field] += previous_tokens
            return {"raw_extraction": raw_extraction, "attempts": state.get("attempts", 0) + 1,
                    "analysis": None, "fatal": False, **metadata}
        except CloudflareError as exc:
            failure = {"attempts": state.get("attempts", 0) + 1,
                       "analysis": None, "fatal": True, "errors": [str(exc)]}
            for field in ("prompt_tokens", "output_tokens"):
                current_tokens = getattr(exc, field)
                if state.get("attempts", 0) == 0:
                    failure[field] = current_tokens
                elif current_tokens is None or state.get(field) is None:
                    failure[field] = None
                else:
                    failure[field] = state[field] + current_tokens
            return failure

    def validate(state: AnalysisState):
        try:
            extraction = ModelExtraction.model_validate_json(state["raw_extraction"])
            analysis = build_analysis(extraction, state["prepared_job"])
            validate_skill_coverage(extraction, state["prepared_job"], analysis)
            return {"analysis": analysis, "errors": []}
        except ValidationError as exc:
            errors = [f"{'.'.join(map(str, item['loc']))}: {item['msg']}"
                      for item in exc.errors(include_input=False, include_url=False)[:5]]
            return {"analysis": None, "errors": errors}
        except ValueError as exc:
            return {"analysis": None, "errors": [str(exc)]}

    def after_validate(state: AnalysisState):
        return END if state.get("analysis") is not None or state["attempts"] >= 2 else "extract"

    graph = StateGraph(AnalysisState)
    graph.add_node("prepare", prepare)
    graph.add_node("extract", extract)
    graph.add_node("validate", validate)
    graph.add_edge(START, "prepare")
    graph.add_edge("prepare", "extract")
    graph.add_conditional_edges("extract", lambda state: END if state.get("fatal") else "validate")
    graph.add_conditional_edges("validate", after_validate)
    return graph.compile()


def analyze_job(job: JobInput, client=None, request_budget: RequestBudget | None = None) -> AnalysisResult:
    client = client if client is not None else CloudflareClient()
    started = time.perf_counter()
    # Job descriptions are sent to Cloudflare, but not to an extra tracing service.
    with tracing_context(enabled=False):
        state = build_analysis_graph(client, request_budget).invoke(
            {"job": job, "attempts": 0, "errors": [], "analysis": None},
            config={"recursion_limit": 10},
        )
    return AnalysisResult(
        status="completed" if state.get("analysis") is not None else "failed",
        model=client.model, prompt_version=PROMPT_VERSION,
        source_hash=hashlib.sha256(job.model_dump_json().encode("utf-8")).hexdigest(),
        attempts=state["attempts"], elapsed_seconds=round(time.perf_counter() - started, 3),
        prompt_tokens=state.get("prompt_tokens"), output_tokens=state.get("output_tokens"),
        analysis=state.get("analysis"), errors=state.get("errors", []),
    )
