# Orbital Capital Intelligence

A personal intelligence system that tracks where U.S. government and private money is flowing into space, defense, and dual-use technology.

## What This Does

This isn't a dashboard or a news aggregator. It's a system that:

1. **Collects** structured data from free government APIs (SBIR awards, federal contracts, SEC filings)
2. **Cross-references** that data to identify patterns (which companies are getting funded, for what, by whom)
3. **Synthesizes** weekly intelligence briefings using Claude — not link dumps, but actual analysis

## Data Sources

| Source | What It Provides | API |
|--------|-----------------|-----|
| SBIR.gov | DOD/NASA innovation contracts to small companies | Free REST API |
| USAspending.gov | Federal contract awards (the big money) | Free REST API |
| SEC EDGAR | Public company filings mentioning key programs | Free EDGAR full-text search |

## Architecture

```
src/
├── collectors/
│   ├── sbir.py          # SBIR.gov award fetcher
│   ├── usaspending.py   # Federal contract fetcher  
│   └── edgar.py         # SEC filing search
├── storage.py           # SQLite storage layer
├── analyzer.py          # Claude API synthesis
├── briefing.py          # Weekly briefing generator
└── config.py            # Keywords, companies, sectors to track
```

## Setup

```bash
python -m venv venv
source venv/bin/activate
pip install requests anthropic sqlite-utils
```

Set your Anthropic API key:
```bash
export ANTHROPIC_API_KEY=your-key-here
```

## Usage

```bash
# Fetch latest data from all sources
python -m src.collect

# Generate a weekly briefing
python -m src.briefing

# Run the full pipeline
python run.py
```

## What Makes This Different From a Dashboard

A dashboard displays data. This system **watches the world for you** and surfaces signal you'd miss:
- Which obscure companies just got DOD space contracts?
- Is funding shifting from launch to satellite tech?
- Which defense primes are acquiring SBIR-funded startups?
- What does the pattern of recent awards suggest about where the sector is heading?

Built for an audience of one. Built to make you smarter.
