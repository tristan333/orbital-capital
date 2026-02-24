"""
Configuration for Orbital Capital Intelligence.

This is where your domain knowledge lives. Edit these lists as your
understanding of the sector evolves. The system is only as good as 
the keywords and entities you tell it to watch.
"""

from datetime import datetime, timedelta

# ============================================================
# COMPANIES TO TRACK
# ============================================================
# These are searched across all data sources. Add companies as
# you discover them through the system's own output.

SPACE_COMPANIES = [
    # Launch providers
    "SpaceX", "Space Exploration Technologies",
    "Rocket Lab", "Rocket Lab USA",
    "United Launch Alliance", "ULA",
    "Blue Origin",
    "Relativity Space",
    "Firefly Aerospace",
    "Astra Space",
    "Virgin Orbit",
    "Stoke Space",
    
    # Satellite / constellation
    "Planet Labs", "Planet",
    "Spire Global",
    "Maxar Technologies", "Maxar",
    "BlackSky", "BlackSky Technology",
    "Capella Space",
    "Umbra Lab",
    "HawkEye 360",
    "Muon Space",
    
    # In-space services / infrastructure
    "Varda Space Industries",
    "Vast Space", "Vast",
    "Axiom Space",
    "Impulse Space",
    "Astroscale",
    "Orbit Fab",
    "Redwire",
    "Momentus",
]

DEFENSE_COMPANIES = [
    # Defense primes
    "Lockheed Martin",
    "Northrop Grumman",
    "Raytheon", "RTX",
    "Boeing",
    "General Dynamics",
    "L3Harris", "L3 Harris",
    "BAE Systems",
    "Leidos",
    "SAIC",
    
    # New defense / dual-use tech
    "Anduril", "Anduril Industries",
    "Palantir", "Palantir Technologies",
    "Shield AI",
    "Skydio",
    "Rebellion Defense",
    "Primer AI", "Primer",
    "Scale AI",
    "Vannevar Labs",
    "Hadrian",
    "Epirus",
    "Hermeus",
    "Kratos Defense",
    "AeroVironment",
]

ALL_TRACKED_COMPANIES = SPACE_COMPANIES + DEFENSE_COMPANIES

# ============================================================
# KEYWORDS / TOPICS
# ============================================================
# Used for SBIR searches, EDGAR full-text search, and briefing context.

SBIR_KEYWORDS = [
    "satellite", "launch vehicle", "propulsion", "orbit",
    "space situational awareness", "hypersonic", "directed energy",
    "autonomous", "drone", "unmanned", "radar",
    "communications satellite", "mesh network",
    "space debris", "on-orbit servicing",
    "reusable launch", "small satellite", "cubesat",
    "synthetic aperture radar", "SAR",
    "electronic warfare", "counter-UAS",
    "missile defense", "interceptor",
]

EDGAR_KEYWORDS = [
    "space force", "USSF", "DARPA",
    "missile defense agency",
    "satellite constellation",
    "launch services", "national security space",
    "defense innovation unit", "DIU",
    "SBIR Phase III",
    "space development agency", "SDA",
    "proliferated warfighter space architecture",
]

# ============================================================
# AGENCY FILTERS
# ============================================================

SBIR_AGENCIES = ["DOD", "NASA", "DHS"]

USASPENDING_AGENCIES = [
    "Department of Defense",
    "National Aeronautics and Space Administration",
    "Department of the Air Force",   # includes Space Force
    "Department of the Navy",
    "Department of the Army",
    "Defense Advanced Research Projects Agency",
]

# NAICS codes relevant to space/defense
# 336414 = Guided Missile and Space Vehicle Manufacturing
# 336415 = Guided Missile and Space Vehicle Propulsion Unit Manufacturing  
# 336419 = Other Guided Missile and Space Vehicle Parts Manufacturing
# 517410 = Satellite Telecommunications
# 541715 = R&D in Physical, Engineering, and Life Sciences
NAICS_CODES = ["336414", "336415", "336419", "517410", "541715"]

# ============================================================
# TIME WINDOWS
# ============================================================

def default_lookback():
    """Default: look back 30 days for new data."""
    return (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")

def current_fiscal_year():
    """Federal fiscal year starts Oct 1."""
    now = datetime.now()
    if now.month >= 10:
        return now.year + 1
    return now.year

# ============================================================
# OUTPUT
# ============================================================

BRIEFING_OUTPUT_DIR = "output"
DATA_DIR = "data"
DB_PATH = f"{DATA_DIR}/orbital_capital.db"
