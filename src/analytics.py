"""
Analytics Engine (Level 4-5)

This is the brain between raw data and the briefing.

Instead of dumping records into Claude and asking it to summarize,
we compute the analytics ourselves — funding velocity, sector shifts,
cross-source signals — and then Claude interprets the TRENDS.

This distinction matters: Claude is bad at counting and math but 
excellent at interpreting patterns. So we do the math, it does the 
interpretation.
"""

from collections import Counter, defaultdict
from datetime import datetime, timedelta
from typing import Optional

from src.config import resolve_entity, is_known_entity, is_edgar_relevant
from src.storage import (
    get_recent_sbir_awards,
    get_recent_federal_awards,
    get_recent_edgar_filings,
    get_connection,
)


def compute_analytics(days: int = 30) -> dict:
    """
    Compute all analytics for the briefing period.
    Returns a structured dict that gets passed to Claude
    alongside the raw data.
    """
    sbir = get_recent_sbir_awards(days=days)
    federal = get_recent_federal_awards(days=days)
    edgar = get_recent_edgar_filings(days=days)
    
    # Apply entity resolution to all records
    for a in sbir:
        a["canonical_name"] = resolve_entity(a.get("firm", ""))
    for a in federal:
        a["canonical_name"] = resolve_entity(a.get("recipient", ""))
    
    # Filter EDGAR for relevance
    edgar = [f for f in edgar if is_edgar_relevant(f.get("company_name", ""))]
    for f in edgar:
        f["canonical_name"] = resolve_entity(f.get("company_name", ""))
    
    return {
        "period_days": days,
        "totals": _compute_totals(sbir, federal, edgar),
        "top_recipients": _top_recipients(federal),
        "agency_breakdown": _agency_breakdown(federal),
        "cross_source_signals": _cross_source_signals(sbir, federal, edgar),
        "sector_concentration": _sector_concentration(federal),
        "new_entrants": _new_entrants(federal, sbir),
        "edgar_relevant": _edgar_summary(edgar),
        # Pass filtered data through for the briefing context
        "_sbir": sbir,
        "_federal": federal,
        "_edgar": edgar,
    }


def _compute_totals(sbir, federal, edgar) -> dict:
    """High-level numbers."""
    return {
        "sbir_count": len(sbir),
        "sbir_total_funding": sum(a["award_amount"] or 0 for a in sbir),
        "federal_count": len(federal),
        "federal_total_funding": sum(a["award_amount"] or 0 for a in federal),
        "edgar_count": len(edgar),
        "avg_federal_award": (
            sum(a["award_amount"] or 0 for a in federal) / len(federal)
            if federal else 0
        ),
    }


def _top_recipients(federal) -> list[dict]:
    """
    Top companies by total federal funding, with entity resolution.
    This is where you see that "THE BOEING COMPANY" and "Boeing" 
    are counted together.
    """
    funding_by_entity = defaultdict(lambda: {"total": 0, "count": 0, "awards": []})
    
    for a in federal:
        name = a["canonical_name"]
        amt = a["award_amount"] or 0
        funding_by_entity[name]["total"] += amt
        funding_by_entity[name]["count"] += 1
        funding_by_entity[name]["awards"].append({
            "amount": amt,
            "description": (a.get("description") or "")[:100],
            "agency": a.get("awarding_sub_agency", ""),
        })
    
    # Sort by total funding
    ranked = sorted(
        funding_by_entity.items(),
        key=lambda x: x[1]["total"],
        reverse=True,
    )
    
    return [
        {
            "entity": name,
            "total_funding": data["total"],
            "award_count": data["count"],
            "top_awards": sorted(
                data["awards"], key=lambda x: x["amount"], reverse=True
            )[:3],
        }
        for name, data in ranked[:20]
    ]


def _agency_breakdown(federal) -> list[dict]:
    """Which agencies are spending the most."""
    by_agency = defaultdict(lambda: {"total": 0, "count": 0})
    
    for a in federal:
        agency = a.get("awarding_agency", "Unknown")
        by_agency[agency]["total"] += a["award_amount"] or 0
        by_agency[agency]["count"] += 1
    
    ranked = sorted(by_agency.items(), key=lambda x: x[1]["total"], reverse=True)
    
    return [
        {"agency": name, "total_funding": data["total"], "award_count": data["count"]}
        for name, data in ranked[:10]
    ]


def _cross_source_signals(sbir, federal, edgar) -> list[dict]:
    """
    THIS IS THE MOST VALUABLE ANALYTICS FUNCTION.
    
    Find companies that appear across multiple data sources.
    A company showing up in SBIR + federal contracts + EDGAR filings
    simultaneously is a strong signal worth investigating.
    """
    # Collect all canonical names by source
    sbir_entities = set(a["canonical_name"] for a in sbir if is_known_entity(a.get("firm", "")))
    federal_entities = set(a["canonical_name"] for a in federal if is_known_entity(a.get("recipient", "")))
    edgar_entities = set(f["canonical_name"] for f in edgar if is_known_entity(f.get("company_name", "")))
    
    # Find entities in multiple sources
    all_entities = sbir_entities | federal_entities | edgar_entities
    
    signals = []
    for entity in all_entities:
        sources = []
        details = {}
        
        if entity in sbir_entities:
            sources.append("SBIR")
            entity_sbir = [a for a in sbir if a["canonical_name"] == entity]
            details["sbir_awards"] = len(entity_sbir)
            details["sbir_total"] = sum(a["award_amount"] or 0 for a in entity_sbir)
        
        if entity in federal_entities:
            sources.append("USAspending")
            entity_fed = [a for a in federal if a["canonical_name"] == entity]
            details["federal_awards"] = len(entity_fed)
            details["federal_total"] = sum(a["award_amount"] or 0 for a in entity_fed)
        
        if entity in edgar_entities:
            sources.append("EDGAR")
            entity_edgar = [f for f in edgar if f["canonical_name"] == entity]
            details["edgar_filings"] = len(entity_edgar)
            details["filing_types"] = list(set(f.get("form_type", "") for f in entity_edgar))
        
        if len(sources) >= 2:
            signals.append({
                "entity": entity,
                "source_count": len(sources),
                "sources": sources,
                "details": details,
            })
    
    # Sort by number of sources (3 > 2), then by total funding
    signals.sort(
        key=lambda x: (
            x["source_count"],
            x["details"].get("federal_total", 0) + x["details"].get("sbir_total", 0),
        ),
        reverse=True,
    )
    
    return signals


def _sector_concentration(federal) -> dict:
    """
    Analyze funding concentration by NAICS sector.
    Shows where money is flowing at the industry level.
    """
    by_naics = defaultdict(lambda: {"total": 0, "count": 0, "top_recipients": []})
    
    for a in federal:
        naics = a.get("naics_description") or a.get("naics_code") or "Unknown"
        by_naics[naics]["total"] += a["award_amount"] or 0
        by_naics[naics]["count"] += 1
        by_naics[naics]["top_recipients"].append(a["canonical_name"])
    
    # Get top sectors and their dominant companies
    ranked = sorted(by_naics.items(), key=lambda x: x[1]["total"], reverse=True)
    
    result = {}
    for naics, data in ranked[:10]:
        recipient_counts = Counter(data["top_recipients"])
        result[naics] = {
            "total_funding": data["total"],
            "award_count": data["count"],
            "top_companies": [
                {"name": name, "awards": count}
                for name, count in recipient_counts.most_common(5)
            ],
        }
    
    return result


def _new_entrants(federal, sbir) -> list[dict]:
    """
    Find companies receiving awards that are NOT in our tracked list.
    These are potential additions to the watchlist — companies we
    didn't know about that are getting government money.
    """
    new_companies = []
    seen = set()
    
    for a in federal:
        name = a.get("recipient", "").strip()
        canonical = a["canonical_name"]
        
        # If resolve_entity returned the original name, we don't know this company
        if canonical == name and name and name not in seen:
            seen.add(name)
            new_companies.append({
                "name": name,
                "award_amount": a["award_amount"] or 0,
                "agency": a.get("awarding_sub_agency", ""),
                "description": (a.get("description") or "")[:100],
            })
    
    # Sort by award amount — bigger unknown companies are more interesting
    new_companies.sort(key=lambda x: x["award_amount"], reverse=True)
    
    return new_companies[:15]


def _edgar_summary(edgar) -> list[dict]:
    """Summarize filtered EDGAR filings."""
    return [
        {
            "company": f.get("canonical_name", f.get("company_name", "")),
            "form_type": f.get("form_type", ""),
            "filed_date": f.get("filed_date", ""),
            "matched_keyword": f.get("query_matched", ""),
        }
        for f in edgar[:20]
    ]


def format_analytics_for_briefing(analytics: dict) -> str:
    """
    Format computed analytics into a text block that gets
    passed to Claude alongside raw data. This is what transforms
    the briefing from "summary" to "intelligence."
    """
    lines = []
    
    totals = analytics["totals"]
    lines.append("## COMPUTED ANALYTICS (pre-calculated, use these numbers)")
    lines.append("")
    lines.append(f"Total federal contracts: {totals['federal_count']} "
                 f"(${totals['federal_total_funding']:,.0f})")
    lines.append(f"Total SBIR awards: {totals['sbir_count']} "
                 f"(${totals['sbir_total_funding']:,.0f})")
    lines.append(f"EDGAR filings (filtered): {totals['edgar_count']}")
    lines.append(f"Average federal award size: ${totals['avg_federal_award']:,.0f}")
    lines.append("")
    
    # Top recipients (entity-resolved)
    lines.append("### Top Recipients (entity-resolved — duplicates merged)")
    for r in analytics["top_recipients"][:10]:
        lines.append(f"- {r['entity']}: ${r['total_funding']:,.0f} "
                     f"across {r['award_count']} awards")
        for award in r["top_awards"][:2]:
            lines.append(f"    └ ${award['amount']:,.0f} — {award['description']}")
    lines.append("")
    
    # Cross-source signals
    signals = analytics["cross_source_signals"]
    if signals:
        lines.append("### CROSS-SOURCE SIGNALS (companies appearing in 2+ data sources)")
        lines.append("These are high-confidence signals — same entity showing activity "
                     "across multiple government data systems simultaneously.")
        for s in signals:
            detail_parts = []
            if "federal_total" in s["details"]:
                detail_parts.append(f"${s['details']['federal_total']:,.0f} in contracts")
            if "sbir_total" in s["details"]:
                detail_parts.append(f"${s['details']['sbir_total']:,.0f} in SBIR")
            if "edgar_filings" in s["details"]:
                detail_parts.append(f"{s['details']['edgar_filings']} SEC filings")
            
            lines.append(f"- **{s['entity']}** [{', '.join(s['sources'])}]: "
                        f"{'; '.join(detail_parts)}")
        lines.append("")
    
    # Agency breakdown
    lines.append("### Spending by Agency")
    for a in analytics["agency_breakdown"][:5]:
        lines.append(f"- {a['agency']}: ${a['total_funding']:,.0f} ({a['award_count']} awards)")
    lines.append("")
    
    # New entrants
    new = analytics["new_entrants"]
    if new:
        lines.append("### Unknown Companies Receiving Awards (potential watchlist additions)")
        for n in new[:10]:
            lines.append(f"- {n['name']}: ${n['award_amount']:,.0f} ({n['agency']})")
            lines.append(f"    {n['description']}")
        lines.append("")
    
    # Filtered EDGAR
    edgar = analytics["edgar_relevant"]
    if edgar:
        lines.append("### Relevant SEC Filings (false positives removed)")
        for f in edgar:
            lines.append(f"- {f['company']} — {f['form_type']} "
                        f"(filed {f['filed_date']}, matched: '{f['matched_keyword']}')")
    
    return "\n".join(lines)


if __name__ == "__main__":
    """Quick test — run this to see analytics output."""
    analytics = compute_analytics(days=30)
    print(format_analytics_for_briefing(analytics))
    
    print("\n\n=== CROSS SOURCE SIGNALS ===")
    for s in analytics["cross_source_signals"]:
        print(f"  {s['entity']}: {s['sources']} — {s['details']}")
