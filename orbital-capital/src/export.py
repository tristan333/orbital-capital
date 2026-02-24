"""
Dashboard Data Exporter v2

Now includes per-company intelligence profiles with:
- All federal contract awards
- All SBIR awards  
- SEC filing activity
- RAG excerpts from their 10-K filings (business overview, risk factors, strategy)
"""

import json
import os
from collections import defaultdict
from datetime import datetime, timedelta

from src.analytics import compute_analytics
from src.storage import (
    get_recent_federal_awards,
    get_recent_sbir_awards,
    get_recent_edgar_filings,
    get_stats,
)
from src.config import resolve_entity, is_edgar_relevant, BRIEFING_OUTPUT_DIR, ENTITY_MAP

# RAG is optional
try:
    from src.rag import query_filings, get_rag_stats, CHROMA_AVAILABLE
    RAG_AVAILABLE = CHROMA_AVAILABLE
except ImportError:
    RAG_AVAILABLE = False


def export_dashboard_data(days: int = 30, output_dir: str = "docs"):
    """Export all dashboard data including company profiles."""
    os.makedirs(output_dir, exist_ok=True)
    
    print("Computing analytics for dashboard export...")
    analytics = compute_analytics(days=days)
    
    briefing_text = _get_latest_briefing()
    
    # Build company profiles
    print("Building company profiles...")
    profiles = _build_company_profiles(analytics, days)
    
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
        "company_profiles": profiles,
        "db_stats": get_stats(),
    }
    
    filepath = os.path.join(output_dir, "data.json")
    with open(filepath, "w") as f:
        json.dump(dashboard, f, indent=2, default=str)
    
    print(f"✓ Dashboard data exported to {filepath}")
    print(f"  Company profiles: {len(profiles)}")
    return filepath


def _build_company_profiles(analytics: dict, days: int) -> dict:
    """
    Build a profile for every company that appears in the data.
    Each profile aggregates all data sources + RAG excerpts.
    """
    federal = analytics.get("_federal", [])
    sbir = analytics.get("_sbir", [])
    edgar = analytics.get("_edgar", [])
    
    # Collect all companies that appear anywhere
    companies = defaultdict(lambda: {
        "federal_awards": [],
        "sbir_awards": [],
        "edgar_filings": [],
        "total_federal": 0,
        "total_sbir": 0,
        "federal_count": 0,
        "sbir_count": 0,
        "edgar_count": 0,
        "sources": set(),
        "agencies": set(),
        "rag_excerpts": [],
    })
    
    for a in federal:
        name = a.get("canonical_name", "")
        if not name or name == a.get("recipient", "").strip():
            # Skip unresolved entities for profiles — too noisy
            continue
        
        companies[name]["federal_awards"].append({
            "amount": a.get("award_amount", 0),
            "agency": a.get("awarding_sub_agency") or a.get("awarding_agency", ""),
            "description": (a.get("description") or "")[:150],
            "date": a.get("start_date", ""),
            "naics": a.get("naics_description", ""),
        })
        companies[name]["total_federal"] += a.get("award_amount", 0) or 0
        companies[name]["federal_count"] += 1
        companies[name]["sources"].add("USAspending")
        if a.get("awarding_agency"):
            companies[name]["agencies"].add(a["awarding_agency"])
    
    for a in sbir:
        name = a.get("canonical_name", "")
        if not name or name == a.get("firm", "").strip():
            continue
        
        companies[name]["sbir_awards"].append({
            "amount": a.get("award_amount", 0),
            "agency": a.get("agency", ""),
            "phase": a.get("phase", ""),
            "title": (a.get("award_title") or "")[:120],
            "abstract": (a.get("abstract") or "")[:300],
            "year": a.get("award_year"),
        })
        companies[name]["total_sbir"] += a.get("award_amount", 0) or 0
        companies[name]["sbir_count"] += 1
        companies[name]["sources"].add("SBIR")
    
    for f in edgar:
        name = f.get("canonical_name", "")
        if not name or name == f.get("company_name", "").strip():
            continue
        
        companies[name]["edgar_filings"].append({
            "form_type": f.get("form_type", ""),
            "filed_date": f.get("filed_date", ""),
            "matched_keyword": f.get("query_matched", ""),
        })
        companies[name]["edgar_count"] += 1
        companies[name]["sources"].add("EDGAR")
    
    # Add RAG excerpts for companies we have indexed
    if RAG_AVAILABLE:
        print("  Retrieving RAG excerpts for company profiles...")
        for name in list(companies.keys()):
            excerpts = _get_rag_for_company(name)
            if excerpts:
                companies[name]["rag_excerpts"] = excerpts
    
    # Format for JSON
    profiles = {}
    for name, data in companies.items():
        # Sort awards by amount
        data["federal_awards"].sort(key=lambda x: x.get("amount", 0) or 0, reverse=True)
        data["sbir_awards"].sort(key=lambda x: x.get("amount", 0) or 0, reverse=True)
        
        profiles[name] = {
            "entity": name,
            "total_federal": data["total_federal"],
            "total_sbir": data["total_sbir"],
            "total_combined": data["total_federal"] + data["total_sbir"],
            "federal_count": data["federal_count"],
            "sbir_count": data["sbir_count"],
            "edgar_count": data["edgar_count"],
            "sources": sorted(data["sources"]),
            "agencies": sorted(data["agencies"]),
            "federal_awards": data["federal_awards"][:10],
            "sbir_awards": data["sbir_awards"][:10],
            "edgar_filings": data["edgar_filings"][:5],
            "rag_excerpts": data["rag_excerpts"],
            "has_rag": len(data["rag_excerpts"]) > 0,
        }
    
    return profiles


def _get_rag_for_company(company: str) -> list:
    """Pull key RAG excerpts for a company profile."""
    if not RAG_AVAILABLE:
        return []
    
    excerpts = []
    
    # Query for different aspects of the company
    queries = [
        ("Business Overview", f"{company} business overview products services revenue"),
        ("Government Contracts", f"{company} government contracts defense military space"),
        ("Growth Strategy", f"{company} growth strategy acquisitions expansion"),
        ("Risk Factors", f"{company} risk factors competition regulatory"),
    ]
    
    for label, query in queries:
        try:
            results = query_filings(query, companies=[company], n_results=2)
            for r in results:
                if len(r.get("text", "")) > 100:
                    excerpts.append({
                        "label": label,
                        "section": r.get("section", ""),
                        "text": r["text"][:600],
                        "form_type": r.get("form_type", ""),
                    })
        except Exception:
            pass
    
    return excerpts[:6]


def _get_latest_briefing() -> str:
    if not os.path.exists(BRIEFING_OUTPUT_DIR):
        return "No briefing generated yet."
    
    files = sorted(
        [f for f in os.listdir(BRIEFING_OUTPUT_DIR) if f.endswith(".md")],
        reverse=True,
    )
    
    if not files:
        return "No briefing generated yet."
    
    with open(os.path.join(BRIEFING_OUTPUT_DIR, files[0])) as f:
        return f.read()


def _simplify_sectors(sectors: dict) -> list:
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
