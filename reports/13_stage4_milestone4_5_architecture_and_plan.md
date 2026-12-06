# 13 — Stage 4 Milestone 4.5 Architecture Inspection & Implementation Plan: Smart Router Landing Page Polish

**Branch:** `feature/milestone-4.5-router-landing-polish`
**Base Commit:** `88de0b6039bf33131a7f82060fa5af4ce6f4f2a1` (`feat(stage4): implement and validate Dark Emerald design system milestone 4.4`)
**Scope:** First-use landing UX polish for [`router.py`](file:///d:/mine/Piped/EcoPilot/EcoPilot/ecopilot/ui/router.py) (plus minor reusable Dark Emerald CSS utilities in [`theme.py`](file:///d:/mine/Piped/EcoPilot/EcoPilot/ecopilot/ui/theme.py) / [`components.py`](file:///d:/mine/Piped/EcoPilot/EcoPilot/ecopilot/ui/components.py) if needed) without altering optimization math or existing navigation.

---

## 1. Phase 1 Inspection Findings (Observed Shortcomings)

Inspection of [`router.py`](file:///d:/mine/Piped/EcoPilot/EcoPilot/ecopilot/ui/router.py), [`app.py`](file:///d:/mine/Piped/EcoPilot/EcoPilot/app.py), [`components.py`](file:///d:/mine/Piped/EcoPilot/EcoPilot/ecopilot/ui/components.py), [`theme.py`](file:///d:/mine/Piped/EcoPilot/EcoPilot/ecopilot/ui/theme.py), [`test_ecopilot.py`](file:///d:/mine/Piped/EcoPilot/EcoPilot/tests/test_ecopilot.py), and Milestone 4.4 screenshots (`smart_router_top.png`, `smart_router_results.png`) identified these real landing-experience gaps:

1. **Missing first-glance EcoPilot context & trade-off framing:** Smart Router is the default landing page (`app.py` line 62), yet currently opens only with `st.title("Smart Router")` and a single sentence mentioning `DecisionEngine`. A first-time evaluator does not see EcoPilot's core value proposition or how **Quality (Stage 1)**, **Environmental Impact**, and **Latency (TTFT)** trade off without navigating away to `Home`.
2. **Example presets hidden & widget state sync bug:** [`router.py`](file:///d:/mine/Piped/EcoPilot/EcoPilot/ecopilot/ui/router.py) (`lines 131–149`) stores `router_task_text` when selecting a preset while `st.text_area` uses `key="router_task_text_input"`. Once the user edits the text area, Streamlit's session state binds to `router_task_text_input`, so switching presets stops updating the box. Quick-click preset buttons are also absent.
3. **No explicit primary action button & noisy empty/whitespace fallback:** Routing reacts on input changes, but lacks a clear primary action anchor (`⚡ Route prompt`) and does not surface an explicit guidance banner when the prompt text box is blank/whitespace or falls back with 0% keyword match.
4. **Recommendation rationale buried below telemetry tiles:** The winner panel currently renders a raw `st.success(...)` bar followed immediately by 8 KPI cards, pushing `DecisionEngine.explain` inside an expander far down the page instead of summarizing *why* the winner won right at the top.
5. **Alternatives table horizontal clipping at `1440px`:** In `smart_router_results.png`, wide column headers (`quality (livecodebench)`, `Pareto status`, `vs recommended (carbon)`) clip `Pareto status` and `score` off the right edge of a standard desktop viewport.
6. **Zero-eligible error (`rec.best is None`) lacks rejection distribution:** When strict constraints filter out all models, `st.error(...)` renders without summarizing which rule excluded candidates (e.g., count per rejection reason) or how to recover.
7. **EcoSimulator CTA lacks workflow preview:** `"🏢 Scale in EcoSimulator"` sits in plain columns without framing why scaling per-query results to fleet daily/monthly/annual totals matters.

---

## 2. Constraints & Invariants to Preserve

- Zero changes to `DecisionEngine`, Pareto math, analytics, simulator, or dataset CSVs.
- Keep `st.title("Smart Router")` (`[t.value for t in at.title] == ["Smart Router"]` asserted by tests).
- Keep exactly one `st.success(...)` recommendation alert when `rec.best is not None` (`len(at.success) == 1` asserted by `test_router_ui_apptest_navigation_constraints_sensitivity_and_handoff`).
- Preserve existing widget labels (`"Environmental metric"`, `"Environmental budget cap"`, `"Custom Stage-2 weights"`, `"Run sensitivity analysis"`, `"Scale in EcoSimulator"`, etc.), pricing non-availability disclosure, and session-state handoff (`sim_prefill`).

---

## 3. Implementation Plan

1. **Hero & Trade-Off Explainer (`router.py`, `theme.py`):**
   - Retain `st.title("Smart Router")`, add an accessible Dark Emerald overview banner + compact 3-pillar trade-off strip (**Quality gate (Stage 1)** · **Lowest environmental footprint (Stage 2)** · **Speed & verified provenance**) explaining EcoPilot's goal immediately on first load.
2. **Task Input, Presets & State Fix (`router.py`):**
   - Fix `router_task_text_input` session-state synchronization when presets or quick-pick buttons are clicked.
   - Add one-click flagship task preset buttons (`💻 Coding`, `🧠 Reasoning`, `📐 Math`, `🤖 Agents`) alongside the full 7-prompt preset dropdown, explicit blank/fallback feedback when prompt text is empty, and a clear `"⚡ Evaluate & route"` primary trigger (while preserving reactive evaluation).
3. **Clearer Winner Narrative, Telemetry & Alternatives Table (`router.py`):**
   - Keep the single `st.success(...)` headline and pair it with a compact Dark Emerald recommendation summary card highlighting *why this model won* (top `explain()` takeaway + active profile & constraints).
   - Keep all 8 environmental, quality, confidence, and latency KPIs clear with zero fabricated figures.
   - Tighten `Alternatives & trade-offs` column ordering/labels so rank/role, model, quality, environmental cost, TTFT, Pareto status, and savings fit cleanly without premature clipping on desktop, plus a visual `"Scale in EcoSimulator"` card banner.
4. **Zero-Eligible & Invalid Input Handling (`router.py`):**
   - When `rec.best is None`, display a breakdown of rejection counts by category alongside active Stage-1 limits and actionable guidance to relax constraints.
5. **Verification & Documentation:**
   - Extend `tests/test_ecopilot.py` (including preset sync, empty prompt hint, rejection breakdown on zero eligible, equivalence of recommendations, and navigation checks).
   - Run full `pytest` (official & synthetic datasets), `validate_data.py`, `git diff --check`, and live browser QA (`1440x900` desktop & `430x850` mobile) saving screenshots under `reports/assets/milestone_4_5/`.
   - Document everything in `reports/14_stage4_milestone4_5_report.md`.
