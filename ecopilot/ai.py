"""Minimal, honest Google Gemini API integration for EcoPilot Phase 5.

Role in the EcoPilot architecture:
- Understands natural-language tasks (`analyze_task_with_gemini`) and extracts
  structured task/length/profile hints that feed the deterministic `DecisionEngine`.
- Generates optional plain-English recommendation narratives grounded strictly
  in `DecisionEngine` telemetry (`explain_recommendation_with_gemini`).
- Optionally executes a prompt against the Google Gemini API (`run_prompt_with_gemini`).

Honesty & integrity guarantees:
- Never modifies or replaces deterministic environmental scoring, benchmarks,
  or constraints in `DecisionEngine`.
- Never fabricates energy, carbon, water, benchmark scores, or USD pricing.
- Explicitly distinguishes models executable via the connected Google Gemini API
  from benchmark-only recommendations across other providers (`OpenAI`,
  `Anthropic`, `DeepSeek`, etc.).
- Uses only Python standard library networking (`urllib.request`, `json`) with
  strict timeouts and graceful failure modes (`missing_key`, `timeout`,
  `api_error`, `invalid_response`). Never logs or exposes `GEMINI_API_KEY`.
"""

from __future__ import annotations

import json
import os
import re
import socket
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable

from .data import ENV_METRICS, LENGTH_ORDER
from .engine import PRIORITY_PROFILES, DecisionEngine, Recommendation
from .tasks import TASK_ORDER, TASKS, classify_text

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash"
GEMINI_ENDPOINT_TMPL = (
    "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
)
DEFAULT_TIMEOUT_S = 15.0

HttpPostFn = Callable[[str, dict[str, str], dict[str, Any], float], tuple[int, str]]


@dataclass(frozen=True)
class ExecutionCapability:
    """Honest runtime execution status for a dataset-recommended model."""

    model: str
    company: str
    executable: bool
    provider_label: str
    runtime_model: str | None
    message: str


@dataclass(frozen=True)
class AIAnalysisResult:
    """Structured task analysis returned by Gemini or graceful deterministic fallback."""

    status: str  # "ok" | "missing_key" | "timeout" | "api_error" | "invalid_response" | "empty_input"
    task_key: str
    recommended_length: str
    recommended_profile: str
    summary: str
    requirements: list[str] = field(default_factory=list)
    rationale: str = ""
    model_used: str = ""
    error_detail: str = ""


@dataclass(frozen=True)
class AITextResult:
    """Text generation outcome (recommendation explanation or live prompt response)."""

    status: str  # "ok" | "missing_key" | "timeout" | "api_error" | "invalid_response" | "empty_input"
    text: str = ""
    model_used: str = ""
    error_detail: str = ""


def configured_gemini_model() -> str:
    """Return the configured free-tier Gemini model ID."""
    val = os.environ.get("GEMINI_MODEL", DEFAULT_GEMINI_MODEL).strip()
    return val or DEFAULT_GEMINI_MODEL


def get_gemini_api_key() -> str | None:
    """Read `GEMINI_API_KEY` from environment or Streamlit secrets without logging."""
    env_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if env_key:
        return env_key
    try:
        import streamlit as st

        sec = st.secrets
        if sec is not None and "GEMINI_API_KEY" in sec:
            sec_val = str(sec["GEMINI_API_KEY"]).strip()
            if sec_val:
                return sec_val
    except Exception:
        pass
    return None


def execution_capability_for(
    model_name: str,
    company: str,
    *,
    api_configured: bool,
    runtime_model: str | None = None,
) -> ExecutionCapability:
    """Report honestly whether EcoPilot can actually execute `model_name` via Gemini."""
    rt_model = runtime_model or configured_gemini_model()
    is_gemini = (company or "").strip().lower() == "google" and "gemini" in (model_name or "").lower()
    if is_gemini:
        if api_configured:
            return ExecutionCapability(
                model=model_name,
                company=company,
                executable=True,
                provider_label="Google Gemini API (connected)",
                runtime_model=rt_model,
                message=(
                    f"Live execution available via Google Gemini API ({rt_model}). "
                    f"Benchmark telemetry reflects the {model_name} dataset snapshot."
                ),
            )
        return ExecutionCapability(
            model=model_name,
            company=company,
            executable=False,
            provider_label="Google Gemini API (API key not set)",
            runtime_model=rt_model,
            message=(
                f"{model_name} belongs to Google Gemini, but GEMINI_API_KEY is not set. "
                "Configure GEMINI_API_KEY to enable live Gemini execution."
            ),
        )

    provider = company or "External provider"
    extra = (
        f" Live execution inside EcoPilot routes strictly via Google Gemini ({rt_model}), not {model_name}."
        if api_configured
        else f" Only Google Gemini ({rt_model}) can be invoked directly when GEMINI_API_KEY is set."
    )
    return ExecutionCapability(
        model=model_name,
        company=provider,
        executable=False,
        provider_label=f"Benchmark-only recommendation ({provider} API not connected)",
        runtime_model=rt_model if api_configured else None,
        message=(
            f"Recommended from published benchmarks for {provider} (external provider API not connected)."
            + extra
        ),
    )


def _default_http_post(
    url: str, headers: dict[str, str], payload: dict[str, Any], timeout_s: float
) -> tuple[int, str]:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url=url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            body = resp.read().decode("utf-8", errors="replace")
            return int(getattr(resp, "status", 200)), body
    except urllib.error.HTTPError as exc:
        err_body = ""
        try:
            err_body = exc.read().decode("utf-8", errors="replace")
        except Exception:
            pass
        return int(exc.code), err_body


def _redact_secret(text: str, api_key: str) -> str:
    if api_key and api_key in text:
        return text.replace(api_key, "[REDACTED]")
    return text


def _extract_candidate_text(response_json: dict[str, Any]) -> str:
    candidates = response_json.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        raise ValueError("Missing candidates array in Gemini response.")
    first = candidates[0]
    if not isinstance(first, dict):
        raise ValueError("Malformed candidate entry in Gemini response.")
    content = first.get("content")
    if not isinstance(content, dict):
        raise ValueError("Missing content block in Gemini candidate.")
    parts = content.get("parts")
    if not isinstance(parts, list) or not parts:
        raise ValueError("Missing content parts in Gemini candidate.")
    texts = [p.get("text", "") for p in parts if isinstance(p, dict) and isinstance(p.get("text"), str)]
    joined = "\n".join(t for t in texts if t.strip()).strip()
    if not joined:
        raise ValueError("Empty text payload in Gemini candidate.")
    return joined


def _strip_json_fences(raw: str) -> str:
    cleaned = raw.strip()
    m = re.match(r"^```(?:json)?\s*(.*?)\s*```$", cleaned, flags=re.DOTALL | re.IGNORECASE)
    return m.group(1).strip() if m else cleaned


def call_gemini(
    prompt: str,
    *,
    api_key: str | None = None,
    model: str | None = None,
    response_mime_type: str = "text/plain",
    temperature: float = 0.2,
    timeout_s: float = DEFAULT_TIMEOUT_S,
    http_post: HttpPostFn | None = None,
) -> AITextResult:
    """Invoke the official Gemini REST `generateContent` endpoint safely."""
    clean_prompt = (prompt or "").strip()
    if not clean_prompt:
        return AITextResult(status="empty_input", error_detail="Prompt cannot be empty.")

    resolved_key = (api_key if api_key is not None else get_gemini_api_key()) or ""
    resolved_key = resolved_key.strip()
    if not resolved_key:
        return AITextResult(
            status="missing_key",
            error_detail=(
                "GEMINI_API_KEY is not configured. Deterministic EcoPilot routing remains active."
            ),
        )

    target_model = (model or configured_gemini_model()).strip() or DEFAULT_GEMINI_MODEL
    url = GEMINI_ENDPOINT_TMPL.format(model=target_model)
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": resolved_key,
    }
    payload = {
        "contents": [{"parts": [{"text": clean_prompt}]}],
        "generationConfig": {
            "temperature": float(temperature),
            "responseMimeType": response_mime_type,
        },
    }
    sender = http_post or _default_http_post

    try:
        status_code, body = sender(url, headers, payload, timeout_s)
    except (TimeoutError, socket.timeout):
        return AITextResult(
            status="timeout",
            model_used=target_model,
            error_detail=f"Gemini API request timed out after {timeout_s:.0f}s.",
        )
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, (TimeoutError, socket.timeout)):
            return AITextResult(
                status="timeout",
                model_used=target_model,
                error_detail=f"Gemini API request timed out after {timeout_s:.0f}s.",
            )
        reason_txt = _redact_secret(str(exc.reason or exc), resolved_key)
        return AITextResult(
            status="api_error",
            model_used=target_model,
            error_detail=f"Network error contacting Gemini API: {reason_txt}",
        )
    except Exception as exc:
        return AITextResult(
            status="api_error",
            model_used=target_model,
            error_detail=f"Unexpected Gemini API error: {_redact_secret(str(exc), resolved_key)}",
        )

    if status_code >= 400:
        if status_code in (401, 403):
            msg = f"Gemini API authentication rejected (HTTP {status_code}). Check GEMINI_API_KEY."
        elif status_code == 429:
            msg = "Gemini API rate limit or free-tier quota exceeded (HTTP 429)."
        else:
            msg = f"Gemini API returned HTTP {status_code}."
        return AITextResult(status="api_error", model_used=target_model, error_detail=msg)

    try:
        parsed = json.loads(body)
        if not isinstance(parsed, dict):
            raise ValueError("Top-level Gemini response is not a JSON object.")
        text = _extract_candidate_text(parsed)
    except Exception as exc:
        return AITextResult(
            status="invalid_response",
            model_used=target_model,
            error_detail=f"Invalid Gemini API response format: {exc}",
        )

    return AITextResult(status="ok", text=text, model_used=target_model)


def analyze_task_with_gemini(
    task_text: str,
    *,
    api_key: str | None = None,
    model: str | None = None,
    timeout_s: float = DEFAULT_TIMEOUT_S,
    http_post: HttpPostFn | None = None,
) -> AIAnalysisResult:
    """Classify a natural-language task and extract EcoPilot routing hints via Gemini."""
    fallback_task, _ = classify_text(task_text or "")
    clean = (task_text or "").strip()
    if not clean:
        return AIAnalysisResult(
            status="empty_input",
            task_key="general",
            recommended_length="Medium",
            recommended_profile="green",
            summary="",
            error_detail="Enter a natural-language task before running AI analysis.",
        )

    task_catalog = "\n".join(
        f"- {k}: {TASKS[k].label} ({TASKS[k].description})" for k in TASK_ORDER
    )
    analysis_prompt = (
        "Analyze the user's AI task and map it strictly to EcoPilot's routing taxonomy.\n"
        "Return ONLY a JSON object with these exact keys:\n"
        '  "task_key": one of ' + json.dumps(list(TASK_ORDER)) + ",\n"
        '  "recommended_length": one of ' + json.dumps(list(LENGTH_ORDER)) + ",\n"
        '  "recommended_profile": one of ' + json.dumps(list(PRIORITY_PROFILES)) + ",\n"
        '  "summary": concise 1-sentence description of the user goal,\n'
        '  "requirements": array of up to 4 short extracted constraints/needs (strings),\n'
        '  "rationale": 1-sentence justification referencing the task type.\n'
        "Do NOT estimate carbon, energy, water, prices, or benchmark numbers.\n\n"
        f"Available EcoPilot task keys:\n{task_catalog}\n\n"
        f"User task:\n{clean}"
    )

    resp = call_gemini(
        analysis_prompt,
        api_key=api_key,
        model=model,
        response_mime_type="application/json",
        temperature=0.1,
        timeout_s=timeout_s,
        http_post=http_post,
    )
    if resp.status != "ok":
        return AIAnalysisResult(
            status=resp.status,
            task_key=fallback_task,
            recommended_length="Medium",
            recommended_profile="green",
            summary="",
            model_used=resp.model_used,
            error_detail=resp.error_detail,
        )

    try:
        obj = json.loads(_strip_json_fences(resp.text))
        if not isinstance(obj, dict):
            raise ValueError("AI analysis JSON must be an object.")
        task_key = obj.get("task_key")
        length = obj.get("recommended_length")
        profile = obj.get("recommended_profile")
        summary = obj.get("summary")
        reqs = obj.get("requirements", [])
        rationale = obj.get("rationale", "")
        if task_key not in TASKS:
            raise ValueError(f"Unsupported task_key '{task_key}'.")
        if length not in LENGTH_ORDER:
            raise ValueError(f"Unsupported recommended_length '{length}'.")
        if profile not in PRIORITY_PROFILES:
            raise ValueError(f"Unsupported recommended_profile '{profile}'.")
        if not isinstance(summary, str) or not summary.strip():
            raise ValueError("Missing non-empty summary.")
        if len(summary.strip()) > 500:
            raise ValueError("summary must be at most 500 characters.")
        if not isinstance(reqs, list) or not all(isinstance(r, str) for r in reqs):
            raise ValueError("requirements must be a list of strings.")
        if len(reqs) > 4 or any(len(r.strip()) > 160 for r in reqs):
            raise ValueError("requirements must contain at most 4 strings of 160 characters.")
        if not isinstance(rationale, str):
            raise ValueError("rationale must be a string.")
        if len(rationale.strip()) > 400:
            raise ValueError("rationale must be at most 400 characters.")
    except Exception as exc:
        return AIAnalysisResult(
            status="invalid_response",
            task_key=fallback_task,
            recommended_length="Medium",
            recommended_profile="green",
            summary="",
            model_used=resp.model_used,
            error_detail=f"Gemini analysis returned invalid structure: {exc}",
        )

    return AIAnalysisResult(
        status="ok",
        task_key=task_key,
        recommended_length=length,
        recommended_profile=profile,
        summary=summary.strip(),
        requirements=[r.strip() for r in reqs if r.strip()][:4],
        rationale=rationale.strip(),
        model_used=resp.model_used,
    )


def explain_recommendation_with_gemini(
    task_text: str,
    rec: Recommendation,
    conf: dict[str, Any],
    *,
    api_key: str | None = None,
    model: str | None = None,
    timeout_s: float = DEFAULT_TIMEOUT_S,
    http_post: HttpPostFn | None = None,
) -> AITextResult:
    """Generate a concise plain-English explanation grounded strictly in DecisionEngine."""
    if rec.best is None:
        return AITextResult(
            status="invalid_response",
            error_detail="No eligible model exists to explain.",
        )

    best = rec.best
    qb = rec.quality_baseline
    m_label = ENV_METRICS[rec.metric][1]
    unit_short = ENV_METRICS[rec.metric][2].split()[0]
    sv_qb = DecisionEngine.savings(best, qb, rec.metric) if qb is not None else float("nan")
    sv_txt = f"{sv_qb:.0%}" if sv_qb == sv_qb else "n/a"

    grounded_facts = {
        "user_task": (task_text or "").strip(),
        "task_category": TASKS[rec.task_key].label,
        "recommended_model": best.model,
        "provider": best.company,
        "benchmark": rec.benchmark_key,
        "quality_score": round(best.quality, 1),
        "quality_bar_pct": round(rec.threshold_ratio * 100),
        "strongest_eligible_model": qb.model if qb is not None else None,
        "impact_metric": f"{m_label} ({unit_short})",
        "impact_per_query": round(best.impact_mean, 4),
        "impact_saving_vs_strongest_eligible": sv_txt,
        "ttft_seconds": round(best.ttft_s, 2) if best.ttft_s == best.ttft_s else None,
        "priority_profile": PRIORITY_PROFILES[rec.profile]["label"],
        "confidence_badge": conf.get("badge"),
        "snapshot": best.snapshot,
    }
    prompt = (
        "Write a concise 2-3 sentence explanation for a hackathon evaluator describing "
        "why EcoPilot's deterministic DecisionEngine selected the recommended model below. "
        "Rules: use ONLY the numbers and facts in the JSON block; do NOT invent pricing, "
        "benchmarks, or environmental figures; state clearly that ranking balances impact, "
        "quality, and latency under the active profile.\n\n"
        f"Verified DecisionEngine facts:\n{json.dumps(grounded_facts, indent=2)}"
    )
    return call_gemini(
        prompt,
        api_key=api_key,
        model=model,
        response_mime_type="text/plain",
        temperature=0.2,
        timeout_s=timeout_s,
        http_post=http_post,
    )


def run_prompt_with_gemini(
    task_text: str,
    *,
    api_key: str | None = None,
    model: str | None = None,
    timeout_s: float = DEFAULT_TIMEOUT_S,
    http_post: HttpPostFn | None = None,
) -> AITextResult:
    """Execute the user prompt live via the configured Google Gemini model."""
    return call_gemini(
        task_text,
        api_key=api_key,
        model=model,
        response_mime_type="text/plain",
        temperature=0.3,
        timeout_s=timeout_s,
        http_post=http_post,
    )
