#!/usr/bin/env python3
"""
Orbital Capital Intelligence — Main Runner

This is the script you run weekly (or whenever you want fresh data).
It collects from all sources, stores everything, and generates a briefing.

Usage:
    python run.py                    # Full pipeline: collect + briefing
    python run.py --collect-only     # Just fetch new data
    python run.py --briefing-only    # Just generate briefing from existing data
    python run.py --ingest-filings   # Download & index SEC filings into vector DB
    python run.py --rag-stats        # Show what's in the vector store
    python run.py --stats            # Show database statistics
    python run.py --company "SpaceX" # Deep dive on a specific company
"""

import argparse
import sys
import time
import json
from datetime import datetime, timedelta

from src.storage import (
    init_db,
    store_sbir_awards,
    store_federal_awards,
    store_edgar_filings,
    log_collection_run,
    get_stats,
    get_company_history,
)
from src.collectors.sbir import collect_recent_space_defense_awards
from src.collectors.usaspending import collect_tracked_company_awards
from src.collectors.edgar import collect_space_defense_filings
from src.briefing import generate_briefing


def run_collection(lookback_days: int = 90):
    """Run the full data collection pipeline."""
    print("=" * 60)
    print("ORBITAL CAPITAL INTELLIGENCE — Data Collection")
    print(f"Date: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print(f"Lookback: {lookback_days} days")
    print("=" * 60)
    
    start_time = time.time()
    start_date = (datetime.now() - timedelta(days=lookback_days)).strftime("%Y-%m-%d")
    
    # 1. SBIR Awards
    print("\n[1/3] Collecting SBIR/STTR Awards...")
    try:
        sbir_awards = collect_recent_space_defense_awards()
        sbir_stored = store_sbir_awards(sbir_awards)
        print(f"  → Collected {len(sbir_awards)}, stored {sbir_stored} new")
    except Exception as e:
        print(f"  ✗ SBIR collection failed: {e}")
        sbir_awards = []
        sbir_stored = 0
    
    # 2. Federal Contracts
    print("\n[2/3] Collecting Federal Contract Awards...")
    try:
        federal_awards = collect_tracked_company_awards(start_date=start_date)
        federal_stored = store_federal_awards(federal_awards)
        print(f"  → Collected {len(federal_awards)}, stored {federal_stored} new")
    except Exception as e:
        print(f"  ✗ USAspending collection failed: {e}")
        federal_awards = []
        federal_stored = 0
    
    # 3. SEC Filings
    print("\n[3/3] Collecting SEC EDGAR Filings...")
    try:
        edgar_filings = collect_space_defense_filings(lookback_days=lookback_days)
        edgar_stored = store_edgar_filings(edgar_filings)
        print(f"  → Collected {len(edgar_filings)}, stored {edgar_stored} new")
    except Exception as e:
        print(f"  ✗ EDGAR collection failed: {e}")
        edgar_filings = []
        edgar_stored = 0
    
    duration = time.time() - start_time
    
    # Log the run
    log_collection_run(sbir_stored, federal_stored, edgar_stored, duration)
    
    print("\n" + "=" * 60)
    print(f"Collection complete in {duration:.1f}s")
    print(f"  SBIR:         {sbir_stored} new awards")
    print(f"  USAspending:  {federal_stored} new contracts")
    print(f"  EDGAR:        {edgar_stored} new filings")
    print("=" * 60)
    
    return {
        "sbir": len(sbir_awards),
        "federal": len(federal_awards),
        "edgar": len(edgar_filings),
        "duration": duration,
    }


def run_briefing(days: int = 30):
    """Generate an intelligence briefing."""
    print("\n" + "=" * 60)
    print("ORBITAL CAPITAL INTELLIGENCE — Generating Briefing")
    print("=" * 60)
    
    briefing = generate_briefing(days=days)
    
    print("\n" + briefing)
    return briefing


def show_stats():
    """Display database statistics."""
    stats = get_stats()
    print("\n📊 Database Statistics:")
    print(f"  SBIR Awards:      {stats['sbir_awards']:>8,}")
    print(f"  Federal Contracts: {stats['federal_awards']:>8,}")
    print(f"  EDGAR Filings:    {stats['edgar_filings']:>8,}")
    print(f"  Collection Runs:  {stats['collection_runs']:>8,}")
    print(f"  Briefings:        {stats['briefings']:>8,}")


def company_deep_dive(company: str):
    """Show everything we know about a specific company."""
    history = get_company_history(company)
    
    print(f"\n🔍 Deep Dive: {history['company']}")
    print("=" * 60)
    
    print(f"\n  Total SBIR Funding:    ${history['total_sbir_funding']:>15,.0f}")
    print(f"  Total Federal Funding: ${history['total_federal_funding']:>15,.0f}")
    
    if history["sbir_awards"]:
        print(f"\n  SBIR Awards ({len(history['sbir_awards'])}):")
        for a in history["sbir_awards"][:10]:
            amt = f"${a['award_amount']:,.0f}" if a['award_amount'] else "N/A"
            print(f"    {a['award_year']} | {a['phase']} | {amt} | {a['award_title'][:60]}")
    
    if history["federal_awards"]:
        print(f"\n  Federal Contracts ({len(history['federal_awards'])}):")
        for a in history["federal_awards"][:10]:
            amt = f"${a['award_amount']:,.0f}" if a['award_amount'] else "N/A"
            print(f"    {a['start_date']} | {amt} | {a['description'][:60]}")
    
    if history["edgar_filings"]:
        print(f"\n  SEC Filings ({len(history['edgar_filings'])}):")
        for f in history["edgar_filings"][:10]:
            print(f"    {f['filed_date']} | {f['form_type']} | {f['company_name']}")


def main():
    parser = argparse.ArgumentParser(
        description="Orbital Capital Intelligence — Space & Defense Funding Tracker"
    )
    parser.add_argument("--collect-only", action="store_true", help="Only collect data")
    parser.add_argument("--briefing-only", action="store_true", help="Only generate briefing")
    parser.add_argument("--ingest-filings", action="store_true", help="Download & index SEC filings for RAG")
    parser.add_argument("--export", action="store_true", help="Export data for dashboard (docs/data.json)")
    parser.add_argument("--rag-stats", action="store_true", help="Show vector store statistics")
    parser.add_argument("--stats", action="store_true", help="Show database stats")
    parser.add_argument("--company", type=str, help="Deep dive on a company")
    parser.add_argument("--days", type=int, default=30, help="Lookback period in days")
    
    args = parser.parse_args()
    
    # Always ensure DB exists
    init_db()
    
    if args.stats:
        show_stats()
        return
    
    if args.rag_stats:
        try:
            from src.rag import get_rag_stats
            stats = get_rag_stats()
            print("\n🧠 Vector Store (RAG) Statistics:")
            print(f"  Total chunks indexed: {stats.get('total_chunks', 0)}")
            print(f"  Companies indexed:    {stats.get('companies_indexed', 0)}")
            if stats.get('company_list'):
                print(f"  Companies: {', '.join(stats['company_list'])}")
        except ImportError:
            print("RAG not available. Run: pip install chromadb edgartools")
        return
    
    if args.export:
        from src.export import export_dashboard_data
        export_dashboard_data(days=args.days)
        return
    
    if args.ingest_filings:
        try:
            from src.rag import ingest_company_filings
            # Ingest filings for the most important companies
            priority = [
                "Kratos Defense", "Rocket Lab", "Palantir",
                "Lockheed Martin", "Boeing", "Northrop Grumman",
                "L3Harris", "Leidos", "AeroVironment", "Redwire",
                "BWX Technologies", "Spire Global", "BlackSky",
                "General Dynamics", "SAIC",
            ]
            print("=" * 60)
            print("ORBITAL CAPITAL — SEC Filing Ingestion (RAG)")
            print("=" * 60)
            ingest_company_filings(priority, form_types=["10-K"])
        except ImportError:
            print("RAG dependencies not installed. Run:")
            print("  pip install chromadb edgartools")
        return
    
    if args.stats:
        show_stats()
        return
    
    if args.company:
        company_deep_dive(args.company)
        return
    
    if args.briefing_only:
        run_briefing(days=args.days)
        return
    
    if args.collect_only:
        run_collection(lookback_days=args.days)
        return
    
    # Default: full pipeline
    run_collection(lookback_days=args.days)
    run_briefing(days=args.days)


if __name__ == "__main__":
    main()
