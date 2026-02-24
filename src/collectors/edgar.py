"""
SEC EDGAR Collector

Searches SEC EDGAR full-text search (EFTS) for public company filings
that mention space/defense programs, contractors, or technologies.

This catches things the other sources miss:
- A defense prime mentioning a new subcontractor in a 10-K
- A SPAC merger filing for a space startup
- Quarterly earnings mentioning government contract wins
- Risk factors mentioning geopolitical exposure

EDGAR full-text search: https://efts.sec.gov/LATEST/search-index?q=...
"""

import requests
import time
import json
from datetime import datetime, timedelta
from typing import Optional

from src.config import EDGAR_KEYWORDS, ALL_TRACKED_COMPANIES, is_edgar_relevant


EFTS_BASE = "https://efts.sec.gov/LATEST/search-index"
EDGAR_SEARCH_BASE = "https://efts.sec.gov/LATEST/search-index"
EDGAR_FULLTEXT_BASE = "https://efts.sec.gov/LATEST/search-index"

# EDGAR requires a User-Agent header with contact info
HEADERS = {
    "User-Agent": "OrbitalCapitalIntelligence research@example.com",
    "Accept": "application/json",
}


def search_filings(
    query: str,
    date_from: str = None,
    date_to: str = None,
    forms: list[str] = None,
    limit: int = 20,
) -> list[dict]:
    """
    Search EDGAR full-text search for filings matching a query.
    
    Args:
        query: Search terms (supports quotes for exact match)
        date_from: YYYY-MM-DD
        date_to: YYYY-MM-DD
        forms: Filing types to filter (10-K, 10-Q, 8-K, S-1, etc.)
        limit: Max results
    
    Returns:
        List of filing metadata dicts
    """
    if date_from is None:
        date_from = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
    if date_to is None:
        date_to = datetime.now().strftime("%Y-%m-%d")
    
    params = {
        "q": query,
        "dateRange": "custom",
        "startdt": date_from,
        "enddt": date_to,
    }
    
    if forms:
        params["forms"] = ",".join(forms)
    
    # Use the EDGAR full-text search API
    url = "https://efts.sec.gov/LATEST/search-index"
    
    try:
        resp = requests.get(url, params=params, headers=HEADERS, timeout=30)
        resp.raise_for_status()
        data = resp.json()
        
        hits = data.get("hits", {}).get("hits", [])
        results = []
        
        for hit in hits[:limit]:
            source = hit.get("_source", {})
            results.append({
                "source": "edgar",
                "filing_type": source.get("file_type", ""),
                "company_name": source.get("display_names", [""])[0] if source.get("display_names") else "",
                "cik": source.get("entity_id", ""),
                "filed_date": source.get("file_date", ""),
                "description": source.get("display_description", "")[:500],
                "file_url": source.get("file_url", ""),
                "form_type": source.get("form_type", ""),
                "period_of_report": source.get("period_of_report", ""),
                "query_matched": query,
                "fetched_at": datetime.now().isoformat(),
            })
        
        return results
        
    except requests.RequestException as e:
        print(f"  EDGAR search error for '{query}': {e}")
        # Try the alternative EDGAR search endpoint
        return _search_edgar_alternative(query, date_from, date_to, forms, limit)


def _search_edgar_alternative(
    query: str,
    date_from: str,
    date_to: str,
    forms: list[str] = None,
    limit: int = 20,
) -> list[dict]:
    """
    Fallback: use the standard EDGAR full-text search endpoint.
    """
    params = {
        "q": query,
        "dateRange": "custom",
        "startdt": date_from,
        "enddt": date_to,
    }
    
    if forms:
        params["forms"] = ",".join(forms)
    
    url = "https://efts.sec.gov/LATEST/search-index"
    
    try:
        resp = requests.get(url, params=params, headers=HEADERS, timeout=30)
        resp.raise_for_status()
        data = resp.json()
        
        results = []
        for filing in data.get("hits", {}).get("hits", [])[:limit]:
            src = filing.get("_source", {})
            results.append({
                "source": "edgar",
                "filing_type": src.get("form_type", ""),
                "company_name": src.get("entity_name", ""),
                "cik": src.get("entity_id", ""),
                "filed_date": src.get("file_date", ""),
                "description": str(src.get("file_description", ""))[:500],
                "file_url": f"https://www.sec.gov/Archives/{src.get('file_url', '')}",
                "form_type": src.get("form_type", ""),
                "period_of_report": src.get("period_of_report", ""),
                "query_matched": query,
                "fetched_at": datetime.now().isoformat(),
            })
        
        return results
        
    except Exception as e:
        print(f"  EDGAR alternative search also failed: {e}")
        return []


def collect_space_defense_filings(
    lookback_days: int = 30,
) -> list[dict]:
    """
    Main collection function. Searches EDGAR for filings
    mentioning space/defense topics and tracked companies.
    """
    all_filings = []
    seen = set()
    
    date_from = (datetime.now() - timedelta(days=lookback_days)).strftime("%Y-%m-%d")
    date_to = datetime.now().strftime("%Y-%m-%d")
    
    # Search by topic keywords
    for keyword in EDGAR_KEYWORDS:
        print(f"  EDGAR search: '{keyword}'")
        filings = search_filings(
            query=f'"{keyword}"',
            date_from=date_from,
            date_to=date_to,
            forms=["10-K", "10-Q", "8-K", "S-1", "DEF 14A"],
            limit=10,
        )
        
        for f in filings:
            key = (f["company_name"], f["filed_date"], f["form_type"])
            if key not in seen:
                seen.add(key)
                all_filings.append(f)
        
        time.sleep(0.5)  # EDGAR rate limit: 10 req/sec
    
    # Search for tracked company filings
    # Only search public companies (defense primes, public space cos)
    public_companies = [
        "SpaceX",  # Won't have SEC filings but worth checking mentions
        "Rocket Lab",
        "Planet Labs",
        "Palantir",
        "L3Harris",
        "Northrop Grumman",
        "Lockheed Martin",
        "Raytheon",
        "Boeing",
        "Maxar",
        "BlackSky",
        "Redwire",
        "Spire Global",
        "AeroVironment",
        "Kratos Defense",
    ]
    
    for company in public_companies:
        print(f"  EDGAR company search: '{company}'")
        filings = search_filings(
            query=company,
            date_from=date_from,
            date_to=date_to,
            forms=["10-K", "10-Q", "8-K"],
            limit=5,
        )
        
        for f in filings:
            key = (f["company_name"], f["filed_date"], f["form_type"])
            if key not in seen:
                seen.add(key)
                all_filings.append(f)
        
        time.sleep(0.5)
    
    # Filter out known false positives
    before_filter = len(all_filings)
    all_filings = [f for f in all_filings if is_edgar_relevant(f.get("company_name", ""))]
    filtered_count = before_filter - len(all_filings)
    
    if filtered_count:
        print(f"  Filtered out {filtered_count} irrelevant filings")
    
    print(f"\n✓ Total EDGAR filings collected: {len(all_filings)} "
          f"({before_filter} before filtering)")
    return all_filings


if __name__ == "__main__":
    filings = collect_space_defense_filings(lookback_days=60)
    
    print("\nRecent filings found:")
    for f in filings[:20]:
        print(f"  {f['filed_date']}  {f['form_type']:<8}  {f['company_name'][:30]:<30}  [{f['query_matched']}]")
