# 11 — Stage 4 Milestone 4.4 Architecture & Implementation Plan: Dark Emerald Design System

**Current Branch:** `feature/milestone-4.4-dark-emerald-theme`  
**Base Checkpoint Commit:** `57f3523a5b7f3c9231abf4daedf40d69db416088` (`feat(stage4): implement and validate Smart Router interface milestone 4.3`)  
**Scope:** Coherent Dark Emerald visual identity across Streamlit configuration, shared CSS/UI components, Plotly charts, and all `7` EcoPilot pages without altering optimization logic or data processing.

---

## 1. Findings from Existing UI & Styling Audit

Inspecting `app.py`, `ecopilot/viz.py`, `ecopilot/ui/*.py`, and `.streamlit/` revealed:
1. **No `.streamlit/config.toml` exists:** Streamlit runs on its default light theme.
2. **Scattered inline light-mode styles:**
   - `ecopilot/ui/components.py` (`tile`, `confidence_badge`) hardcodes `background:#ffffff`, `border:1px solid #e5e7eb`, `#111827` text, `#6b7280` labels.
   - `ecopilot/ui/router.py` hardcodes a `#ffffff` HTML box for Data Confidence and uses light-background `#0e9f6e` / `#6b7280` tile colors.
   - `ecopilot/ui/home.py` hardcodes `#052e22` dark green numeric text inside transparent white cards (`#e5e7eb` border, `#374151` text — which would become unreadable on `#07110E`!).
   - `ecopilot/ui/agent_ui.py` hardcodes `#ffffff`, `#f0fdf7`, `#e5e7eb`, and `#374151` HTML cards.
   - `ecopilot/ui/methodology.py` renders raw `pd.DataFrame.to_html()` without dark surface/border classes.
3. **Light Plotly charts (`ecopilot/viz.py`):** Uses `template="plotly_white"`, `budget_gauge(bgcolor="white", steps="#e6f6ef")`, and white marker borders.
4. **Remaining `use_container_width=True` deprecations:** Present in `home.py`, `explorer.py`, `agent_ui.py`, `assistant_ui.py`, and `methodology.py` (already clean in `router.py` and `simulator_ui.py`).

---

## 2. Design System Specification

### Color Palette (`ecopilot/ui/theme.py` + `.streamlit/config.toml`)

| Token | Hex | Role & Contrast Notes |
|---|---|---|
| `bg_main` | `#07110E` | Primary deep charcoal-forest app background |
| `bg_secondary` | `#0D1B16` | Sidebar, plot interior, input & secondary containers |
| `bg_card` | `#12231B` | Metric tiles, bordered cards, hover tooltips |
| `bg_card_hover` | `#172D23` | Subtle interactive hover surface |
| `emerald` | `#10B981` | Primary brand accent, primary buttons, Pareto frontier |
| `emerald_dark` | `#059669` | Secondary emerald / hover fill |
| `teal` | `#2DD4BF` | Secondary accent / alternative comparison bars |
| `text_primary` | `#F0FDF4` | High-contrast off-white main text (>15:1 on `#07110E`) |
| `text_secondary` | `#A7B8AD` | Muted grey-green subtitles & labels (~7.8:1 on `#12231B`) |
| `text_muted` | `#849B8E` | Hints, footnotes, metadata (>4.5:1 WCAG AA on `#07110E`) |
| `border` | `#244234` | Subtle card, divider, table, and container borders |
| `success` | `#34D399` | Accessible green (savings/pass indicators on dark cards) |
| `warning` | `#FBBF24` | Accessible amber (warnings, tradeoffs) |
| `error` | `#F87171` | Accessible red (errors, low confidence, fail chips) |
| `info` | `#38BDF8` | Accessible sky-cyan (baseline comparisons, completeness) |

### Typography, Spacing & Surface Conventions
- Sans-serif font stack (`Inter, system-ui, sans-serif`) aligned via `.streamlit/config.toml` and CSS custom properties (`--eco-*`).
- Consistent `12px` card border-radius, `14px 16px` tile padding, `1px solid #244234` borders, and restrained `#10B981` highlight borders only on active/selected elements.
- Zero glowing animations or heavy decorative chrome; clean dark tables, crisp contrast badges, and readable hover tooltips across all Plotly figures.

---

## 3. Shared Styling Architecture

1. **`.streamlit/config.toml`:** Sets `base = "dark"`, `primaryColor = "#10B981"`, `backgroundColor = "#07110E"`, `secondaryBackgroundColor = "#0D1B16"`, `textColor = "#F0FDF4"`, `font = "sans serif"`.
2. **`ecopilot/ui/theme.py` (new):** Centralizes `PALETTE`, `THEME_CSS`, `get_theme_css()`, and `inject_theme()` (injected once from `app.py`, using `:root` CSS variables plus minimal stable `[data-testid=...]` rules and custom `.eco-*` card/table/pill classes).
3. **`ecopilot/ui/components.py`:** Imports `PALETTE` from `theme.py` cleanly; upgrades `tile()`, `confidence_badge()`, `status_chip()`, and adds `confidence_card()`, `selection_card()`, `hero_banner()`, and `section()` so pages do not duplicate inline HTML styles.
4. **`ecopilot/viz.py`:** Adopts `plotly_dark` base + `#0D1B16` plot background, `#F0FDF4` typography, subtle `rgba(167,184,173,0.12)` gridlines, dark-emerald hoverlabels (`#12231B` / `#10B981` border), and dark `budget_gauge` styling while preserving every trace and unit label unchanged.

---

## 4. Planned Page Updates & Strict Boundaries

- **All `7` pages updated cohesively:** `app.py`, `router.py`, `simulator_ui.py`, `home.py`, `explorer.py`, `agent_ui.py`, `assistant_ui.py`, and `methodology.py` (including replacing all remaining `use_container_width=True` with `width="stretch"`).
- **Zero logic changes:** `ecopilot/engine.py`, `ecopilot/pareto.py`, `ecopilot/analytics.py`, `ecopilot/simulator.py`, `ecopilot/data.py`, `ecopilot/schema.py`, and datasets remain completely untouched. (`methodology.py` static text weights audit remains scoped for Milestone 4.5.)

---

## 5. Verification Plan

- Add unit & `AppTest` checks in `tests/test_ecopilot.py` covering `.streamlit/config.toml`, `theme.PALETTE`, Plotly dark layout settings, and clean dark-themed rendering of **all 7 Streamlit pages** (`Smart Router`, `EcoSimulator`, `Home`, `EcoExplorer`, `Adaptive EcoAgent`, `Prompt Assistant`, `Data & Methodology`) with `0` exceptions and `0` `use_container_width` deprecation warnings.
- Run full `pytest tests/ -v` on both official and synthetic datasets, `scripts/validate_data.py` on both CSVs, and `git diff --check`.
