"""
Dashboard Data Exporter

Exports analytics, briefing, and contract data into a JSON file
that the React dashboard reads. This is the bridge between your
Python pipeline and the frontend.

The exported JSON gets committed to the repo and served via
GitHub Pages — zero hosting cost.
"""

import json
import os
from datetime import datetime, timedelta

from src.analytics import compute_analytics
from src.storage import (
    get_recent_federal_awards,
    get_recent_sbir_awards,
    get_recent_edgar_filings,
    get_stats,
)
from src.config import resolve_entity, is_edgar_relevant, BRIEFING_OUTPUT_DIR


def export_dashboard_data(days: int = 30, output_dir: str = "docs"):
    """
    Export all dashboard data as a single JSON file.
    Saved to docs/ because GitHub Pages serves from there.
    """
    os.makedirs(output_dir, exist_ok=True)
    
    print("Computing analytics for dashboard export...")
    analytics = compute_analytics(days=days)
    
    # Read the latest briefing markdown
    briefing_text = _get_latest_briefing()
    
    # Build the dashboard data structure
    dashboard = {
        "generated_at": datetime.now().isoformat(),
        "period": {
            "start": (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d"),
            "end": datetime.now().strftime("%Y-%m-%d"),
            "days": days,
        },
        "totals": analytics["totals"],
        "briefing_markdown": briefing_text,
        "top_recipients": [
            {
                "entity": r["entity"],
                "total_funding": r["total_funding"],
                "award_count": r["award_count"],
                "top_awards": r["top_awards"][:3],
            }
            for r in analytics["top_recipients"][:15]
        ],
        "agency_breakdown": analytics["agency_breakdown"][:8],
        "cross_source_signals": [
            {
                "entity": s["entity"],
                "sources": s["sources"],
                "source_count": s["source_count"],
                "federal_total": s["details"].get("federal_total", 0),
                "sbir_total": s["details"].get("sbir_total", 0),
                "edgar_filings": s["details"].get("edgar_filings", 0),
            }
            for s in analytics["cross_source_signals"]
        ],
        "sector_concentration": _simplify_sectors(analytics["sector_concentration"]),
        "new_entrants": analytics["new_entrants"][:10],
        "edgar_filings": [
            {
                "company": f.get("company", ""),
                "form_type": f.get("form_type", ""),
                "filed_date": f.get("filed_date", ""),
                "matched_keyword": f.get("matched_keyword", ""),
            }
            for f in analytics["edgar_relevant"][:15]
        ],
        "recent_awards": _get_recent_awards_for_table(days),
        "db_stats": get_stats(),
    }
    
    filepath = os.path.join(output_dir, "data.json")
    with open(filepath, "w") as f:
        json.dump(dashboard, f, indent=2, default=str)
    
    print(f"✓ Dashboard data exported to {filepath}")
    return filepath


def _get_latest_briefing() -> str:
    """Read the most recent briefing markdown file."""
    if not os.path.exists(BRIEFING_OUTPUT_DIR):
        return "No briefing generated yet. Run `python run.py` first."
    
    files = sorted(
        [f for f in os.listdir(BRIEFING_OUTPUT_DIR) if f.endswith(".md")],
        reverse=True,
    )
    
    if not files:
        return "No briefing generated yet."
    
    with open(os.path.join(BRIEFING_OUTPUT_DIR, files[0])) as f:
        return f.read()


def _simplify_sectors(sectors: dict) -> list:
    """Simplify sector data for the dashboard."""
    result = []
    for name, data in list(sectors.items())[:8]:
        result.append({
            "sector": name[:60],
            "total_funding": data["total_funding"],
            "award_count": data["award_count"],
            "top_companies": data["top_companies"][:3],
        })
    return result


def _get_recent_awards_for_table(days: int) -> list:
    """Get recent awards formatted for a data table."""
    federal = get_recent_federal_awards(days=days)
    
    awards = []
    for a in federal[:50]:
        awards.append({
            "recipient": resolve_entity(a.get("recipient", "")),
            "amount": a.get("award_amount", 0),
            "agency": a.get("awarding_sub_agency") or a.get("awarding_agency", ""),
            "description": (a.get("description") or "")[:120],
            "date": a.get("start_date", ""),
        })
    
    return awards


if __name__ == "__main__":
    export_dashboard_data()
