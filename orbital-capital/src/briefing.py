"""
Briefing Generator v2

UPGRADES FROM v1:
- Uses computed analytics (trends, cross-source signals) instead of raw dumps
- Entity resolution applied — Claude sees "SpaceX" not 3 different legal names
- EDGAR false positives filtered out before reaching Claude
- Claude interprets pre-computed trends rather than doing math on raw records
- System prompt updated to leverage analytics layer
"""

import os
import json
from datetime import datetime, timedelta
from typing import Optional

from src.storage import get_connection
from src.analytics import compute_analytics, format_analytics_for_briefing
from src.config import BRIEFING_OUTPUT_DIR


BRIEFING_SYSTEM_PROMPT = """You are an intelligence analyst specializing in the intersection 
of U.S. government spending, defense technology, and the commercial space sector.

You are writing a weekly intelligence briefing for a single reader who:
- Works in private equity data operations and understands institutional finance
- Is deeply interested in space, defense, and dual-use technology
- Wants to understand where serious money is actually flowing, not just what's trending
- Appreciates direct, analytical writing — not marketing or hype

IMPORTANT: You will receive two types of input:
1. COMPUTED ANALYTICS — pre-calculated numbers, entity-resolved company names, 
   cross-source signals, and sector breakdowns. TRUST THESE NUMBERS. Do not 
   re-count or re-calculate. Use them directly.
2. RAW DATA CONTEXT — supporting detail for specific awards and filings.

Your briefing should be structured as:

1. **Executive Summary** (3-4 sentences): The single most important pattern or 
   development this period and what it signals. Lead with the cross-source signals 
   if any are strong.

2. **Key Contract Awards**: The largest and most strategically significant awards.
   Use the entity-resolved names (e.g., say "SpaceX" not "SPACE EXPLORATION 
   TECHNOLOGIES CORP"). Explain what each signals about government priorities.

3. **Cross-Source Intelligence**: Companies appearing across multiple government 
   data sources simultaneously. This is the highest-value section — explain why 
   simultaneous activity across SBIR, federal contracts, and SEC filings is 
   meaningful for each company flagged.

4. **SBIR/STTR Pipeline**: Which companies are getting early-stage government 
   R&D funding? Any graduating from Phase I to II to III?

5. **SEC Filing Signals**: Relevant public company activity. Only discuss filings 
   from actual space/defense companies (false positives have been filtered).

6. **Unknown Companies to Watch**: Companies receiving significant government 
   awards that aren't on our standard tracking list. These are potential 
   emerging players worth investigating.

7. **Watch List**: 2-3 specific things to monitor next period with clear rationale.

Write in a direct, analytical tone. No filler. Every sentence should contain 
information or insight. If a section has thin data, say so in one line and move on.
"""


def generate_briefing(
    days: int = 30,
    api_key: Optional[str] = None,
) -> str:
    """Generate an intelligence briefing from collected data."""
    
    # Compute analytics FIRST — this is the v2 upgrade
    print("Computing analytics...")
    analytics = compute_analytics(days=days)
    analytics_text = format_analytics_for_briefing(analytics)
    
    # Also build raw context for supporting detail
    raw_context = _build_raw_context(analytics)
    
    # Combine analytics + raw data
    full_context = (
        f"{analytics_text}\n\n"
        f"---\n\n"
        f"## RAW DATA (supporting detail)\n\n"
        f"{raw_context}"
    )
    
    if not api_key:
        api_key = os.environ.get("ANTHROPIC_API_KEY")
    
    period_end = datetime.now().strftime("%Y-%m-%d")
    period_start = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
    
    if api_key:
        briefing = _generate_with_claude(full_context, period_start, period_end, api_key)
    else:
        briefing = _generate_structured_summary(analytics, period_start, period_end)
    
    _save_briefing(briefing, period_start, period_end)
    
    return briefing


def _build_raw_context(analytics: dict) -> str:
    """Build raw data context from analytics results (already filtered)."""
    sections = []
    
    federal = analytics.get("_federal", [])
    if federal:
        fed_lines = []
        for a in federal[:40]:
            amt = f"${a['award_amount']:,.0f}" if a['award_amount'] else "N/A"
            fed_lines.append(
                f"- {a['canonical_name']} | {a.get('awarding_agency','')}"
                f"/{a.get('awarding_sub_agency','')} | {amt} | "
                f"{(a.get('description') or '')[:100]}"
            )
        sections.append("### Federal Awards Detail\n" + "\n".join(fed_lines))
    
    sbir = analytics.get("_sbir", [])
    if sbir:
        sbir_lines = []
        for a in sbir[:30]:
            amt = f"${a['award_amount']:,.0f}" if a['award_amount'] else "N/A"
            sbir_lines.append(
                f"- {a['canonical_name']} | {a.get('agency','')}/{a.get('branch','')} | "
                f"{a.get('phase','')} | {amt} | {(a.get('award_title') or '')[:80]}"
            )
        sections.append("### SBIR Awards Detail\n" + "\n".join(sbir_lines))
    
    edgar = analytics.get("_edgar", [])
    if edgar:
        edgar_lines = []
        for f in edgar[:20]:
            edgar_lines.append(
                f"- {f['canonical_name']} | {f.get('form_type','')} | "
                f"Filed: {f.get('filed_date','')} | "
                f"Matched: '{f.get('query_matched','')}'"
            )
        sections.append("### SEC Filings Detail\n" + "\n".join(edgar_lines))
    
    return "\n\n".join(sections) if sections else "No raw data available."


def _generate_with_claude(
    context: str,
    period_start: str,
    period_end: str,
    api_key: str,
) -> str:
    """Generate briefing using Claude API."""
    try:
        import anthropic
        
        client = anthropic.Anthropic(api_key=api_key)
        
        message = client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=4000,
            system=BRIEFING_SYSTEM_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"Generate the intelligence briefing for {period_start} "
                        f"to {period_end}.\n\n{context}"
                    ),
                }
            ],
        )
        
        briefing_text = message.content[0].text
        
        header = (
            f"# Orbital Capital Intelligence Briefing\n"
            f"**Period:** {period_start} to {period_end}\n"
            f"**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M')}\n"
            f"**Version:** v2 (entity-resolved, analytics-driven)\n\n"
            f"---\n\n"
        )
        
        return header + briefing_text
        
    except Exception as e:
        print(f"Claude API error: {e}")
        print("Falling back to structured summary...")
        analytics = compute_analytics(days=30)
        return _generate_structured_summary(analytics, period_start, period_end)


def _generate_structured_summary(
    analytics: dict,
    period_start: str,
    period_end: str,
) -> str:
    """Generate briefing without LLM — structured analytics summary."""
    totals = analytics["totals"]
    
    lines = [
        f"# Orbital Capital Intelligence — Analytics Summary",
        f"**Period:** {period_start} to {period_end}",
        f"**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        f"**Version:** v2 (entity-resolved)",
        f"",
        f"*No Claude API key set. Showing computed analytics only.*",
        f"",
        f"---",
        f"",
        f"## Totals",
        f"- Federal contracts: {totals['federal_count']} "
        f"(${totals['federal_total_funding']:,.0f})",
        f"- SBIR awards: {totals['sbir_count']} "
        f"(${totals['sbir_total_funding']:,.0f})",
        f"- SEC filings: {totals['edgar_count']} (after filtering)",
        f"",
    ]
    
    # Top recipients
    lines.append("## Top Recipients (entity-resolved)")
    for r in analytics["top_recipients"][:10]:
        lines.append(f"- **{r['entity']}**: ${r['total_funding']:,.0f} "
                     f"({r['award_count']} awards)")
    lines.append("")
    
    # Cross-source signals
    signals = analytics["cross_source_signals"]
    if signals:
        lines.append("## Cross-Source Signals")
        for s in signals:
            lines.append(f"- **{s['entity']}** — active in: {', '.join(s['sources'])}")
    lines.append("")
    
    # New entrants
    new = analytics["new_entrants"]
    if new:
        lines.append("## Unknown Companies Receiving Awards")
        for n in new[:10]:
            lines.append(f"- **{n['name']}**: ${n['award_amount']:,.0f}")
    
    return "\n".join(lines)


def _save_briefing(briefing: str, period_start: str, period_end: str):
    """Save briefing to file and database."""
    os.makedirs(BRIEFING_OUTPUT_DIR, exist_ok=True)
    
    filename = f"briefing_{period_end}.md"
    filepath = os.path.join(BRIEFING_OUTPUT_DIR, filename)
    with open(filepath, "w") as f:
        f.write(briefing)
    print(f"✓ Briefing saved to {filepath}")
    
    conn = get_connection()
    conn.execute("""
        INSERT INTO briefings (generated_at, period_start, period_end, briefing_text)
        VALUES (?, ?, ?, ?)
    """, (datetime.now().isoformat(), period_start, period_end, briefing))
    conn.commit()
    conn.close()


if __name__ == "__main__":
    briefing = generate_briefing(days=30)
    print("\n" + "=" * 60)
    print(briefing)
