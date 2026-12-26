# ALS-Agent-Team

A modular **ALS (Amyotrophic Lateral Sclerosis)** research and personal assistance workspace organized into two independent, specification-driven subprojects:

1. **`central/`** — The **Central Agent Network** (domain-named research agents for probable ALS causes, documented ALS reversals, correlation analysis, and self-contained HTML web presentation).
2. **`personal_agent/`** — The **Personal pALS Environment** (local, privacy-first assistant providing interactive ALS dialogue, private multi-format file/folder investigation, and a localhost web GUI).

Every architectural level includes a concise, standardized `SPEC.md` (starting at [SPEC.md](SPEC.md)).

## Project Structure

```text
ALS-Agent-Team/
├── SPEC.md                             # Root system specification & cross-cutting rules
├── central/                            # Central Agent Network
│   ├── SPEC.md                         # Central network orchestration & output contract
│   ├── README.md
│   ├── agents/
│   │   ├── als_causes/                 # Investigates probable ALS causes & mechanisms (+ SPEC.md)
│   │   ├── als_reversals/              # HealingALS individual reversals & recovery approaches (+ SPEC.md)
│   │   ├── promising_treatments/       # Dr. Bedlack ST.A.R./R.O.A.R./ALSUntangled & trials (+ SPEC.md)
│   │   ├── correlation_analysis/       # 3-source correlation into Top-10 ranking (+ SPEC.md)
│   │   ├── practical_suggestions/      # 5 plain-language practical pointers to explore (+ SPEC.md)
│   │   ├── latest_als_news/            # Independent daily 1-min surf for latest ALS news (+ SPEC.md)
│   │   └── web_presentation/           # Generates multi-page HTML5 site (+ SPEC.md)
│   └── output/                         # Generated JSON, Markdown, and HTML reports (gitignored)
├── personal_agent/                     # Personal pALS Environment (standalone subproject)
│   ├── SPEC.md                         # Personal environment overview & privacy boundaries
│   ├── README.md                       # Setup & local testing instructions
│   ├── ARCHITECTURE.md                 # Component & privacy-boundary Mermaid diagram
│   ├── run_personal_agent.bat          # Windows launcher for the local web GUI
│   ├── dialogue/                       # Interactive pALS dialogue & PII sanitizer (+ SPEC.md)
│   │   └── knowledge_client.py         # Privacy sanitizer + Central Knowledge bridge / stub
│   ├── private_data/                   # Private multi-format data investigation (+ SPEC.md)
│   │   ├── document_analyzer.py        # Local parser & central-knowledge pattern comparator
│   │   ├── drive_client.py             # Strict read-only Google Drive v3 client (GET-only)
│   │   └── file_rules.py               # Unified allowlist & graceful skip rules
│   ├── app/                            # Local Web GUI & HTTP server (+ SPEC.md)
│   │   ├── server.py                   # Zero-dependency localhost HTTP server (Python stdlib)
│   │   └── static/index.html           # Interactive ALS dialogue & private investigation UI
│   └── data/                           # Local personal data directory (gitignored)
├── docs/
│   ├── ARCHITECTURE.md                 # System-wide Mermaid architecture overview
│   └── index.html                      # Published self-contained HTML overview
├── requirements.txt
├── run_all.bat                         # Windows one-click runner for central/
├── run_all.sh                          # Linux/macOS/Chromebook runner for central/
└── .venv/
```

## Installation

The shared `.venv` virtual environment holds all packages needed by `central/`. Both `run_all.bat` and `run_all.sh` automatically create `.venv` and install `requirements.txt` if missing. (`personal_agent/` uses only the Python standard library.)

**Windows (PowerShell / Command Prompt):**
```powershell
python -m venv .venv
.venv\Scripts\pip.exe install -r requirements.txt
```

**macOS / Linux / Chromebook:**
```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## 1. Running the Central Agent Network (`central/`)

**Windows:**
```cmd
run_all.bat
```
Pass `--no-pause` when running non-interactively from a terminal (`run_all.bat --no-pause`).

**macOS / Linux / Chromebook:**
```bash
./run_all.sh
```

### Individual Central Agents
- **1. ALS Causes:** `.venv/bin/python central/agents/als_causes/main.py` → `central/output/als_causes.json`
- **2. ALS Reversals (HealingALS):** `.venv/bin/python central/agents/als_reversals/main.py` → `central/output/als_reversals.json` & `.md`
- **3. Promising Treatments (Dr. Bedlack):** `.venv/bin/python central/agents/promising_treatments/main.py` → `central/output/promising_treatments.json` & `.md`
- **4. Correlation Analysis (3-Source):** `.venv/bin/python central/agents/correlation_analysis/main.py` → `central/output/correlation_analysis.json` & `.md`
- **5. Practical Suggestions:** `.venv/bin/python central/agents/practical_suggestions/main.py` → `central/output/practical_suggestions.json` & `.md`
- **6. Web Presentation:** `.venv/bin/python central/agents/web_presentation/main.py` → `central/output/als_overview.html` (+ 6 subpages; pass `--output docs/index.html` to publish to GitHub Pages)
- **Daily News (Independent):** `.venv/bin/python central/agents/latest_als_news/main.py` → `central/output/latest_als_news.json`, `.md`, & `news.html` (pass `--html-output docs/news.html` for GitHub Pages)

### Automated GitHub Pages Updates
- **Weekly research pipeline ([`.github/workflows/weekly-update.yml`](.github/workflows/weekly-update.yml)):** Runs all 6 stages every Monday at `04:43 UTC` (or manually via *Run workflow*) and updates the 7 research pages in `docs/`.
- **Daily ALS news monitor ([`.github/workflows/daily-news.yml`](.github/workflows/daily-news.yml)):** Runs daily at `05:17 UTC` (or manually via *Run workflow*) for up to 1 minute and updates only `docs/news.html`.

## 2. Running the Personal pALS Environment (`personal_agent/`)

Start the lightweight local web interface (no extra packages needed):

**Windows:**
```cmd
personal_agent\run_personal_agent.bat
```
or:
```powershell
.venv\Scripts\python.exe personal_agent\app\server.py
```

**macOS / Linux / Chromebook:**
```bash
python3 personal_agent/app/server.py
```

Then open **http://127.0.0.1:8080** in your browser. See [personal_agent/SPEC.md](personal_agent/SPEC.md), [personal_agent/README.md](personal_agent/README.md), and [personal_agent/ARCHITECTURE.md](personal_agent/ARCHITECTURE.md) for details.
