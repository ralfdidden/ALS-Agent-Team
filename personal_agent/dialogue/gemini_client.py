"""Zero-dependency Gemini REST API client for the Personal pALS Environment.

Uses only the Python standard library (`urllib.request`, `json`, `os`, `pathlib`).
Supports loading `GEMINI_API_KEY` and `GEMINI_MODEL` from:
1. Per-request override (from the local web UI settings field — never persisted to Git),
2. Process environment variables, or
3. Local gitignored `personal_agent/.env`.

Includes strict character/token bounding so even large medical report folders
stay fast and inexpensive (~a few cents or less per analysis).
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

DIALOGUE_DIR = Path(__file__).resolve().parent
PERSONAL_ROOT = DIALOGUE_DIR.parent
DEFAULT_ENV_PATH = PERSONAL_ROOT / ".env"

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
DEFAULT_MAX_CONTEXT_CHARS = 40_000  # ~10,000 tokens cap to keep costs at fractions of a cent
GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"

# Approximate list pricing (USD per 1M tokens) for transparent cost estimation in the UI.
_PRICING_PER_1M: dict[str, tuple[float, float]] = {
    "flash-lite": (0.10, 0.40),
    "flash": (0.30, 2.50),
    "pro": (1.25, 10.00),
}


class GeminiError(RuntimeError):
    """Raised when a Gemini API call fails or is misconfigured."""


@dataclass(frozen=True)
class GeminiConfig:
    api_key: str = ""
    model: str = DEFAULT_GEMINI_MODEL
    max_context_chars: int = DEFAULT_MAX_CONTEXT_CHARS
    source: str = "none"  # "request" | "env_var" | "dotenv" | "none"

    @property
    def configured(self) -> bool:
        return bool(self.api_key.strip())

    def public_status(self) -> dict[str, Any]:
        """Return strictly non-secret AI status safe to expose via /api/health."""
        return {
            "ai_configured": self.configured,
            "ai_provider": "gemini" if self.configured else "none",
            "ai_model": self.model,
            "ai_config_source": self.source,
            "ai_max_context_chars": self.max_context_chars,
        }


@dataclass(frozen=True)
class GeminiUsage:
    model: str
    prompt_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    estimated_cost_usd: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class GeminiResult:
    text: str
    usage: GeminiUsage


def _parse_dotenv(env_path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not env_path.is_file():
        return values
    try:
        for raw_line in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip()
            if len(val) >= 2 and ((val[0] == '"' and val[-1] == '"') or (val[0] == "'" and val[-1] == "'")):
                val = val[1:-1]
            if key:
                values[key] = val
    except OSError:
        return values
    return values


def load_gemini_config(
    env_path: Path = DEFAULT_ENV_PATH,
    api_key_override: str | None = None,
    model_override: str | None = None,
) -> GeminiConfig:
    """Resolve Gemini configuration without ever exposing or logging the API key."""
    dotenv = _parse_dotenv(env_path)

    raw_override_key = (api_key_override or "").strip()
    env_var_key = (os.environ.get("GEMINI_API_KEY") or "").strip()
    dotenv_key = (dotenv.get("GEMINI_API_KEY") or "").strip()

    if raw_override_key:
        api_key = raw_override_key
        source = "request"
    elif env_var_key:
        api_key = env_var_key
        source = "env_var"
    elif dotenv_key:
        api_key = dotenv_key
        source = "dotenv"
    else:
        api_key = ""
        source = "none"

    model = (
        (model_override or "").strip()
        or (os.environ.get("GEMINI_MODEL") or "").strip()
        or (dotenv.get("GEMINI_MODEL") or "").strip()
        or DEFAULT_GEMINI_MODEL
    )

    raw_cap = (
        (os.environ.get("GEMINI_MAX_CONTEXT_CHARS") or "").strip()
        or (dotenv.get("GEMINI_MAX_CONTEXT_CHARS") or "").strip()
    )
    try:
        max_chars = int(raw_cap) if raw_cap else DEFAULT_MAX_CONTEXT_CHARS
        max_chars = max(4_000, min(max_chars, 200_000))
    except ValueError:
        max_chars = DEFAULT_MAX_CONTEXT_CHARS

    return GeminiConfig(
        api_key=api_key,
        model=model,
        max_context_chars=max_chars,
        source=source,
    )


def estimate_cost_usd(model: str, prompt_tokens: int, output_tokens: int) -> float:
    low = model.lower()
    if "flash-lite" in low or "lite" in low:
        in_rate, out_rate = _PRICING_PER_1M["flash-lite"]
    elif "pro" in low:
        in_rate, out_rate = _PRICING_PER_1M["pro"]
    else:
        in_rate, out_rate = _PRICING_PER_1M["flash"]
    cost = (max(0, prompt_tokens) / 1_000_000.0) * in_rate + (max(0, output_tokens) / 1_000_000.0) * out_rate
    return round(cost, 6)


def truncate_text(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    return text[:max_chars].rstrip() + "\n...[truncated to keep prompt compact & low-cost]"


class GeminiClient:
    """Thin stdlib-only REST client for Google Gemini `generateContent`."""

    def __init__(self, env_path: Path = DEFAULT_ENV_PATH, timeout: float = 45.0) -> None:
        self.env_path = env_path
        self.timeout = timeout

    def get_config(
        self,
        api_key_override: str | None = None,
        model_override: str | None = None,
    ) -> GeminiConfig:
        return load_gemini_config(
            env_path=self.env_path,
            api_key_override=api_key_override,
            model_override=model_override,
        )

    def generate(
        self,
        *,
        system_instruction: str,
        user_prompt: str,
        history: list[dict[str, str]] | None = None,
        api_key_override: str | None = None,
        model_override: str | None = None,
        temperature: float = 0.25,
        max_output_tokens: int = 1600,
    ) -> GeminiResult:
        cfg = self.get_config(api_key_override=api_key_override, model_override=model_override)
        if not cfg.configured:
            raise GeminiError("Gemini API key is not configured.")

        contents: list[dict[str, Any]] = []
        for turn in (history or [])[-8:]:
            role = str(turn.get("role") or "").strip().lower()
            text = str(turn.get("text") or "").strip()
            if not text:
                continue
            gemini_role = "model" if role in ("model", "assistant") else "user"
            contents.append({"role": gemini_role, "parts": [{"text": truncate_text(text, 3000)}]})

        contents.append(
            {
                "role": "user",
                "parts": [{"text": truncate_text(user_prompt, cfg.max_context_chars)}],
            }
        )

        payload: dict[str, Any] = {
            "system_instruction": {"parts": [{"text": system_instruction}]},
            "contents": contents,
            "generationConfig": {
                "temperature": temperature,
                "maxOutputTokens": max_output_tokens,
            },
        }

        safe_model = cfg.model.strip().lstrip("/")
        if safe_model.startswith("models/"):
            safe_model = safe_model[len("models/") :]

        models_to_try = [safe_model]
        if safe_model != DEFAULT_GEMINI_MODEL:
            models_to_try.append(DEFAULT_GEMINI_MODEL)

        raw = ""
        used_model = safe_model
        for attempt_idx, candidate_model in enumerate(models_to_try):
            url = f"{GEMINI_API_BASE}/{candidate_model}:generateContent"
            rate_limit_retries = 0
            while True:
                req = urllib.request.Request(
                    url,
                    data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                    headers={
                        "Content-Type": "application/json; charset=utf-8",
                        "x-goog-api-key": cfg.api_key,
                        "User-Agent": "PersonalPALSAgent/1.0",
                    },
                    method="POST",
                )
                try:
                    with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                        raw = resp.read().decode("utf-8", errors="replace")
                    used_model = candidate_model
                    break
                except urllib.error.HTTPError as exc:
                    err_body = ""
                    try:
                        err_body = exc.read().decode("utf-8", errors="ignore")
                        parsed_err = json.loads(err_body)
                        msg = (parsed_err.get("error") or {}).get("message") or err_body[:240]
                    except Exception:  # noqa: BLE001
                        msg = err_body[:240] or str(exc)
                    # If a legacy/deprecated model returns 404, automatically retry once with DEFAULT_GEMINI_MODEL
                    if exc.code == 404 and attempt_idx + 1 < len(models_to_try):
                        break
                    if exc.code in (401, 403):
                        raise GeminiError(f"Gemini API key rejected (HTTP {exc.code}): {msg}") from exc
                    if exc.code == 429:
                        # Automatically wait and retry once on transient per-minute rate limits
                        m_wait = re.search(r"retry\s+in\s+(\d+(?:\.\d+)?)s", msg, re.I)
                        wait_s = float(m_wait.group(1)) if m_wait else (15.0 if "per minute" in msg.lower() else 999.0)
                        if rate_limit_retries < 1 and wait_s <= 35.0:
                            rate_limit_retries += 1
                            time.sleep(min(wait_s + 1.0, 36.0))
                            continue
                        raise GeminiError(f"Gemini rate limit or quota reached (HTTP 429): {msg}") from exc
                    raise GeminiError(f"Gemini API HTTP {exc.code}: {msg}") from exc
                except urllib.error.URLError as exc:
                    raise GeminiError(f"Could not reach Gemini API: {exc.reason}") from exc
                except TimeoutError as exc:
                    raise GeminiError("Gemini API request timed out.") from exc
            if raw:
                break

        safe_model = used_model

        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise GeminiError("Gemini API returned invalid JSON.") from exc

        candidates = data.get("candidates") or []
        text_parts: list[str] = []
        if candidates and isinstance(candidates[0], dict):
            content = candidates[0].get("content") or {}
            for part in content.get("parts") or []:
                if isinstance(part, dict) and part.get("text"):
                    text_parts.append(str(part["text"]))

        answer_text = "\n".join(text_parts).strip()
        if not answer_text:
            block_reason = ((data.get("promptFeedback") or {}).get("blockReason")) or ""
            raise GeminiError(
                f"Gemini returned an empty response{f' (blocked: {block_reason})' if block_reason else ''}."
            )

        meta = data.get("usageMetadata") or {}
        prompt_tokens = int(meta.get("promptTokenCount") or 0)
        output_tokens = int(meta.get("candidatesTokenCount") or 0)
        total_tokens = int(meta.get("totalTokenCount") or (prompt_tokens + output_tokens))
        usage = GeminiUsage(
            model=safe_model,
            prompt_tokens=prompt_tokens,
            output_tokens=output_tokens,
            total_tokens=total_tokens,
            estimated_cost_usd=estimate_cost_usd(safe_model, prompt_tokens, output_tokens),
        )
        return GeminiResult(text=answer_text, usage=usage)
