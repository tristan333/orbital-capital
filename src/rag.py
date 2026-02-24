"""
Company Intelligence RAG (Level 6-7)

This is the system that makes your briefings genuinely intelligent.

HOW IT WORKS:
1. When a company gets flagged (cross-source signal, large award, new entrant),
   this module pulls their latest 10-K or 10-Q from EDGAR
2. The filing gets chunked into semantically meaningful sections
3. Each chunk gets embedded and stored in ChromaDB (local vector DB)
4. During briefing generation, relevant chunks are retrieved and 
   injected into Claude's context

THE RESULT:
Instead of "Kratos got a $338M contract," the briefing says:
"Kratos got a $338M Space Force contract. Their latest 10-K shows 
Space Force revenue grew 47% YoY and now represents 31% of total 
revenue. Management cited 'proliferated LEO architecture' as their 
top growth driver. This contract validates that thesis."

REQUIREMENTS:
  pip install chromadb edgartools

ChromaDB runs 100% locally on your Mac. No server, no cloud, no cost.
The default embedding model (all-MiniLM-L6-v2) also runs locally.
"""

import os
import re
import hashlib
import time
from datetime import datetime
from typing import Optional

# These get imported when needed — fail gracefully if not installed
try:
    import chromadb
    CHROMA_AVAILABLE = True
except ImportError:
    CHROMA_AVAILABLE = False

from src.config import ENTITY_MAP, resolve_entity, DATA_DIR


# ============================================================
# FILING DOWNLOADER
# ============================================================

# CIK lookup for tracked companies (add more as needed)
# Find CIKs at: https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany
COMPANY_CIKS = {
    "Rocket Lab": "1819994",
    "Planet Labs": "1836935",
    "Palantir": "1321655",
    "L3Harris": "202058",
    "Northrop Grumman": "1133421",
    "Lockheed Martin": "936468",
    "Boeing": "12927",
    "RTX (Raytheon)": "101829",
    "Kratos Defense": "1069258",
    "AeroVironment": "1368622",
    "Redwire": "1819796",
    "BlackSky": "1753706",
    "Spire Global": "1835567",
    "BWX Technologies": "1486957",
    "General Dynamics": "40533",
    "Leidos": "1336920",
    "BAE Systems": None,  # UK-listed, not on EDGAR
    "SAIC": "1571123",
    "Maxar": None,  # Acquired / delisted
}


def download_filing_text(company: str, form_type: str = "10-K") -> Optional[str]:
    """
    Download the latest filing for a company and return as text.
    Uses edgartools library (free, no API key needed).
    
    Falls back to direct EDGAR API if edgartools not available.
    """
    try:
        from edgar import Company as EdgarCompany
        
        cik = COMPANY_CIKS.get(company)
        if not cik:
            print(f"  No CIK for {company}, skipping filing download")
            return None
        
        edgar_co = EdgarCompany(cik)
        filings = edgar_co.get_filings(form=form_type)
        
        if not filings or len(filings) == 0:
            print(f"  No {form_type} filings found for {company}")
            return None
        
        latest = filings.latest()
        
        # Try markdown first (best for LLM processing)
        try:
            text = latest.markdown()
            if text and len(text) > 1000:
                print(f"  ✓ Downloaded {company} {form_type} ({len(text):,} chars)")
                return text
        except Exception:
            pass
        
        # Fall back to plain text
        try:
            text = latest.text()
            if text and len(text) > 1000:
                print(f"  ✓ Downloaded {company} {form_type} ({len(text):,} chars)")
                return text
        except Exception:
            pass
        
        print(f"  Could not extract text from {company} {form_type}")
        return None
        
    except ImportError:
        print("  edgartools not installed. Run: pip install edgartools")
        return _download_filing_fallback(company, form_type)
    except Exception as e:
        print(f"  Error downloading {company} {form_type}: {e}")
        return None


def _download_filing_fallback(company: str, form_type: str) -> Optional[str]:
    """
    Fallback: use SEC EDGAR API directly to get filing text.
    Less clean than edgartools but works without extra dependencies.
    """
    import requests
    
    cik = COMPANY_CIKS.get(company)
    if not cik:
        return None
    
    # Pad CIK to 10 digits
    cik_padded = cik.zfill(10)
    
    headers = {"User-Agent": "OrbitalCapital research@example.com"}
    
    try:
        # Get recent filings
        url = f"https://data.sec.gov/submissions/CIK{cik_padded}.json"
        resp = requests.get(url, headers=headers, timeout=30)
        resp.raise_for_status()
        data = resp.json()
        
        recent = data.get("filings", {}).get("recent", {})
        forms = recent.get("form", [])
        accessions = recent.get("accessionNumber", [])
        primary_docs = recent.get("primaryDocument", [])
        
        # Find latest matching form
        for i, form in enumerate(forms):
            if form == form_type:
                accession = accessions[i].replace("-", "")
                doc = primary_docs[i]
                filing_url = (
                    f"https://www.sec.gov/Archives/edgar/data/"
                    f"{cik}/{accession}/{doc}"
                )
                
                resp = requests.get(filing_url, headers=headers, timeout=60)
                resp.raise_for_status()
                
                # Strip HTML tags for plain text
                text = re.sub(r'<[^>]+>', ' ', resp.text)
                text = re.sub(r'\s+', ' ', text).strip()
                
                if len(text) > 1000:
                    print(f"  ✓ Downloaded {company} {form_type} via fallback ({len(text):,} chars)")
                    return text
                break
        
        return None
        
    except Exception as e:
        print(f"  Fallback download failed for {company}: {e}")
        return None


# ============================================================
# DOCUMENT CHUNKING
# ============================================================

def chunk_filing(text: str, chunk_size: int = 1500, overlap: int = 200) -> list[dict]:
    """
    Chunk a filing into semantically meaningful pieces.
    
    Strategy:
    1. First try to split on section headers (Item 1, Item 1A, etc.)
    2. Within sections, split on paragraph boundaries
    3. Fall back to character-based splitting with overlap
    
    Each chunk gets metadata for filtering during retrieval.
    """
    if not text:
        return []
    
    chunks = []
    
    # Try to identify 10-K sections
    section_patterns = [
        (r'(?i)(item\s*1[.\s]*business)', "Business Overview"),
        (r'(?i)(item\s*1a[.\s]*risk\s*factors)', "Risk Factors"),
        (r'(?i)(item\s*2[.\s]*properties)', "Properties"),
        (r'(?i)(item\s*7[.\s]*management.s\s*discussion)', "MD&A"),
        (r'(?i)(item\s*7a[.\s]*quantitative)', "Market Risk"),
        (r'(?i)(item\s*8[.\s]*financial\s*statements)', "Financial Statements"),
    ]
    
    # Find section boundaries
    section_starts = []
    for pattern, label in section_patterns:
        match = re.search(pattern, text)
        if match:
            section_starts.append((match.start(), label))
    
    section_starts.sort(key=lambda x: x[0])
    
    if section_starts:
        # Chunk by section
        for i, (start, label) in enumerate(section_starts):
            end = section_starts[i + 1][0] if i + 1 < len(section_starts) else len(text)
            section_text = text[start:end]
            
            # Sub-chunk long sections
            sub_chunks = _split_text(section_text, chunk_size, overlap)
            for j, chunk_text in enumerate(sub_chunks):
                chunks.append({
                    "text": chunk_text,
                    "section": label,
                    "chunk_index": j,
                    "char_start": start,
                })
    else:
        # No sections found — fall back to paragraph splitting
        sub_chunks = _split_text(text, chunk_size, overlap)
        for j, chunk_text in enumerate(sub_chunks):
            chunks.append({
                "text": chunk_text,
                "section": "general",
                "chunk_index": j,
                "char_start": j * (chunk_size - overlap),
            })
    
    return chunks


def _split_text(text: str, chunk_size: int, overlap: int) -> list[str]:
    """Split text into chunks, preferring paragraph boundaries."""
    if len(text) <= chunk_size:
        return [text.strip()] if text.strip() else []
    
    chunks = []
    start = 0
    
    while start < len(text):
        end = start + chunk_size
        
        if end < len(text):
            # Try to break at paragraph boundary
            newline_pos = text.rfind('\n\n', start + chunk_size // 2, end)
            if newline_pos > start:
                end = newline_pos
            else:
                # Try sentence boundary
                period_pos = text.rfind('. ', start + chunk_size // 2, end)
                if period_pos > start:
                    end = period_pos + 1
        
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        
        start = end - overlap if end < len(text) else len(text)
    
    return chunks


# ============================================================
# VECTOR STORE (ChromaDB)
# ============================================================

def get_chroma_client():
    """Get a persistent ChromaDB client. Data stored in data/chroma/."""
    if not CHROMA_AVAILABLE:
        raise ImportError(
            "chromadb not installed. Run: pip install chromadb"
        )
    
    chroma_dir = os.path.join(DATA_DIR, "chroma")
    os.makedirs(chroma_dir, exist_ok=True)
    
    return chromadb.PersistentClient(path=chroma_dir)


def get_filings_collection():
    """Get or create the filings collection in ChromaDB."""
    client = get_chroma_client()
    
    # Default embedding function uses all-MiniLM-L6-v2
    # Runs locally on your Mac, no API calls needed
    collection = client.get_or_create_collection(
        name="sec_filings",
        metadata={"description": "SEC 10-K and 10-Q filing chunks"}
    )
    
    return collection


def index_filing(
    company: str,
    filing_text: str,
    form_type: str = "10-K",
    filing_date: str = None,
) -> int:
    """
    Chunk a filing and store all chunks in ChromaDB.
    Returns number of chunks indexed.
    """
    if not CHROMA_AVAILABLE:
        print("  ChromaDB not available, skipping indexing")
        return 0
    
    collection = get_filings_collection()
    
    # Chunk the filing
    chunks = chunk_filing(filing_text)
    
    if not chunks:
        print(f"  No chunks generated for {company}")
        return 0
    
    # Prepare for ChromaDB
    ids = []
    documents = []
    metadatas = []
    
    for i, chunk in enumerate(chunks):
        # Create unique ID from company + form + chunk content
        chunk_hash = hashlib.md5(
            f"{company}:{form_type}:{i}:{chunk['text'][:200]}".encode()
        ).hexdigest()[:12]
        
        chunk_id = f"{company}_{form_type}_{chunk_hash}"
        
        ids.append(chunk_id)
        documents.append(chunk["text"])
        metadatas.append({
            "company": company,
            "form_type": form_type,
            "section": chunk["section"],
            "chunk_index": chunk["chunk_index"],
            "filing_date": filing_date or datetime.now().strftime("%Y-%m-%d"),
            "indexed_at": datetime.now().isoformat(),
        })
    
    # Upsert into ChromaDB (handles duplicates)
    collection.upsert(
        ids=ids,
        documents=documents,
        metadatas=metadatas,
    )
    
    print(f"  ✓ Indexed {len(chunks)} chunks for {company} {form_type}")
    return len(chunks)


def query_filings(
    query: str,
    companies: list[str] = None,
    n_results: int = 5,
) -> list[dict]:
    """
    Search indexed filings for relevant content.
    
    Args:
        query: Natural language query (e.g., "Space Force revenue growth")
        companies: Optional filter to specific companies
        n_results: Number of results to return
    
    Returns:
        List of relevant chunks with metadata
    """
    if not CHROMA_AVAILABLE:
        return []
    
    collection = get_filings_collection()
    
    # Build where filter for company names
    where_filter = None
    if companies:
        if len(companies) == 1:
            where_filter = {"company": companies[0]}
        else:
            where_filter = {"company": {"$in": companies}}
    
    try:
        results = collection.query(
            query_texts=[query],
            n_results=n_results,
            where=where_filter,
        )
        
        # Format results
        formatted = []
        for i in range(len(results["ids"][0])):
            formatted.append({
                "text": results["documents"][0][i],
                "company": results["metadatas"][0][i]["company"],
                "section": results["metadatas"][0][i]["section"],
                "form_type": results["metadatas"][0][i]["form_type"],
                "distance": results["distances"][0][i] if results.get("distances") else None,
            })
        
        return formatted
        
    except Exception as e:
        print(f"  ChromaDB query error: {e}")
        return []


# ============================================================
# HIGH-LEVEL FUNCTIONS (used by briefing generator)
# ============================================================

def ingest_company_filings(companies: list[str], form_types: list[str] = None):
    """
    Download and index filings for a list of companies.
    Call this periodically (e.g., quarterly when new 10-Ks come out).
    """
    if form_types is None:
        form_types = ["10-K"]
    
    total_chunks = 0
    
    for company in companies:
        for form_type in form_types:
            print(f"\nProcessing {company} {form_type}...")
            
            text = download_filing_text(company, form_type)
            if text:
                chunks = index_filing(company, text, form_type)
                total_chunks += chunks
            
            time.sleep(1)  # Be nice to EDGAR
    
    print(f"\n✓ Total chunks indexed: {total_chunks}")
    return total_chunks


def get_company_context(
    company: str,
    contract_description: str = "",
    n_results: int = 5,
) -> str:
    """
    Get relevant filing context for a company, given what we know
    about their recent activity. This is what gets injected into
    the briefing prompt.
    
    Example:
        context = get_company_context(
            "Kratos Defense", 
            "COSMIC AES SBIR III space electronic warfare"
        )
        # Returns chunks about Kratos's space/EW business from their 10-K
    """
    if not CHROMA_AVAILABLE:
        return ""
    
    # Build a query that combines company name with activity context
    query = f"{company} {contract_description}".strip()
    
    results = query_filings(query, companies=[company], n_results=n_results)
    
    if not results:
        # Try without company filter in case name doesn't match exactly
        results = query_filings(query, n_results=3)
    
    if not results:
        return ""
    
    # Format for inclusion in briefing prompt
    lines = [f"### Filing Intelligence: {company}"]
    for r in results:
        lines.append(f"[{r['section']}] {r['text'][:500]}")
    
    return "\n\n".join(lines)


def get_rag_stats() -> dict:
    """Get stats about what's in the vector store."""
    if not CHROMA_AVAILABLE:
        return {"status": "ChromaDB not installed"}
    
    try:
        collection = get_filings_collection()
        count = collection.count()
        
        # Get unique companies
        if count > 0:
            sample = collection.get(limit=min(count, 1000))
            companies = set(m["company"] for m in sample["metadatas"])
        else:
            companies = set()
        
        return {
            "total_chunks": count,
            "companies_indexed": len(companies),
            "company_list": sorted(companies),
        }
    except Exception as e:
        return {"error": str(e)}


if __name__ == "__main__":
    """
    Quick test — run this to ingest filings for key companies.
    
    Usage:
        python -m src.rag
    """
    print("=" * 60)
    print("ORBITAL CAPITAL — RAG Filing Ingestion")
    print("=" * 60)
    
    # Start with companies that showed up in your latest briefing
    priority_companies = [
        "Kratos Defense",
        "Rocket Lab",
        "Palantir",
        "Lockheed Martin",
        "Boeing",
        "Northrop Grumman",
        "L3Harris",
        "Leidos",
        "AeroVironment",
        "Redwire",
    ]
    
    ingest_company_filings(priority_companies, form_types=["10-K"])
    
    # Show what we indexed
    stats = get_rag_stats()
    print(f"\nVector store stats:")
    print(f"  Total chunks: {stats.get('total_chunks', 0)}")
    print(f"  Companies: {stats.get('company_list', [])}")
    
    # Test a query
    print("\n--- Test Query: 'Space Force revenue growth' ---")
    results = query_filings("Space Force revenue growth", n_results=3)
    for r in results:
        print(f"\n[{r['company']} / {r['section']}]")
        print(f"  {r['text'][:200]}...")
