"""
SBIR.gov Collector

Fetches Small Business Innovation Research (SBIR) and Small Business 
Technology Transfer (STTR) awards from the public SBIR.gov API.

These are the early-stage government bets on emerging tech companies.
A company winning multiple SBIR Phase II awards in space/defense is 
a strong signal of where government R&D money is flowing.

API docs: https://www.sbir.gov/api
"""

import requests
import time
import json
from datetime import datetime
from typing import Optional

from src.config import SBIR_AGENCIES, SBIR_KEYWORDS, default_lookback


BASE_URL = "https://api.www.sbir.gov/public/api"
ROWS_PER_PAGE = 100


def fetch_awards_by_agency(
    agency: str,
    year: Optional[int] = None,
    keyword: Optional[str] = None,
    max_pages: int = 10,
) -> list[dict]:
    """
    Fetch SBIR/STTR awards from a specific agency.
    
    Args:
        agency: Agency code (DOD, NASA, DHS, etc.)
        year: Award year filter
        keyword: Keyword to search in award titles/abstracts
        max_pages: Maximum pages to fetch (100 awards per page)
    
    Returns:
        List of award dictionaries
    """
    all_awards = []
    
    for page in range(max_pages):
        params = {
            "agency": agency,
            "rows": ROWS_PER_PAGE,
            "start": page * ROWS_PER_PAGE,
        }
        
        if year:
            params["year"] = year
        if keyword:
            params["keyword"] = keyword
            
        try:
            resp = requests.get(f"{BASE_URL}/awards", params=params, timeout=30)
            resp.raise_for_status()
            data = resp.json()
            
            # Handle both list response and empty response
            if isinstance(data, list):
                awards = data
            elif isinstance(data, dict):
                awards = data.get("results", data.get("awards", []))
            else:
                awards = []
            
            if not awards:
                break
                
            all_awards.extend(awards)
            print(f"  [{agency}] Page {page + 1}: {len(awards)} awards (total: {len(all_awards)})")
            
            # If we got fewer than a full page, we're done
            if len(awards) < ROWS_PER_PAGE:
                break
                
            time.sleep(0.5)  # Be respectful
            
        except requests.RequestException as e:
            print(f"  [{agency}] Error on page {page + 1}: {e}")
            break
    
    return all_awards


def fetch_awards_by_firm(firm_name: str, max_pages: int = 5) -> list[dict]:
    """
    Fetch all SBIR/STTR awards for a specific company.
    Useful for tracking a company's government R&D funding history.
    """
    all_awards = []
    
    for page in range(max_pages):
        params = {
            "firm": firm_name,
            "rows": ROWS_PER_PAGE,
            "start": page * ROWS_PER_PAGE,
        }
        
        try:
            resp = requests.get(f"{BASE_URL}/awards", params=params, timeout=30)
            resp.raise_for_status()
            data = resp.json()
            
            awards = data if isinstance(data, list) else data.get("results", [])
            
            if not awards:
                break
                
            all_awards.extend(awards)
            
            if len(awards) < ROWS_PER_PAGE:
                break
                
            time.sleep(0.5)
            
        except requests.RequestException as e:
            print(f"  [Firm: {firm_name}] Error: {e}")
            break
    
    return all_awards


def normalize_award(raw: dict) -> dict:
    """
    Normalize a raw SBIR API response into a clean record
    for storage. This is where messy government data meets
    your schema.
    """
    return {
        "source": "sbir",
        "firm": (raw.get("firm") or "").strip(),
        "award_title": (raw.get("award_title") or "").strip(),
        "agency": raw.get("agency", ""),
        "branch": raw.get("branch", ""),
        "phase": raw.get("phase", ""),
        "program": raw.get("program", ""),  # SBIR or STTR
        "award_year": raw.get("award_year"),
        "award_amount": _parse_amount(raw.get("award_amount")),
        "proposal_award_date": raw.get("proposal_award_date", ""),
        "contract_end_date": raw.get("contract_end_date", ""),
        "abstract": (raw.get("abstract") or "")[:2000],  # Truncate long abstracts
        "research_keywords": raw.get("research_area_keywords", ""),
        "city": raw.get("city", ""),
        "state": raw.get("state", ""),
        "num_employees": raw.get("number_employees"),
        "woman_owned": raw.get("women_owned", ""),
        "hubzone": raw.get("hubzone_owned", ""),
        "award_link": raw.get("award_link", ""),
        "fetched_at": datetime.now().isoformat(),
    }


def _parse_amount(val) -> Optional[float]:
    """Parse award amount from various formats."""
    if val is None:
        return None
    if isinstance(val, (int, float)):
        return float(val)
    try:
        return float(str(val).replace(",", "").replace("$", "").strip())
    except (ValueError, TypeError):
        return None


def collect_recent_space_defense_awards(year: Optional[int] = None) -> list[dict]:
    """
    Main collection function. Fetches recent SBIR awards 
    across DOD/NASA/DHS with space and defense keywords.
    
    This is what you'd run weekly.
    """
    if year is None:
        year = datetime.now().year
    
    all_awards = []
    
    for agency in SBIR_AGENCIES:
        print(f"\nFetching {agency} SBIR awards for {year}...")
        
        # First: broad fetch by agency + year
        awards = fetch_awards_by_agency(agency, year=year, max_pages=5)
        
        # Normalize all
        normalized = [normalize_award(a) for a in awards]
        all_awards.extend(normalized)
        
        time.sleep(1)
    
    # Also do keyword-specific searches for important topics
    for keyword in SBIR_KEYWORDS[:5]:  # Top 5 keywords to avoid rate limiting
        print(f"\nSearching SBIR keyword: '{keyword}'...")
        awards = fetch_awards_by_agency("DOD", keyword=keyword, year=year, max_pages=2)
        normalized = [normalize_award(a) for a in awards]
        
        # Deduplicate by award title + firm
        existing = {(a["award_title"], a["firm"]) for a in all_awards}
        new = [a for a in normalized if (a["award_title"], a["firm"]) not in existing]
        all_awards.extend(new)
        
        time.sleep(1)
    
    print(f"\n✓ Total SBIR awards collected: {len(all_awards)}")
    return all_awards


if __name__ == "__main__":
    # Quick test
    awards = collect_recent_space_defense_awards()
    
    # Print summary
    from collections import Counter
    agencies = Counter(a["agency"] for a in awards)
    phases = Counter(a["phase"] for a in awards)
    
    print("\nBy agency:", dict(agencies))
    print("By phase:", dict(phases))
    
    # Show top awards by amount
    funded = sorted(
        [a for a in awards if a["award_amount"]],
        key=lambda x: x["award_amount"],
        reverse=True
    )
    
    print("\nTop 10 awards by amount:")
    for a in funded[:10]:
        print(f"  ${a['award_amount']:>12,.0f}  {a['firm'][:30]:<30}  {a['award_title'][:50]}")
