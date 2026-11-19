# ALS-Agent-Team

Een verzameling zelfstandige Python-onderzoeksagents voor onderzoek rondom **ALS (Amyotrofische Laterale Sclerose)**, georganiseerd naast elkaar in de map `agents/`.

## Projectstructuur

```text
ALS-Agent-Team/
├── agents/
│   ├── als_causes/           # Agent 1: Top 5 meest verdachte mogelijke oorzaken van ALS
│   │   ├── main.py
│   │   ├── agent.py
│   │   ├── tools.py
│   │   ├── synthesizer.py
│   │   ├── models.py
│   │   └── renderer.py
│   └── bedlack_reversals/    # Agent 2: Gedocumenteerde ALS-reversals (Dr. Richard Bedlack)
│       ├── instructies.md    # Systeeminstructies en voorkeursbronnen
│       ├── main.py
│       ├── config.py
│       ├── agent.py
│       ├── tools.py
│       ├── extractor.py
│       ├── models.py
│       └── exporter.py
├── output/                   # Gegenereerde JSON- en Markdown-rapporten
├── requirements.txt
└── .venv/
```

## Installatie

De gedeelde virtuele omgeving `.venv` bevat alle benodigde pakketten. Mocht je deze opnieuw willen opzetten:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## Agents uitvoeren

### 1. ALS Oorzaken Agent (`agents/als_causes/`)
Zoekt live op het internet en in PubMed naar de **5 meest verdachte mogelijke oorzaken van ALS** en toont deze gestructureerd in de terminal (en optioneel als JSON).

```bash
# Gestructureerde weergave in de terminal
.venv/bin/python agents/als_causes/main.py

# Volledig rapport als JSON of opslaan naar bestand
.venv/bin/python agents/als_causes/main.py --json
.venv/bin/python agents/als_causes/main.py --output output/als_report.json
```

### 2. Bedlack ALS Reversals Agent (`agents/bedlack_reversals/`)
Leest zijn systeeminstructies en voorkeursbronnen uit `agents/bedlack_reversals/instructies.md`, zoekt live naar de gedocumenteerde **ALS-reversals van Dr. Richard Bedlack** (Duke ALS Clinic, ST.A.R., R.O.A.R., ALSUntangled, PubMed, ClinicalTrials.gov) zonder data te verzinnen, en schrijft het resultaat weg naar zowel JSON als Markdown.

```bash
.venv/bin/python agents/bedlack_reversals/main.py
```

Uitvoerbestanden:
- `output/bedlack_reversals.json` (voor andere agents)
- `output/bedlack_reversals.md` (om zelf te lezen)
