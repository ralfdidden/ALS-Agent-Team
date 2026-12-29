"""Step 4 Agent — Optional Gemini AI Document Synthesis (`personal_agent/agents/ai_synthesis/`).

Synthesizes the separated personal measurements, unified virtual timeline
evaluation, probable cause hypotheses, and bounded document excerpts into a
clear, pALS-focused ALS narrative using the zero-dependency Gemini REST client
(with automatic graceful fallback when unconfigured or unavailable).
"""

from __future__ import annotations

from typing import Any

from dialogue.gemini_client import GeminiClient, GeminiError, truncate_text


class AISynthesisAgent:
    """Stage 4 agent: optional bounded Gemini AI synthesis strictly focused on ALS for pALS users."""

    name = "ai_synthesis"

    def __init__(self, gemini_client: GeminiClient | None = None) -> None:
        self.gemini_client = gemini_client or GeminiClient()

    def run(
        self,
        *,
        docs: list[Any],
        detected_themes: dict[str, list[str]],
        probable_causes: list[Any],
        slowing_suggestions: list[Any],
        timeline_payload: dict[str, Any],
        timeline_evaluation: dict[str, Any] | None = None,
        executive_summary: list[dict[str, str]],
        document_type_priority: dict[str, Any] | None = None,
        use_ai: bool = True,
        api_key_override: str | None = None,
        model_override: str | None = None,
    ) -> dict[str, Any] | None:
        """Run optional Gemini synthesis; returns None when AI is disabled or unconfigured."""
        if not use_ai:
            return None
        cfg = self.gemini_client.get_config(
            api_key_override=api_key_override,
            model_override=model_override,
        )
        if not cfg.configured:
            return None

        system_instruction = (
            "You are a careful, empathetic, scientifically rigorous personal ALS assistant writing directly for a person "
            "living with ALS (pALS) or their family.\n"
            "Rules:\n"
            "1. Write in the dominant language of the user's documents/notes (Dutch if mostly Dutch, otherwise English).\n"
            "2. FOCUS STRICTLY ON ALS: discuss the person's ALS course, suspected parameters & actual measured values, "
            "timeline evolution across check-ups, potential correlations, and practical pointers / areas of attention. "
            "Do NOT mention character counts, file/document counts, skipped files, JSON files, or technical software/pipeline details.\n"
            "3. STRICTLY separate actual patient measurements/results from general background/educational text in reports. "
            "Never treat general explanatory text in a lab brochure or report as a personal finding.\n"
            "4. Whenever referencing a suspected cause or biomarker, explicitly name the suspected parameter AND its actual "
            "measured value (with unit and reference/status if present). If an aspect is non-quantifiable (e.g., exposure "
            "history or qualitative observation), present it cleanly without inventing a numeric value.\n"
            "5. Carefully check for NEGATIONS and context in medical reports (e.g. 'negative for C9orf72' or 'no abnormalities').\n"
            "6. Adopt an empowering, plain-language tone like 'Practical Pointers to Explore': present actionable observations "
            "as concrete areas of attention and ideas to explore — do NOT repeatedly say 'topics for your neurologist' or "
            "'ask your doctor' in every bullet. Include one brief, calm nuance note that these are informational starting points "
            "(correlation is not causation; not medical advice or a prescription).\n"
            "7. Respect the user's configured DOCUMENT SOURCE PRIORITY ORDER (#1 = highest priority). Ground primary "
            "clinical conclusions and key patterns in higher-priority sources; when referencing findings from "
            "lower-priority or alternative/experimental sources, explicitly note the source type and never let "
            "lower-priority findings override higher-priority clinical evidence.\n"
            "8. Structure your response cleanly with 3 short headings:\n"
            "   - Key Patterns, Suspected Parameters & Clinical Nuances\n"
            "   - Timeline Evolution & Potential Correlations\n"
            "   - Practical Pointers & Areas of Attention to Explore\n"
            "9. Never fabricate data."
        )

        parts: list[str] = []
        if document_type_priority and isinstance(document_type_priority.get("priority_order"), list):
            cat_by_id = {
                str(c.get("id")): str(c.get("label") or c.get("id"))
                for c in (document_type_priority.get("catalog") or [])
                if isinstance(c, dict)
            }
            enabled_set = set(document_type_priority.get("enabled_types") or [])
            prio_lines = []
            for idx, tid in enumerate(document_type_priority["priority_order"], start=1):
                lbl = cat_by_id.get(str(tid), str(tid))
                state = "enabled" if (not enabled_set or tid in enabled_set) else "excluded"
                prio_lines.append(f"#{idx} {lbl} ({tid}) [{state}]")
            parts.append("USER DOCUMENT SOURCE PRIORITY ORDER (#1 = HIGHEST):\n" + "\n".join(prio_lines))
        if executive_summary:
            exec_lines = [f"- {s.get('heading', '')}: {s.get('body', '')}" for s in executive_summary]
            parts.append("LOCAL RULE-BASED SUMMARY:\n" + "\n".join(exec_lines))

        if detected_themes:
            theme_lines = [f"- {k}: {', '.join(v[:8])}" for k, v in detected_themes.items() if v]
            parts.append("KEYWORD-MATCHED THEMES:\n" + "\n".join(theme_lines))

        alsfrs_pts = timeline_payload.get("alsfrs_points") or []
        tl_events = timeline_payload.get("events") or []
        if alsfrs_pts or tl_events:
            tl_lines: list[str] = []
            if alsfrs_pts:
                sample_pts = ", ".join(
                    f"{p.get('date')}: {p.get('numeric_value')}" for p in alsfrs_pts[:20] if isinstance(p, dict)
                )
                tl_lines.append(f"ALSFRS-R points ({len(alsfrs_pts)}): {sample_pts}")
            other_ev = [e for e in tl_events if isinstance(e, dict) and e.get("track") != "alsfrs"]
            for e in other_ev[:25]:
                tl_lines.append(f"- [{e.get('track', 'event')}] {e.get('display_date') or e.get('date')}: {e.get('label')}")
            parts.append("EXTRACTED TIMELINE:\n" + "\n".join(tl_lines))

        eval_data = timeline_evaluation or {}
        if eval_data.get("parameter_evolutions") or eval_data.get("temporal_correlations"):
            ev_lines: list[str] = []
            for p in (eval_data.get("parameter_evolutions") or [])[:10]:
                cross = " [across multiple studies]" if p.get("cross_study") else ""
                ev_lines.append(
                    f"- Parameter {p.get('parameter')}{cross}: {p.get('first_value')} ({p.get('first_date')}) -> "
                    f"{p.get('latest_value')} ({p.get('latest_date')}), trend={p.get('trend')}, "
                    f"flags={', '.join(p.get('status_flags') or []) or 'none'}"
                )
            for tc in (eval_data.get("temporal_correlations") or [])[:6]:
                ev_lines.append(
                    f"- Co-occurrence {tc.get('period')} (ALSFRS-R {tc.get('alsfrs_change')}): "
                    f"{', '.join(tc.get('concurrent_factors') or []) or 'none'}"
                )
            for pc in (eval_data.get("parameter_alsfrs_correlations") or [])[:6]:
                ev_lines.append(
                    f"- Rank correlation vs ALSFRS-R: {pc.get('parameter')} "
                    f"(Spearman rho={pc.get('rho'):+.2f}, n={pc.get('n_points')}, {pc.get('strength')} {pc.get('direction')}, {pc.get('period')})"
                )
            parts.append("UNIFIED VIRTUAL TIMELINE EVALUATION (STAGE 2 & 3):\n" + "\n".join(ev_lines))

        if probable_causes:
            cause_lines: list[str] = []
            for c in probable_causes[:5]:
                ev_bits = []
                for e in c.document_evidence[:4]:
                    etype = e.get("evidence_type", "general_mention")
                    param = e.get("parameter") or ""
                    val = e.get("measured_value") or ""
                    st = e.get("status_or_ref") or ""
                    dt_lbl = e.get("document_type_short_label") or e.get("document_type_label") or ""
                    prk = e.get("priority_rank") or ""
                    src_tag = f" [#{prk} {dt_lbl}]" if (prk and dt_lbl) else ""
                    if val:
                        ev_bits.append(f"[{etype}] {param}={val}{f' ({st})' if st else ''} in {e.get('name', '')}{src_tag}")
                    else:
                        ev_bits.append(f"[{etype}] {param}{f' ({st})' if st else ''} in {e.get('name', '')}{src_tag}")
                ev_summary = "; ".join(ev_bits) if ev_bits else "no direct document evidence"
                cause_lines.append(f"- #{c.rank} {c.cause_name} ({c.match_level}) | {ev_summary}")
            parts.append("CENTRAL CAUSE HYPOTHESES (SEPARATED BY EVIDENCE TYPE):\n" + "\n".join(cause_lines))

        if slowing_suggestions:
            sugg_lines = [f"- {s.title} ({s.evidence_tier}): {s.rationale[:180]}" for s in slowing_suggestions[:5]]
            parts.append("CENTRAL DISCUSSION OPTIONS:\n" + "\n".join(sugg_lines))

        readable_docs = [d for d in docs if getattr(d, "text", "").strip()]
        if readable_docs:
            budget = 22_000
            per_doc_cap = max(450, min(2_500, budget // max(1, len(readable_docs))))
            doc_blocks: list[str] = []
            used_chars = 0
            for d in readable_docs:
                if used_chars >= budget:
                    break
                excerpt = truncate_text(d.text.strip(), per_doc_cap)
                d_rank = getattr(d, "priority_rank", 10)
                d_type = getattr(d, "document_type", "background_reference")
                block = f"### {d.name} ({d.file_format} | priority #{d_rank}, type: {d_type})\n{excerpt}"
                doc_blocks.append(block)
                used_chars += len(block)
            parts.append("BOUNDED PERSONAL DOCUMENT EXCERPTS:\n" + "\n\n".join(doc_blocks))

        user_prompt = "\n\n".join(parts)
        try:
            result = self.gemini_client.generate(
                system_instruction=system_instruction,
                user_prompt=user_prompt,
                api_key_override=api_key_override,
                model_override=model_override,
                temperature=0.2,
                max_output_tokens=1600,
            )
            return {
                "used": True,
                "model": result.usage.model,
                "summary": result.text,
                "usage": result.usage.to_dict(),
                "error": "",
            }
        except GeminiError as exc:
            return {
                "used": False,
                "model": "",
                "summary": "",
                "usage": None,
                "error": str(exc),
            }
