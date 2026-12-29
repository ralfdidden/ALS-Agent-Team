"""Document source type taxonomy, priority helpers, and hybrid AI + heuristic classification.

Supports 10 ordered document source types ranging from academic/recognized hospitals
to commercial labs, self-tracking, integrative clinics, alternative/experimental
sources, and general background references.
"""

from __future__ import annotations

import json
import re
from typing import Any

DOCUMENT_TYPE_CATALOG: tuple[dict[str, str], ...] = (
    {
        "id": "academic_als_center",
        "label": "Academic / ALS Center",
        "short_label": "Academic ALS",
        "description": "University hospital / specialized ALS center, academic neurology, EMG/MRI/CSF reports",
    },
    {
        "id": "regular_hospital",
        "label": "Regular Hospital / Specialist",
        "short_label": "Hospital / MD",
        "description": "General hospital, neurologist, pulmonologist, rehabilitation center, GP letters",
    },
    {
        "id": "accredited_clinical_lab",
        "label": "Accredited Clinical Lab",
        "short_label": "Accredited Lab",
        "description": "ISO-15189 hospital or diagnostic labs (e.g. Saltro, Star-shl, Certe, clinical genetics)",
    },
    {
        "id": "commercial_dtc_lab",
        "label": "Commercial / DTC Lab",
        "short_label": "Commercial Lab",
        "description": "Self-ordered commercial labs (heavy metals, mycotoxins, microbiome, WGS, ArminLabs, MosaicDX)",
    },
    {
        "id": "paramedical_care",
        "label": "Paramedical & Supportive Care",
        "short_label": "Paramedical",
        "description": "Physiotherapist, occupational/speech therapist, dietitian, respiratory/home care",
    },
    {
        "id": "patient_self_tracking",
        "label": "Patient Self-Tracking & Wearables",
        "short_label": "Self-Tracking",
        "description": "Personal ALSFRS-R logs, symptom diaries, supplement lists, smartwatch/weight/spirometry logs",
    },
    {
        "id": "integrative_clinic",
        "label": "Integrative / Complementary Clinic",
        "short_label": "Integrative MD",
        "description": "Medical doctors practicing functional, orthomolecular, Lyme, or environmental medicine",
    },
    {
        "id": "alternative_practitioner",
        "label": "Alternative Practitioner",
        "short_label": "Alternative",
        "description": "Naturopath, homeopath, acupuncturist, osteopath, kinesiologist",
    },
    {
        "id": "alternative_experimental",
        "label": "Experimental / Alternative Circuit",
        "short_label": "Experimental Alt.",
        "description": "Bioresonance, live blood analysis, energetic/frequency scans, unvalidated protocols",
    },
    {
        "id": "background_reference",
        "label": "Background / Reference / Other",
        "short_label": "Background / Other",
        "description": "Research papers, brochures, protocol PDFs, articles, or unclassified documents",
    },
)

DEFAULT_DOCUMENT_TYPE_PRIORITY: tuple[str, ...] = tuple(item["id"] for item in DOCUMENT_TYPE_CATALOG)
VALID_DOCUMENT_TYPES: frozenset[str] = frozenset(DEFAULT_DOCUMENT_TYPE_PRIORITY)
DOCUMENT_TYPE_BY_ID: dict[str, dict[str, str]] = {item["id"]: item for item in DOCUMENT_TYPE_CATALOG}

_DOCUMENT_TYPE_ALIASES: dict[str, str] = {
    "academic": "academic_als_center",
    "academic_hospital": "academic_als_center",
    "als_center": "academic_als_center",
    "als_centrum": "academic_als_center",
    "umc": "academic_als_center",
    "hospital": "regular_hospital",
    "western_hospital": "regular_hospital",
    "ziekenhuis": "regular_hospital",
    "specialist": "regular_hospital",
    "clinical_lab": "accredited_clinical_lab",
    "accredited_lab": "accredited_clinical_lab",
    "hospital_lab": "accredited_clinical_lab",
    "commercial_lab": "commercial_dtc_lab",
    "dtc_lab": "commercial_dtc_lab",
    "paramedical": "paramedical_care",
    "self_tracking": "patient_self_tracking",
    "wearables": "patient_self_tracking",
    "diary": "patient_self_tracking",
    "integrative": "integrative_clinic",
    "complementary": "integrative_clinic",
    "functional_medicine": "integrative_clinic",
    "alternative": "alternative_practitioner",
    "alternative_clinic": "alternative_practitioner",
    "deep_alternative_experimental": "alternative_experimental",
    "experimental": "alternative_experimental",
    "bioresonance": "alternative_experimental",
    "background": "background_reference",
    "reference": "background_reference",
    "other": "background_reference",
    "unknown": "background_reference",
}


def get_document_type_catalog() -> list[dict[str, str]]:
    """Return a JSON-serializable copy of the 10 canonical document types in default priority order."""
    return [dict(item) for item in DOCUMENT_TYPE_CATALOG]


def normalize_document_type(raw: str | None) -> str | None:
    """Normalize a raw document type string or alias to a canonical type ID, or None if unknown."""
    if not raw or not isinstance(raw, str):
        return None
    key = re.sub(r"[\s\-/]+", "_", raw.strip().lower()).strip("_")
    if key in VALID_DOCUMENT_TYPES:
        return key
    return _DOCUMENT_TYPE_ALIASES.get(key)


def get_document_type_info(type_id: str | None) -> dict[str, str]:
    """Return metadata dict `{id, label, short_label, description}` for a document type ID."""
    norm = normalize_document_type(type_id) or "background_reference"
    return dict(DOCUMENT_TYPE_BY_ID[norm])


def normalize_priority_order(priority: list[str] | tuple[str, ...] | None) -> list[str]:
    """Return a deduplicated list of all 10 canonical document type IDs in requested priority order."""
    out: list[str] = []
    seen: set[str] = set()
    for raw in priority or ():
        norm = normalize_document_type(str(raw))
        if norm and norm not in seen:
            seen.add(norm)
            out.append(norm)
    for default_id in DEFAULT_DOCUMENT_TYPE_PRIORITY:
        if default_id not in seen:
            seen.add(default_id)
            out.append(default_id)
    return out


def normalize_enabled_types(enabled: list[str] | tuple[str, ...] | None) -> set[str]:
    """Normalize enabled document type IDs; None means all 10 types are enabled."""
    if enabled is None:
        return set(DEFAULT_DOCUMENT_TYPE_PRIORITY)
    out: set[str] = set()
    for raw in enabled:
        norm = normalize_document_type(str(raw))
        if norm:
            out.add(norm)
    return out


def priority_rank_map(priority_order: list[str] | tuple[str, ...] | None) -> dict[str, int]:
    """Map each canonical document type ID to its 1-based priority rank (1 = highest)."""
    ordered = normalize_priority_order(priority_order)
    return {type_id: idx for idx, type_id in enumerate(ordered, start=1)}


# Local heuristic rules (used when AI is disabled/unavailable)
_HEURISTIC_RULES: tuple[tuple[str, re.Pattern[str], str], ...] = (
    (
        "alternative_experimental",
        re.compile(
            r"\b(?:bioresonantie|bioresonance|levend[\s\-]*bloed|live[\s\-]*blood|darkfield\s+microscop|"
            r"oberon|metatron|scio|asira|rayonex|bicom|mora\s+therap|frequentie[\s\-]*therap|"
            r"energetische\s+scan|quantum\s+resonance|kwantum|radionics|vega[\s\-]*test)\b",
            re.I,
        ),
        "Matched experimental/energetic modality keywords",
    ),
    (
        "academic_als_center",
        re.compile(
            r"\b(?:als\s*centrum|umc\s*utrecht|umcu|amsterdam\s*umc|amc\b|vumc|radboud\s*umc|"
            r"erasmus\s*mc|lumc|umcg|mumc|uz\s*leuven|uz\s*gent|mayo\s*clinic|mass\s*general|"
            r"johns\s*hopkins|charit[eé]|academisch\s+ziekenhuis|university\s+(?:medical|hospital)|"
            r"neuromuscular\s+center|motor\s+neuron\s+disease\s+clinic|el\s+escorial|gold\s+coast\s+criteria)\b",
            re.I,
        ),
        "Matched academic/ALS center keywords",
    ),
    (
        "commercial_dtc_lab",
        re.compile(
            r"\b(?:arminlabs|mosaic\s*dx|great\s*plains\s+lab|medivere|bloedwaardentest|verisana|"
            r"biovis|ganzimmun|dutch\s+test|precision\s+analytical|genova\s+diagnostics|doctor'?s\s+data|"
            r"vibrant\s+(?:wellness|america)|realtime\s+lab|mycometrics|ermi\b|23andme|ancestrydna|"
            r"nebula\s+genomics|dante\s+labs|sequencing\.com|nordic\s+labs|nutripath|cera\s*screen|"
            r"microbiome\s+report|mycotox\w*\s+panel|hair\s+tissue\s+mineral)\b",
            re.I,
        ),
        "Matched commercial/DTC laboratory keywords",
    ),
    (
        "accredited_clinical_lab",
        re.compile(
            r"\b(?:iso\s*15189|rv[aA]\s*m\d+|saltro|star[\-\s]?shl|certe|sho\s+centra|atals?medial|"
            r"diagnostiek\s+voor\s+u|joren|reinier\s+hdc|labpon|eurofins\s+clinical|synlab|quest\s+diagnostics|"
            r"labcorp|klinisch\s+chemisch|laboratorium\s+geneeskunde|hematologie\s+uitslag|"
            r"clia\s*(?:id|#|number)|cap\s+accredited)\b",
            re.I,
        ),
        "Matched accredited clinical lab keywords",
    ),
    (
        "regular_hospital",
        re.compile(
            r"\b(?:ziekenhuis|hospital|polikliniek|poli\s+neurologie|neuroloog|neurology\s+consult|"
            r"longarts|pulmonolog|revalidatie(?:centrum|arts)|ontslagbrief|verwijsbrief|"
            r"huisarts|general\s+practitioner|medisch\s+specialist|mri\s+(?:hersenen|brain|spine|cw[kr])|"
            r"emg\s+(?:onderzoek|verslag|report)|electromyograph)\b",
            re.I,
        ),
        "Matched hospital/specialist clinical keywords",
    ),
    (
        "integrative_clinic",
        re.compile(
            r"\b(?:orthomoleculair|functionele\s+geneeskunde|functional\s+medicine|integrative\s+(?:medicine|clinic)|"
            r"complementaire\s+arts|lyme\s*(?:kliniek|clinic|arts)|milieugeneeskund|environmental\s+medicine|"
            r"avig\b|mbog\b|ifm\s+certified|chelatie\s*therap|chelation\s+clinic|iv\s+glutathione\s+clinic)\b",
            re.I,
        ),
        "Matched integrative/complementary clinic keywords",
    ),
    (
        "alternative_practitioner",
        re.compile(
            r"\b(?:natuurgeneeskund|naturopath|homeopa|acupunctu|osteopa|kinesiolog|mesolog|"
            r"chiropract|fytotherap|herbalist|ayurved|reiki|shiatsu|iriscopie|iridolog|"
            r"alternatieve\s+(?:therap|praktijk|genees))\b",
            re.I,
        ),
        "Matched alternative practitioner keywords",
    ),
    (
        "paramedical_care",
        re.compile(
            r"\b(?:fysiotherap|physiotherap|physical\s+therap|ergotherap|occupational\s+therap|"
            r"logopedi|speech\s+therap|di[eë]tist|dietitian|nutritionist|thuiszorg|home\s+care|"
            r"centrum\s+voor\s+thuisbeademing|\bctb\b|respiratory\s+therap|niv\s+settings|bipap\s+download)\b",
            re.I,
        ),
        "Matched paramedical/supportive care keywords",
    ),
    (
        "patient_self_tracking",
        re.compile(
            r"\b(?:dagboek|diary|logboek|symptom\s+log|klachten\s*lijst|supplement(?:en)?\s*lijst|"
            r"medicatie\s*overzicht|eigen\s+meting|self[\-\s]track|alsfrs[\-\s]?r\s*(?:log|tracker|score)|"
            r"garmin|apple\s+watch|fitbit|oura\s+ring|whoop|withings|bloodwork\.xlsx|mijn\s+notities)\b",
            re.I,
        ),
        "Matched self-tracking/personal log keywords",
    ),
    (
        "background_reference",
        re.compile(
            r"\b(?:doi:\s*10\.|pmid|pubmed|abstract\b|introduction\b|references\b|et\s+al\.|"
            r"systematic\s+review|meta[\-\s]analysis|clinical\s+trial|brochure|informatiefolder|"
            r"wikipedia|blog\s+post|newsletter)\b",
            re.I,
        ),
        "Matched reference/article keywords",
    ),
)


def classify_document_type_heuristic(name: str, text: str, origin: str = "") -> tuple[str, str]:
    """Deterministically classify a document's source type using filename + text keywords."""
    if origin == "pasted_note":
        return "patient_self_tracking", "Pasted personal notes"

    sample = f"{name or ''}\n{(text or '')[:4500]}"
    for type_id, pattern, reason in _HEURISTIC_RULES:
        if pattern.search(sample):
            return type_id, reason

    # Spreadsheets with personal tracking/lab compilation names often represent self-tracking
    if (name or "").lower().endswith((".xlsx", ".xls", ".ods", ".csv")):
        return "patient_self_tracking", "Spreadsheet format (defaulted to self-tracking)"

    return "background_reference", "No specific institutional markers detected (default)"


def classify_and_summarize_document(
    *,
    name: str,
    text: str,
    origin: str = "",
    sidecar_document_type: str | None = None,
    gemini_client: Any = None,
    use_ai: bool = True,
    api_key_override: str | None = None,
    model_override: str | None = None,
) -> tuple[str, str, str, list[str]]:
    """Classify document source type AND generate a 1–2 line factual AI content summary in one Gemini call.

    Sidecar `document_type` always overrides the detected type, while still allowing Gemini to produce
    the factual content summary when AI is enabled.

    Returns `(document_type_id, detection_source, reason, ai_summary_lines)`.
    """
    norm_sc = normalize_document_type(sidecar_document_type) if sidecar_document_type else None
    ai_type: str | None = None
    ai_reason = ""
    ai_summary: list[str] = []

    if use_ai and gemini_client is not None and (text or name):
        try:
            cfg = gemini_client.get_config(
                api_key_override=api_key_override,
                model_override=model_override,
            )
            if cfg.configured:
                catalog_lines = "\n".join(
                    f"- {item['id']}: {item['label']} ({item['description']})"
                    for item in DOCUMENT_TYPE_CATALOG
                )
                system_instruction = (
                    "You analyze a medical or health-related document for a person with ALS.\n"
                    "Perform TWO tasks in one compact JSON response:\n"
                    "1. Classify the document into exactly ONE document_type ID from the allowed list:\n"
                    f"{catalog_lines}\n"
                    "2. Write 1 or 2 concise, factual summary bullets (max 140 chars each) capturing the MOST IMPORTANT "
                    "substance of the document (e.g., key table values, lab/environmental findings, test results, "
                    "diagnoses, or main conclusion). Write in the document's language (Dutch if Dutch, else English).\n\n"
                    "Rules:\n"
                    "- Completely IGNORE boilerplate metadata such as email headers (Van/Aan/Verzonden/From/Sent/Date), "
                    "greetings, signatures, or legal disclaimers.\n"
                    "- Never fabricate measurements or conclusions not present in the excerpt.\n"
                    "- Return ONLY a valid JSON object:\n"
                    "  {\"document_type\": \"<id>\", \"reason\": \"<max 10 words>\", \"summary\": [\"<bullet 1>\", \"<bullet 2>\"]}\n"
                    "- Do NOT include markdown code fences or any extra text."
                )
                excerpt = (text or "").strip()[:4800]
                user_prompt = (
                    f"Filename / path: {name}\n"
                    f"Origin: {origin}\n\n"
                    f"Document excerpt:\n{excerpt or '(no text extracted)'}"
                )
                res = gemini_client.generate(
                    system_instruction=system_instruction,
                    user_prompt=user_prompt,
                    api_key_override=api_key_override,
                    model_override=model_override,
                    temperature=0.0,
                    max_output_tokens=320,
                )
                raw_out = (res.text or "").strip()
                raw_out = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_out, flags=re.I).strip()
                m_obj = re.search(r"\{.*\}", raw_out, flags=re.S)
                if m_obj:
                    parsed = json.loads(m_obj.group(0))
                    cand = normalize_document_type(parsed.get("document_type"))
                    if cand:
                        ai_type = cand
                        ai_reason = str(parsed.get("reason") or "Classified by Gemini AI").strip()[:120]
                    raw_sum = parsed.get("summary")
                    if isinstance(raw_sum, list):
                        for item in raw_sum:
                            s = str(item or "").strip().lstrip("-•* ").strip()
                            if s:
                                ai_summary.append(s[:180])
                            if len(ai_summary) >= 2:
                                break
                    elif isinstance(raw_sum, str) and raw_sum.strip():
                        ai_summary.append(raw_sum.strip()[:180])
        except Exception:  # noqa: BLE001
            pass

    if norm_sc:
        return norm_sc, "sidecar", "Explicitly set in .json sidecar", ai_summary

    if origin == "pasted_note":
        return "patient_self_tracking", "heuristic", "Pasted personal notes", ai_summary

    if ai_type:
        return ai_type, "ai", ai_reason, ai_summary

    h_type, h_reason = classify_document_type_heuristic(name, text, origin=origin)
    h_source = "default" if "(default)" in h_reason else "heuristic"
    return h_type, h_source, h_reason, ai_summary


def classify_and_summarize_batch(
    items: list[dict[str, Any]],
    *,
    gemini_client: Any = None,
    use_ai: bool = True,
    api_key_override: str | None = None,
    model_override: str | None = None,
    batch_size: int = 7,
) -> dict[str, tuple[str, str, str, list[str]]]:
    """Classify document source types and generate 1–2 line factual summaries in batches (6–8 docs/call).

    Each item dict in `items` should contain:
        `{"id": str, "name": str, "text": str, "origin": str, "sidecar_document_type": str | None}`

    Returns `{item_id: (document_type_id, detection_source, reason, ai_summary_lines)}`.
    """
    results: dict[str, tuple[str, str, str, list[str]]] = {}
    if not items:
        return results

    ai_ready = False
    if use_ai and gemini_client is not None:
        try:
            cfg = gemini_client.get_config(
                api_key_override=api_key_override,
                model_override=model_override,
            )
            ai_ready = bool(cfg.configured)
        except Exception:  # noqa: BLE001
            ai_ready = False

    ai_map: dict[str, tuple[str | None, str, list[str]]] = {}
    if ai_ready:
        catalog_lines = "\n".join(
            f"- {item['id']}: {item['label']} ({item['description']})"
            for item in DOCUMENT_TYPE_CATALOG
        )
        system_instruction = (
            "You analyze a batch of medical or health-related documents for a person with ALS.\n"
            "For EACH document in the batch, perform TWO tasks:\n"
            "1. Classify it into exactly ONE document_type ID from the allowed list:\n"
            f"{catalog_lines}\n"
            "2. Write 1 or 2 concise, factual summary bullets (max 140 chars each) capturing the MOST IMPORTANT "
            "substance (key table values, lab/environmental findings, test results, diagnoses, or main conclusion). "
            "Write each document's summary in that document's language (Dutch if Dutch, else English).\n\n"
            "Rules:\n"
            "- Completely IGNORE boilerplate metadata such as email headers (Van/Aan/Verzonden/From/Sent/Date), "
            "greetings, signatures, or legal disclaimers.\n"
            "- Never fabricate measurements or conclusions not present in the excerpt.\n"
            "- Return ONLY a valid JSON array with one object per input document:\n"
            "  [{\"id\": \"<exact input id>\", \"document_type\": \"<type_id>\", \"reason\": \"<max 10 words>\", "
            "\"summary\": [\"<bullet 1>\", \"<bullet 2>\"]}]\n"
            "- Do NOT include markdown code fences or any extra text."
        )

        step = max(1, min(batch_size, 10))
        for start in range(0, len(items), step):
            chunk = items[start : start + step]
            doc_blocks: list[str] = []
            for it in chunk:
                iid = str(it.get("id") or "")
                nm = str(it.get("name") or "")
                orig = str(it.get("origin") or "")
                excerpt = str(it.get("text") or "").strip()[:1800] or "(no text extracted)"
                doc_blocks.append(f"=== DOCUMENT id={iid} ===\nFilename: {nm}\nOrigin: {orig}\nExcerpt:\n{excerpt}")
            user_prompt = "\n\n".join(doc_blocks)
            try:
                res = gemini_client.generate(
                    system_instruction=system_instruction,
                    user_prompt=user_prompt,
                    api_key_override=api_key_override,
                    model_override=model_override,
                    temperature=0.0,
                    max_output_tokens=min(2048, 260 * len(chunk)),
                )
                raw_out = (res.text or "").strip()
                raw_out = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_out, flags=re.I).strip()
                m_arr = re.search(r"\[.*\]", raw_out, flags=re.S)
                if m_arr:
                    parsed_arr = json.loads(m_arr.group(0))
                    if isinstance(parsed_arr, list):
                        for entry in parsed_arr:
                            if not isinstance(entry, dict):
                                continue
                            eid = str(entry.get("id") or "").strip()
                            if not eid:
                                continue
                            cand = normalize_document_type(entry.get("document_type"))
                            reason = str(entry.get("reason") or "Classified by Gemini AI").strip()[:120]
                            raw_sum = entry.get("summary")
                            sum_lines: list[str] = []
                            if isinstance(raw_sum, list):
                                for s_item in raw_sum:
                                    s = str(s_item or "").strip().lstrip("-•* ").strip()
                                    if s:
                                        sum_lines.append(s[:180])
                                    if len(sum_lines) >= 2:
                                        break
                            elif isinstance(raw_sum, str) and raw_sum.strip():
                                sum_lines.append(raw_sum.strip()[:180])
                            ai_map[eid] = (cand, reason, sum_lines)
            except Exception:  # noqa: BLE001
                continue

    for it in items:
        iid = str(it.get("id") or "")
        nm = str(it.get("name") or "")
        txt = str(it.get("text") or "")
        orig = str(it.get("origin") or "")
        norm_sc = normalize_document_type(it.get("sidecar_document_type"))
        ai_type, ai_reason, ai_summary = ai_map.get(iid, (None, "", []))

        if norm_sc:
            results[iid] = (norm_sc, "sidecar", "Explicitly set in .json sidecar", ai_summary)
        elif orig == "pasted_note":
            results[iid] = ("patient_self_tracking", "heuristic", "Pasted personal notes", ai_summary)
        elif ai_type:
            results[iid] = (ai_type, "ai", ai_reason, ai_summary)
        else:
            h_type, h_reason = classify_document_type_heuristic(nm, txt, origin=orig)
            h_source = "default" if "(default)" in h_reason else "heuristic"
            results[iid] = (h_type, h_source, h_reason, ai_summary)

    return results


def classify_document_type(
    *,
    name: str,
    text: str,
    origin: str = "",
    sidecar_document_type: str | None = None,
    gemini_client: Any = None,
    use_ai: bool = True,
    api_key_override: str | None = None,
    model_override: str | None = None,
) -> tuple[str, str, str]:
    """Classify a document's source type via Sidecar override -> Gemini AI -> local heuristic."""
    dt_id, dt_source, dt_reason, _ = classify_and_summarize_document(
        name=name,
        text=text,
        origin=origin,
        sidecar_document_type=sidecar_document_type,
        gemini_client=gemini_client,
        use_ai=use_ai,
        api_key_override=api_key_override,
        model_override=model_override,
    )
    return dt_id, dt_source, dt_reason
