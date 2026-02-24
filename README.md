# Orbital Capital Intelligence

**A personal intelligence system that tracks where U.S. government money flows into space, defense, and dual-use technology.**

[**→ Live Dashboard**](https://tristan333.github.io/orbital-capital/)

This isn't a news aggregator or a dashboard that displays data. It's a system that collects structured data from three government sources, cross-references them using entity resolution, retrieves relevant excerpts from SEC filings using RAG, and synthesizes weekly intelligence briefings using Claude. The output is analysis — who's getting money, for what, from whom, and what it signals about where the sector is heading.

---

## What It Does

Every week, the system:

1. **Collects** federal contract awards from [USAspending.gov](https://usaspending.gov), small business innovation grants from [SBIR.gov](https://sbir.gov), and public company filings from [SEC EDGAR](https://www.sec.gov/edgar/searchedgar/companysearch)
2. **Resolves entities** across sources — "SPACE EXPLORATION TECHNOLOGIES CORP," "Space Exploration Holdings, LLC," and "SpaceX" are recognized as the same company
3. **Filters noise** — airlines mentioning Boeing, pharma companies referencing DARPA grants, and unrelated SPACs are automatically excluded from EDGAR results
4. **Computes analytics** — funding by entity, agency spending breakdowns, sector concentration, and cross-source signals (companies appearing in 2+ government data systems simultaneously)
5. **Retrieves filing intelligence** via RAG — when a company gets flagged, the system searches their indexed 10-K filing for relevant context about revenue, strategy, risk factors, and government contract exposure
6. **Generates an intelligence briefing** using Claude that interprets the pre-computed trends, not just summarizes raw data
7. **Exports to a live dashboard** hosted on GitHub Pages with interactive company dossiers

## Architecture

```
├── src/
│   ├── collectors/
│   │   ├── sbir.py              # SBIR.gov API collector (DOD/NASA/DHS innovation grants)
│   │   ├── usaspending.py       # USAspending.gov API collector (federal contracts)
│   │   └── edgar.py             # SEC EDGAR full-text search collector
│   ├── config.py                # Entity map, keywords, exclusion lists, sector filters
│   ├── storage.py               # SQLite storage layer
│   ├── analytics.py             # Pre-computed trends, cross-source signals, entity resolution
│   ├── rag.py                   # RAG system: filing download, chunking, ChromaDB vector store
│   ├── briefing.py              # Claude-powered briefing generator (uses analytics + RAG)
│   └── export.py                # JSON exporter for the dashboard
├── docs/
│   ├── index.html               # React dashboard (single file, served via GitHub Pages)
│   └── data.json                # Exported dashboard data (regenerated each run)
├── data/
│   ├── orbital_capital.db       # SQLite database (accumulates over time)
│   └── chroma/                  # ChromaDB vector store (indexed 10-K filing chunks)
├── output/
│   └── briefing_YYYY-MM-DD.md   # Generated briefing markdown files
└── run.py                       # Main CLI entry point
```

## Data Sources

| Source | What It Provides | Cost |
|--------|-----------------|------|
| **USAspending.gov** | Federal contract awards — the real money (SpaceX's $3B crew contract, Boeing's $22B ISS award) | Free API |
| **SBIR.gov** | Small business innovation grants — early-stage government R&D bets | Free API |
| **SEC EDGAR** | Public company filings mentioning space/defense programs and keywords | Free API |
| **ChromaDB + EDGAR filings** | Full 10-K/10-Q text, chunked and embedded locally for semantic search | Free (runs locally) |

## Key Features

### Entity Resolution
Government databases use inconsistent names. The system maintains a mapping of ~30 tracked companies with all known legal name variants across sources. `SPACE EXPLORATION TECHNOLOGIES CORP` → `SpaceX`. `LOCKHEED MARTIN CORP` → `Lockheed Martin`. This runs across every data source so cross-referencing actually works.

### Cross-Source Signals
The most valuable feature. When a company appears in USAspending + EDGAR + SBIR simultaneously, that's a high-confidence signal of significant activity. The system automatically detects and ranks these multi-source detections.

### RAG-Enhanced Briefings
The system indexes 10-K annual reports from 15 defense/space companies into a local ChromaDB vector store (~6,800 chunks). During briefing generation, it retrieves relevant excerpts — so instead of "Kratos got a $338M contract," the briefing can say "Kratos got a $338M Space Force contract, and their 10-K shows Space Force-related revenue represents a growing share of their business."

### EDGAR Noise Filtering
A blocklist of companies that trigger false positives (airlines mentioning Boeing, pharma companies citing DARPA grants) plus tightened keyword lists that reduce irrelevant results.

### Interactive Company Dossiers
Click any company name in the dashboard to open their full intelligence profile — every contract, SBIR award, SEC filing, and RAG excerpts from their 10-K organized by category (Business Overview, Government Contracts, Growth Strategy, Risk Factors).

## Setup

```bash
git clone https://github.com/tristan333/orbital-capital.git
cd orbital-capital
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
pip install chromadb edgartools   # Optional: for RAG features
```

Set environment variables:

```bash
export ANTHROPIC_API_KEY=sk-ant-...          # For Claude briefings (~$0.03/run)
export EDGAR_IDENTITY="Your Name you@email"  # Required by SEC for API access
```

## Usage

```bash
# Full pipeline: collect data + generate briefing
python run.py

# Individual steps
python run.py --collect-only         # Fetch new data from all sources
python run.py --briefing-only        # Generate briefing from existing data
python run.py --export               # Export data for the dashboard
python run.py --ingest-filings       # Download & index 10-K filings for RAG
python run.py --stats                # Database statistics
python run.py --rag-stats            # Vector store statistics
python run.py --company "SpaceX"     # Deep dive on a specific company
python run.py --days 90              # Adjust lookback period

# Weekly workflow
python run.py && python run.py --export
git add -A && git commit -m "weekly update" && git push
```

## Costs

| Component | Cost |
|-----------|------|
| Data collection (SBIR, USAspending, EDGAR) | Free |
| SQLite + ChromaDB storage | Free (local) |
| Embeddings (all-MiniLM-L6-v2) | Free (runs on your machine) |
| Claude briefing synthesis | ~$0.03–0.05 per run |
| GitHub Pages hosting | Free |
| **Total per weekly run** | **~$0.05** |

## Tech Stack

- **Python** — data collection, entity resolution, analytics, RAG pipeline
- **SQLite** — persistent storage for all collected data
- **ChromaDB** — local vector database for SEC filing chunks
- **Anthropic Claude API** — intelligence briefing synthesis
- **React** — dashboard frontend (single HTML file, no build step)
- **GitHub Pages** — free hosting for the live dashboard

## What This Teaches

This project touches real engineering problems relevant to institutional finance and data infrastructure:

- **Entity resolution** across messy government data (the same problem institutional finance platforms solve)
- **RAG** as an engineering discipline — document chunking, embeddings, vector search, retrieval-augmented generation
- **Data pipeline architecture** — ETL from multiple APIs into a unified analytical layer
- **LLM integration** — using AI for interpretation of pre-computed analytics, not just summarization
- **Full-stack deployment** — Python backend → JSON export → React frontend → GitHub Pages

---

*Built by [Tristan Paton](https://github.com/tristan333). Data from USAspending.gov, SBIR.gov, and SEC EDGAR. Analysis by Claude.*
