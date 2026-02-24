"""
USAspending.gov Collector

Fetches federal contract awards from the USAspending API v2.
This is where the real money shows up — not $150K SBIR grants,
but $50M+ production contracts and multi-year IDVs.

When SpaceX gets a $1.8B National Security Space Launch contract,
it shows up here. When Anduril wins a counter-drone program,
it shows up here.

API docs: https://api.usaspending.gov/
"""

import requests
import time
import json
from datetime import datetime, timedelta
from typing import Optional

from src.config import (
    ALL_TRACKED_COMPANIES,
    NAICS_CODES,
    default_lookback,
)


BASE_URL = "https://api.usaspending.gov/api/v2"


def search_awards_by_keyword(
    keywords: list[str],
    start_date: str = None,
    end_date: str = None,
    award_types: list[str] = None,
    limit: int = 50,
    page: int = 1,
) -> dict:
    """
    Search federal awards by keyword using the advanced search endpoint.
    
    Args:
        keywords: List of search terms
        start_date: YYYY-MM-DD format
        end_date: YYYY-MM-DD format  
        award_types: Contract type codes (A=BPA, B=Purchase Order, 
                     C=Delivery Order, D=Definitive Contract)
        limit: Results per page (max 100)
        page: Page number
    """
    if start_date is None:
        start_date = default_lookback()
    if end_date is None:
        end_date = datetime.now().strftime("%Y-%m-%d")
    if award_types is None:
        award_types = ["A", "B", "C", "D"]  # All contract types
    
    payload = {
        "filters": {
            "keywords": keywords,
            "award_type_codes": award_types,
            "time_period": [
                {
                    "start_date": start_date,
                    "end_date": end_date,
                }
            ],
        },
        "fields": [
            "Award ID",
            "Recipient Name",
            "Start Date",
            "End Date",
            "Award Amount",
            "Total Outlays",
            "Description",
            "Awarding Agency",
            "Awarding Sub Agency",
            "Contract Award Type",
            "NAICS Code",
            "NAICS Description",
        ],
        "page": page,
        "limit": limit,
        "sort": "Award Amount",
        "order": "desc",
    }
    
    try:
        resp = requests.post(
            f"{BASE_URL}/search/spending_by_award/",
            json=payload,
            timeout=60,
        )
        resp.raise_for_status()
        return resp.json()
    except requests.RequestException as e:
        print(f"  USAspending search error: {e}")
        return {"results": [], "page_metadata": {"hasNext": False}}


def search_awards_by_naics(
    naics_codes: list[str],
    start_date: str = None,
    end_date: str = None,
    limit: int = 50,
) -> dict:
    """
    Search by NAICS industry codes. This catches awards
    that keyword search might miss.
    """
    if start_date is None:
        start_date = default_lookback()
    if end_date is None:
        end_date = datetime.now().strftime("%Y-%m-%d")
    
    payload = {
        "filters": {
            "naics_codes": {"require": naics_codes},
            "award_type_codes": ["A", "B", "C", "D"],
            "time_period": [
                {
                    "start_date": start_date,
                    "end_date": end_date,
                }
            ],
        },
        "fields": [
            "Award ID",
            "Recipient Name",
            "Start Date",
            "End Date",
            "Award Amount",
            "Description",
            "Awarding Agency",
            "Awarding Sub Agency",
            "Contract Award Type",
            "NAICS Code",
            "NAICS Description",
        ],
        "page": 1,
        "limit": limit,
        "sort": "Award Amount",
        "order": "desc",
    }
    
    try:
        resp = requests.post(
            f"{BASE_URL}/search/spending_by_award/",
            json=payload,
            timeout=60,
        )
        resp.raise_for_status()
        return resp.json()
    except requests.RequestException as e:
        print(f"  USAspending NAICS search error: {e}")
        return {"results": [], "page_metadata": {"hasNext": False}}


def normalize_award(raw: dict) -> dict:
    """Normalize USAspending response into storage format."""
    return {
        "source": "usaspending",
        "award_id": raw.get("Award ID", ""),
        "recipient": (raw.get("Recipient Name") or "").strip(),
        "start_date": raw.get("Start Date", ""),
        "end_date": raw.get("End Date", ""),
        "award_amount": _parse_amount(raw.get("Award Amount")),
        "total_outlays": _parse_amount(raw.get("Total Outlays")),
        "description": (raw.get("Description") or "")[:1000],
        "awarding_agency": raw.get("Awarding Agency", ""),
        "awarding_sub_agency": raw.get("Awarding Sub Agency", ""),
        "contract_type": raw.get("Contract Award Type", ""),
        "naics_code": raw.get("NAICS Code", ""),
        "naics_description": raw.get("NAICS Description", ""),
        "fetched_at": datetime.now().isoformat(),
    }


def _parse_amount(val) -> Optional[float]:
    if val is None:
        return None
    if isinstance(val, (int, float)):
        return float(val)
    try:
        return float(str(val).replace(",", "").replace("$", ""))
    except (ValueError, TypeError):
        return None


def collect_tracked_company_awards(
    start_date: str = None,
    end_date: str = None,
) -> list[dict]:
    """
    Search for recent awards to all tracked companies.
    This is the main collection function.
    """
    all_awards = []
    seen_ids = set()
    
    # Search by company name in batches
    # USAspending accepts multiple keywords, searches across all fields
    batch_size = 5
    companies = ALL_TRACKED_COMPANIES
    
    for i in range(0, len(companies), batch_size):
        batch = companies[i:i + batch_size]
        print(f"\nSearching USAspending for: {', '.join(batch[:3])}...")
        
        result = search_awards_by_keyword(
            keywords=batch,
            start_date=start_date,
            end_date=end_date,
            limit=50,
        )
        
        for raw in result.get("results", []):
            normalized = normalize_award(raw)
            if normalized["award_id"] not in seen_ids:
                seen_ids.add(normalized["award_id"])
                all_awards.append(normalized)
        
        print(f"  Found {len(result.get('results', []))} awards")
        time.sleep(1)  # Rate limit courtesy
    
    # Also search by space/defense NAICS codes
    print("\nSearching by NAICS codes (space/defense manufacturing)...")
    naics_result = search_awards_by_naics(
        NAICS_CODES,
        start_date=start_date,
        end_date=end_date,
        limit=100,
    )
    
    for raw in naics_result.get("results", []):
        normalized = normalize_award(raw)
        if normalized["award_id"] not in seen_ids:
            seen_ids.add(normalized["award_id"])
            all_awards.append(normalized)
    
    print(f"  NAICS search found {len(naics_result.get('results', []))} awards")
    
    # Also search specific high-signal keywords
    high_signal_keywords = [
        ["satellite launch", "space launch"],
        ["hypersonic", "missile defense"],
        ["autonomous drone", "counter-UAS"],
        ["space situational awareness"],
        ["Starlink", "Kuiper", "constellation"],
    ]
    
    for kw_batch in high_signal_keywords:
        print(f"\nKeyword search: {kw_batch}")
        result = search_awards_by_keyword(
            keywords=kw_batch,
            start_date=start_date,
            end_date=end_date,
            limit=25,
        )
        
        for raw in result.get("results", []):
            normalized = normalize_award(raw)
            if normalized["award_id"] not in seen_ids:
                seen_ids.add(normalized["award_id"])
                all_awards.append(normalized)
        
        time.sleep(1)
    
    print(f"\n✓ Total USAspending awards collected: {len(all_awards)}")
    return all_awards


if __name__ == "__main__":
    # Quick test: search last 90 days
    start = (datetime.now() - timedelta(days=90)).strftime("%Y-%m-%d")
    awards = collect_tracked_company_awards(start_date=start)
    
    # Summary
    funded = sorted(
        [a for a in awards if a["award_amount"]],
        key=lambda x: x["award_amount"],
        reverse=True,
    )
    
    print("\nTop 15 awards by amount:")
    for a in funded[:15]:
        amt = a["award_amount"]
        print(f"  ${amt:>15,.0f}  {a['recipient'][:35]:<35}  {a['description'][:50]}")
    
    # Agency breakdown
    from collections import Counter
    agencies = Counter(a["awarding_agency"] for a in awards)
    print("\nBy awarding agency:")
    for agency, count in agencies.most_common(10):
        print(f"  {count:>4}  {agency}")
