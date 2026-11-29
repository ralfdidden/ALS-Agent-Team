# Personal pALS Environment (`personal_agent/`)

A lightweight, standalone **Personal Agent** subproject for a person living with ALS (**pALS**). It provides a simple local web-based ALS Q&A assistant designed with a strict privacy boundary: personal context stays local in `personal_agent/data/` (ignored by Git), while targeted, privacy-minimized knowledge questions can be forwarded to the **Central Agent Network** (`central/`).

## Subproject Structure

```text
personal_agent/
├── README.md                  # Setup and local usage instructions
├── ARCHITECTURE.md            # Top-level UML Use Case Diagram (UC1–UC3)
├── run_personal_agent.bat     # Windows quick launcher for the local Q&A web UI
├── app/
│   ├── __init__.py
│   ├── knowledge_client.py    # Privacy sanitizer + Central Network hook (local bridge + stub)
│   ├── server.py              # Zero-dependency local HTTP server (Python stdlib)
│   └── static/
│       └── index.html         # Lightweight ALS Q&A web interface
└── data/                      # Local personal data directory (gitignored via .gitignore)
```

## Quick Start (Local Web UI)

No extra Python packages beyond the standard library are required.

**Windows (Command Prompt / PowerShell):**
```powershell
python personal_agent\app\server.py
```
Or double-click `personal_agent\run_personal_agent.bat` (or run `.venv\Scripts\python.exe personal_agent\app\server.py`).

**macOS / Linux / Chromebook:**
```bash
python3 personal_agent/app/server.py
```

Then open your browser at:
```text
http://127.0.0.1:8080
```

### Optional CLI Arguments
- `--host 127.0.0.1` — Bind address (default: localhost only for privacy).
- `--port 8080` — Port number (default: `8080`).
- `--central-url https://...` — Optional future HTTP endpoint for **UC6: Connect Personal pALS Environment** in the Central Agent Network. When omitted, the server automatically bridges to local verified reports in `central/output/` if available, and otherwise responds via its built-in local stub.

## Privacy & Medical Disclaimer
- All files placed inside `personal_agent/data/` are excluded from Git via `.gitignore`.
- Before forwarding any query to the Central Knowledge hook (**UC3**), `knowledge_client.py` strips common personal identifiers (names introduced via "my name is ...", email addresses, phone numbers, dates of birth).
- Answers are informational only, explicitly highlight uncertainty and *correlation vs. causation*, and never constitute medical advice.
