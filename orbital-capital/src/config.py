"""
Configuration for Orbital Capital Intelligence.

This is where your domain knowledge lives. Edit these lists as your
understanding of the sector evolves. The system is only as good as 
the keywords and entities you tell it to watch.

v2 CHANGES:
- Added ENTITY_MAP for cross-source company resolution
- Added EDGAR_SECTOR_FILTER to kill false positives
- Tightened EDGAR_KEYWORDS to reduce noise
"""

from datetime import datetime, timedelta


# ============================================================
# ENTITY RESOLUTION (Level 2-3)
# ============================================================
# Government databases use inconsistent names for the same company.
# This map resolves them to a single canonical name so cross-source
# analysis actually works.
#
# The key is the canonical name. The values are all known variants
# across SBIR, USAspending, EDGAR, and press.
#
# When you see a new variant in a briefing, add it here.
# This is your knowledge base — it compounds over time.

ENTITY_MAP = {
    "SpaceX": [
        "SPACE EXPLORATION TECHNOLOGIES CORP",
        "SPACE EXPLORATION TECHNOLOGIES CORP.",
        "Space Exploration Technologies",
        "Space Exploration Holdings",
        "Space Exploration Holdings, LLC",
        "SPACEX",
    ],
    "Rocket Lab": [
        "ROCKET LAB USA INC",
        "ROCKET LAB USA, INC.",
        "Rocket Lab USA",
        "Rocket Lab USA Inc",
        "RKLB",
    ],
    "Blue Origin": [
        "BLUE ORIGIN, LLC",
        "BLUE ORIGIN LLC",
        "Blue Origin Federation, LLC",
        "BLUE ORIGIN FEDERATION, LLC",
    ],
    "United Launch Alliance": [
        "UNITED LAUNCH ALLIANCE, L.L.C.",
        "UNITED LAUNCH ALLIANCE LLC",
        "ULA",
    ],
    "Lockheed Martin": [
        "LOCKHEED MARTIN CORP",
        "LOCKHEED MARTIN CORPORATION",
        "LOCKHEED MARTIN SPACE",
        "Lockheed Martin Corporation",
        "Lockheed Martin Corp",
        "LMT",
    ],
    "Northrop Grumman": [
        "NORTHROP GRUMMAN SYSTEMS CORP",
        "NORTHROP GRUMMAN CORPORATION",
        "NORTHROP GRUMMAN SYSTEMS CORPORATION",
        "NORTHROP GRUMMAN INNOVATION SYSTEMS",
        "Northrop Grumman Systems Corp",
        "NOC",
    ],
    "Boeing": [
        "THE BOEING COMPANY",
        "THE BOEING CO",
        "BOEING CO",
        "Boeing Company",
        "BA",
    ],
    "RTX (Raytheon)": [
        "RAYTHEON",
        "RAYTHEON COMPANY",
        "RAYTHEON TECHNOLOGIES",
        "RTX CORPORATION",
        "RTX CORP",
        "Raytheon Technologies Corporation",
        "RTX",
    ],
    "L3Harris": [
        "L3HARRIS TECHNOLOGIES INC",
        "L3HARRIS TECHNOLOGIES, INC.",
        "L3 HARRIS TECHNOLOGIES",
        "L3 Harris Technologies",
        "LHX",
    ],
    "General Dynamics": [
        "GENERAL DYNAMICS CORP",
        "GENERAL DYNAMICS CORPORATION",
        "GENERAL DYNAMICS MISSION SYSTEMS",
        "GD",
    ],
    "BAE Systems": [
        "BAE SYSTEMS",
        "BAE SYSTEMS PLC",
        "BAE SYSTEMS INFORMATION AND ELECTRONIC SYSTEMS INTEGRATION",
    ],
    "Leidos": [
        "LEIDOS, INC.",
        "LEIDOS INC",
        "LEIDOS HOLDINGS",
        "Leidos Holdings, Inc.",
        "LDOS",
    ],
    "SAIC": [
        "SCIENCE APPLICATIONS INTERNATIONAL CORP",
        "SCIENCE APPLICATIONS INTERNATIONAL CORPORATION",
        "SAIC, INC.",
    ],
    "Palantir": [
        "PALANTIR TECHNOLOGIES INC",
        "PALANTIR TECHNOLOGIES INC.",
        "Palantir Technologies Inc.",
        "PLTR",
    ],
    "Anduril": [
        "ANDURIL INDUSTRIES, INC.",
        "ANDURIL INDUSTRIES INC",
        "Anduril Industries",
    ],
    "Kratos Defense": [
        "KRATOS DEFENSE & SECURITY SOLUTIONS",
        "KRATOS DEFENSE & SECURITY SOLUTIONS, INC.",
        "Kratos Defense & Security Solutions, Inc.",
        "KTOS",
    ],
    "Planet Labs": [
        "PLANET LABS PBC",
        "PLANET LABS INC",
        "Planet Labs PBC",
        "PL",
    ],
    "Maxar": [
        "MAXAR TECHNOLOGIES",
        "MAXAR TECHNOLOGIES INC",
        "Maxar Technologies Holdings Inc.",
    ],
    "BlackSky": [
        "BLACKSKY TECHNOLOGY INC",
        "BLACKSKY TECHNOLOGY",
        "BlackSky Technology Inc.",
        "BKSY",
    ],
    "Redwire": [
        "REDWIRE CORPORATION",
        "REDWIRE CORP",
        "Redwire Corporation",
        "RDW",
    ],
    "AeroVironment": [
        "AEROVIRONMENT INC",
        "AEROVIRONMENT, INC.",
        "AeroVironment Inc",
        "AVAV",
    ],
    "Shield AI": [
        "SHIELD AI INC",
        "SHIELD AI, INC.",
    ],
    "Spire Global": [
        "SPIRE GLOBAL INC",
        "SPIRE GLOBAL, INC.",
        "Spire Global, Inc.",
        "SPIR",
    ],
    "Axiom Space": [
        "AXIOM SPACE, INC.",
        "AXIOM SPACE INC",
    ],
    "Firefly Aerospace": [
        "FIREFLY AEROSPACE, INC.",
        "FIREFLY AEROSPACE INC",
        "FIREFLY BLACK",
    ],
    "Relativity Space": [
        "RELATIVITY SPACE, INC.",
        "RELATIVITY SPACE INC",
    ],
    "Varda Space": [
        "VARDA SPACE INDUSTRIES, INC.",
        "VARDA SPACE INDUSTRIES INC",
    ],
    "HawkEye 360": [
        "HAWKEYE 360, INC.",
        "HAWKEYE 360 INC",
        "HawkEye 360, Inc.",
    ],
    "Capella Space": [
        "CAPELLA SPACE CORP",
        "CAPELLA SPACE CORPORATION",
    ],
    "Aerojet Rocketdyne": [
        "AEROJET ROCKETDYNE OF DE, INC",
        "AEROJET ROCKETDYNE",
        "AEROJET ROCKETDYNE, INC.",
        "Aerojet Rocketdyne Holdings",
        "AJRD",
    ],
    "BWX Technologies": [
        "BWX TECHNOLOGIES, INC.",
        "BWX TECHNOLOGIES INC",
        "BWXT",
    ],
}

# Build reverse lookup: variant -> canonical name
_REVERSE_ENTITY_MAP = {}
for canonical, variants in ENTITY_MAP.items():
    for variant in variants:
        _REVERSE_ENTITY_MAP[variant.upper()] = canonical
    _REVERSE_ENTITY_MAP[canonical.upper()] = canonical


def resolve_entity(name: str) -> str:
    """
    Resolve a company name to its canonical form.
    Returns original name if no match found.
    
    >>> resolve_entity("SPACE EXPLORATION TECHNOLOGIES CORP")
    'SpaceX'
    >>> resolve_entity("THE BOEING COMPANY")
    'Boeing'
    >>> resolve_entity("Some Unknown Corp")
    'Some Unknown Corp'
    """
    if not name:
        return name
    
    # Exact match (case-insensitive)
    upper = name.strip().upper()
    if upper in _REVERSE_ENTITY_MAP:
        return _REVERSE_ENTITY_MAP[upper]
    
    # Substring match for partial matches
    for variant_upper, canonical in _REVERSE_ENTITY_MAP.items():
        if len(variant_upper) > 4 and (variant_upper in upper or upper in variant_upper):
            return canonical
    
    return name.strip()


def is_known_entity(name: str) -> bool:
    """Check if a company name maps to any known entity."""
    return resolve_entity(name) != name.strip()


# ============================================================
# EDGAR SECTOR FILTER (kills false positives)
# ============================================================
# Companies that should NEVER appear in EDGAR results.
# Add to this list as you spot noise in your briefings.

EDGAR_EXCLUDED_COMPANIES = {
    # Airlines (mention Boeing for fleet purchases)
    "american airlines", "alaska air", "united airlines",
    "delta air lines", "southwest airlines", "spirit airlines",
    "jetblue", "frontier airlines", "ryanair",
    
    # Pharma/biotech (mention DARPA for medical research)
    "moderna", "pfizer", "nrx pharmaceuticals", "biontech",
    "novavax", "regeneron", "eli lilly", "abbvie",
    "johnson & johnson", "merck",
    
    # Financial / unrelated SPACs and holding companies
    "cannae holdings", "brookline capital", "breeze acquisition",
    "dhi group", "easterly government",
    
    # Real estate
    "easterly government properties",
    
    # Add more as you spot them in briefings:
    # "company name in lowercase",
}


def is_edgar_relevant(company_name: str) -> bool:
    """
    Check if an EDGAR filing is from a relevant space/defense company.
    Returns False for known false positives.
    """
    if not company_name:
        return False
    
    name_lower = company_name.lower()
    
    for excluded in EDGAR_EXCLUDED_COMPANIES:
        if excluded in name_lower:
            return False
    
    return True


# ============================================================
# COMPANIES TO TRACK
# ============================================================

SPACE_COMPANIES = [
    "SpaceX", "Space Exploration Technologies",
    "Rocket Lab", "Rocket Lab USA",
    "United Launch Alliance", "ULA",
    "Blue Origin",
    "Relativity Space",
    "Firefly Aerospace",
    "Astra Space",
    "Virgin Orbit",
    "Stoke Space",
    "Planet Labs",
    "Spire Global",
    "Maxar Technologies", "Maxar",
    "BlackSky", "BlackSky Technology",
    "Capella Space",
    "Umbra Lab",
    "HawkEye 360",
    "Muon Space",
    "Varda Space Industries",
    "Vast Space", "Vast",
    "Axiom Space",
    "Impulse Space",
    "Astroscale",
    "Orbit Fab",
    "Redwire",
    "Momentus",
    "Aerojet Rocketdyne",
    "BWX Technologies",
    "Ursa Major Technologies",
]

DEFENSE_COMPANIES = [
    "Lockheed Martin",
    "Northrop Grumman",
    "Raytheon", "RTX",
    "Boeing",
    "General Dynamics",
    "L3Harris", "L3 Harris",
    "BAE Systems",
    "Leidos",
    "SAIC",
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

# Tightened EDGAR keywords — removed overly broad terms
EDGAR_KEYWORDS = [
    "space force",
    "satellite constellation",
    "launch services agreement",
    "national security space launch",
    "space development agency",
    "proliferated warfighter space architecture",
    "on-orbit servicing",
    "space situational awareness",
    "hypersonic weapon",
    "counter-UAS",
    "defense innovation unit",
    # REMOVED (too broad, caused false positives):
    # "DARPA", "USSF", "DIU", "SDA", "SBIR Phase III",
    # "missile defense agency"
]

# ============================================================
# AGENCY FILTERS
# ============================================================

SBIR_AGENCIES = ["DOD", "NASA", "DHS"]

USASPENDING_AGENCIES = [
    "Department of Defense",
    "National Aeronautics and Space Administration",
    "Department of the Air Force",
    "Department of the Navy",
    "Department of the Army",
    "Defense Advanced Research Projects Agency",
]

NAICS_CODES = ["336414", "336415", "336419", "517410", "541715"]

# ============================================================
# TIME WINDOWS
# ============================================================

def default_lookback():
    return (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")

def current_fiscal_year():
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
