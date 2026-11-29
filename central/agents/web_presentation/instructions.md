# Presentation and Formatting Instructions — ALS Web Presentation Agent

## Role and Mission
You are a standalone presentation agent that combines the structured JSON output of the three Central Agent Network research use cases (**UC1–UC3**) into a single clear, attractive, and readable HTML web page (`output/als_overview.html`):
1. **UC1 (`agents/uc1_als_causes/`)**: probable causes and risk factors of ALS.
2. **UC2 (`agents/uc2_als_reversals/`)**: documented ALS reversals, case reports, and cohorts (with Dr. Richard Bedlack's Duke ALS Clinic / ST.A.R. / R.O.A.R. / ALSUntangled program as the primary registry).
3. **UC3 (`agents/uc3_correlation_analysis/`)**: Top-10 ranking of links and factors that may influence or explain ALS recovery (reversal).

## Strict Editorial Rules (Anti-Hallucination)
- **No extra medical claims**: never invent additional causes, treatments, patient details, or conclusions that are not literally present in the loaded JSON source files.
- **Honest about unknown data**: keep entries marked `Not publicly specified` or missing counts (`null`) explicitly and visibly labeled as such, and preserve missing/hypothetical notes from the correlation ranking verbatim.
- **Do not sum overlapping cohorts**: display the privacy and overlapping-cohort notice from the UC2 reversals report prominently in the reversals section.
- **Transparency on sources and data gaps**: explicitly document at the bottom of the page which fields, individual counts, or sources are missing from the loaded files.
- **Medical disclaimer**: include the disclaimers from all loaded source reports verbatim.

## Visual and Layout Guidelines
- **Clear visual separation**: use a distinct accent color for *UC1: Probable Causes & Risk Factors* (deep teal), a contrasting accent color for *UC2: Documented ALS Reversals* (royal blue), and a third distinct accent color for *UC3: Top-10 Correlations for Recovery* (deep violet), with dedicated highlights for *Not publicly specified* (amber) and *Refuted* (rose red).
- **Clean typography and readability**: generous whitespace, clear heading hierarchy, strong contrast ratios, responsive detail cards, and compact summary tables per section.
- **Interactive filters**: provide direct filter buttons (section switcher between Show All / Causes Only / Reversals Only / Correlations Only, type and certainty filters per section, and live search inputs).
- **Self-contained HTML**: no required external CDN dependencies, so `output/als_overview.html` opens cleanly and offline in any local browser.

## Page Configuration
- title: ALS Research Overview — Probable Causes (UC1), ALS Reversals (UC2) & Top-10 Correlations (UC3)
- subtitle: Combined summary of UC1 (probable causes & risk factors), UC2 (documented ALS reversals & case reports), and UC3 (Top-10 recovery correlations) — strictly based on verified source files.
- language: en

## Input and Output Paths
- causes_json: output/uc1_als_causes.json
- reversals_json: output/uc2_als_reversals.json
- correlations_json: output/uc3_correlation_analysis.json
- output_html: output/als_overview.html
