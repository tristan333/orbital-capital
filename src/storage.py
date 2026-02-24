"""
Storage Layer

SQLite-based storage for all collected data. SQLite is perfect here:
- Zero infrastructure (it's just a file on your Mac)
- Handles the volume we're dealing with easily
- Full SQL query capability for analysis
- Portable — the whole database is one file you can back up

The schema is designed around three source tables that feed into
a unified view for the briefing generator.
"""

import sqlite3
import json
import os
from datetime import datetime
from typing import Optional

from src.config import DB_PATH, DATA_DIR


def get_connection() -> sqlite3.Connection:
    """Get a database connection, creating the DB if needed."""
    os.makedirs(DATA_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db():
    """Create all tables if they don't exist."""
    conn = get_connection()
    
    conn.executescript("""
        -- SBIR/STTR Awards
        CREATE TABLE IF NOT EXISTS sbir_awards (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            firm TEXT,
            award_title TEXT,
            agency TEXT,
            branch TEXT,
            phase TEXT,
            program TEXT,
            award_year INTEGER,
            award_amount REAL,
            proposal_award_date TEXT,
            contract_end_date TEXT,
            abstract TEXT,
            research_keywords TEXT,
            city TEXT,
            state TEXT,
            num_employees INTEGER,
            woman_owned TEXT,
            hubzone TEXT,
            award_link TEXT,
            fetched_at TEXT,
            UNIQUE(firm, award_title, agency, award_year)
        );
        
        -- Federal Contract Awards (USAspending)
        CREATE TABLE IF NOT EXISTS federal_awards (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            award_id TEXT UNIQUE,
            recipient TEXT,
            start_date TEXT,
            end_date TEXT,
            award_amount REAL,
            total_outlays REAL,
            description TEXT,
            awarding_agency TEXT,
            awarding_sub_agency TEXT,
            contract_type TEXT,
            naics_code TEXT,
            naics_description TEXT,
            fetched_at TEXT
        );
        
        -- SEC EDGAR Filings
        CREATE TABLE IF NOT EXISTS edgar_filings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            filing_type TEXT,
            company_name TEXT,
            cik TEXT,
            filed_date TEXT,
            description TEXT,
            file_url TEXT,
            form_type TEXT,
            period_of_report TEXT,
            query_matched TEXT,
            fetched_at TEXT,
            UNIQUE(company_name, filed_date, form_type)
        );
        
        -- Collection run log
        CREATE TABLE IF NOT EXISTS collection_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_date TEXT,
            sbir_count INTEGER,
            usaspending_count INTEGER,
            edgar_count INTEGER,
            duration_seconds REAL,
            notes TEXT
        );
        
        -- Briefings generated
        CREATE TABLE IF NOT EXISTS briefings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            generated_at TEXT,
            period_start TEXT,
            period_end TEXT,
            briefing_text TEXT,
            data_summary TEXT
        );
        
        -- Create indexes for common queries
        CREATE INDEX IF NOT EXISTS idx_sbir_firm ON sbir_awards(firm);
        CREATE INDEX IF NOT EXISTS idx_sbir_agency ON sbir_awards(agency);
        CREATE INDEX IF NOT EXISTS idx_sbir_year ON sbir_awards(award_year);
        CREATE INDEX IF NOT EXISTS idx_federal_recipient ON federal_awards(recipient);
        CREATE INDEX IF NOT EXISTS idx_federal_agency ON federal_awards(awarding_agency);
        CREATE INDEX IF NOT EXISTS idx_edgar_company ON edgar_filings(company_name);
        CREATE INDEX IF NOT EXISTS idx_edgar_date ON edgar_filings(filed_date);
    """)
    
    conn.commit()
    conn.close()
    print("✓ Database initialized")


def store_sbir_awards(awards: list[dict]) -> int:
    """Store SBIR awards, skipping duplicates. Returns count of new records."""
    conn = get_connection()
    new_count = 0
    
    for award in awards:
        try:
            conn.execute("""
                INSERT OR IGNORE INTO sbir_awards 
                (firm, award_title, agency, branch, phase, program,
                 award_year, award_amount, proposal_award_date, contract_end_date,
                 abstract, research_keywords, city, state, num_employees,
                 woman_owned, hubzone, award_link, fetched_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                award["firm"], award["award_title"], award["agency"],
                award["branch"], award["phase"], award["program"],
                award["award_year"], award["award_amount"],
                award["proposal_award_date"], award["contract_end_date"],
                award["abstract"], award["research_keywords"],
                award["city"], award["state"], award["num_employees"],
                award["woman_owned"], award["hubzone"],
                award["award_link"], award["fetched_at"],
            ))
            if conn.total_changes:
                new_count += 1
        except sqlite3.Error as e:
            pass  # Skip duplicates silently
    
    conn.commit()
    conn.close()
    return new_count


def store_federal_awards(awards: list[dict]) -> int:
    """Store USAspending awards."""
    conn = get_connection()
    new_count = 0
    
    for award in awards:
        try:
            conn.execute("""
                INSERT OR IGNORE INTO federal_awards
                (award_id, recipient, start_date, end_date, award_amount,
                 total_outlays, description, awarding_agency, awarding_sub_agency,
                 contract_type, naics_code, naics_description, fetched_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                award["award_id"], award["recipient"],
                award["start_date"], award["end_date"],
                award["award_amount"], award["total_outlays"],
                award["description"], award["awarding_agency"],
                award["awarding_sub_agency"], award["contract_type"],
                award["naics_code"], award["naics_description"],
                award["fetched_at"],
            ))
            new_count += 1
        except sqlite3.IntegrityError:
            pass
    
    conn.commit()
    conn.close()
    return new_count


def store_edgar_filings(filings: list[dict]) -> int:
    """Store EDGAR filing records."""
    conn = get_connection()
    new_count = 0
    
    for filing in filings:
        try:
            conn.execute("""
                INSERT OR IGNORE INTO edgar_filings
                (filing_type, company_name, cik, filed_date, description,
                 file_url, form_type, period_of_report, query_matched, fetched_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                filing["filing_type"], filing["company_name"],
                filing["cik"], filing["filed_date"],
                filing["description"], filing["file_url"],
                filing["form_type"], filing["period_of_report"],
                filing["query_matched"], filing["fetched_at"],
            ))
            new_count += 1
        except sqlite3.IntegrityError:
            pass
    
    conn.commit()
    conn.close()
    return new_count


def log_collection_run(sbir: int, usa: int, edgar: int, duration: float, notes: str = ""):
    """Log a collection run for tracking."""
    conn = get_connection()
    conn.execute("""
        INSERT INTO collection_runs (run_date, sbir_count, usaspending_count, 
                                      edgar_count, duration_seconds, notes)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (datetime.now().isoformat(), sbir, usa, edgar, duration, notes))
    conn.commit()
    conn.close()


# ============================================================
# QUERY HELPERS (for briefing generation)
# ============================================================

def get_recent_sbir_awards(days: int = 30, min_amount: float = 0) -> list[dict]:
    """Get recent SBIR awards, optionally filtered by minimum amount."""
    conn = get_connection()
    rows = conn.execute("""
        SELECT * FROM sbir_awards 
        WHERE fetched_at >= date('now', ?) 
        AND (award_amount >= ? OR award_amount IS NULL)
        ORDER BY award_amount DESC
    """, (f"-{days} days", min_amount)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_recent_federal_awards(days: int = 30, min_amount: float = 0) -> list[dict]:
    """Get recent federal contract awards."""
    conn = get_connection()
    rows = conn.execute("""
        SELECT * FROM federal_awards
        WHERE fetched_at >= date('now', ?)
        AND (award_amount >= ? OR award_amount IS NULL)
        ORDER BY award_amount DESC
    """, (f"-{days} days", min_amount)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_recent_edgar_filings(days: int = 30) -> list[dict]:
    """Get recent EDGAR filings."""
    conn = get_connection()
    rows = conn.execute("""
        SELECT * FROM edgar_filings
        WHERE fetched_at >= date('now', ?)
        ORDER BY filed_date DESC
    """, (f"-{days} days",)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_company_history(company_name: str) -> dict:
    """
    Get all data we have on a specific company across all sources.
    This is for deep dives on interesting companies.
    """
    conn = get_connection()
    
    sbir = conn.execute(
        "SELECT * FROM sbir_awards WHERE firm LIKE ? ORDER BY award_year DESC",
        (f"%{company_name}%",)
    ).fetchall()
    
    federal = conn.execute(
        "SELECT * FROM federal_awards WHERE recipient LIKE ? ORDER BY award_amount DESC",
        (f"%{company_name}%",)
    ).fetchall()
    
    edgar = conn.execute(
        "SELECT * FROM edgar_filings WHERE company_name LIKE ? ORDER BY filed_date DESC",
        (f"%{company_name}%",)
    ).fetchall()
    
    conn.close()
    
    return {
        "company": company_name,
        "sbir_awards": [dict(r) for r in sbir],
        "federal_awards": [dict(r) for r in federal],
        "edgar_filings": [dict(r) for r in edgar],
        "total_sbir_funding": sum(r["award_amount"] or 0 for r in sbir),
        "total_federal_funding": sum(r["award_amount"] or 0 for r in federal),
    }


def get_stats() -> dict:
    """Get database statistics."""
    conn = get_connection()
    stats = {
        "sbir_awards": conn.execute("SELECT COUNT(*) FROM sbir_awards").fetchone()[0],
        "federal_awards": conn.execute("SELECT COUNT(*) FROM federal_awards").fetchone()[0],
        "edgar_filings": conn.execute("SELECT COUNT(*) FROM edgar_filings").fetchone()[0],
        "collection_runs": conn.execute("SELECT COUNT(*) FROM collection_runs").fetchone()[0],
        "briefings": conn.execute("SELECT COUNT(*) FROM briefings").fetchone()[0],
    }
    conn.close()
    return stats


if __name__ == "__main__":
    init_db()
    stats = get_stats()
    print("Database stats:", json.dumps(stats, indent=2))
