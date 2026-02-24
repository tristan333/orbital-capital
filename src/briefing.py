"""
Briefing Generator

This is the part that makes this system genuinely different from a dashboard.
It takes the raw data collected from SBIR, USAspending, and EDGAR, and uses
Claude to synthesize it into an actual intelligence briefing.

The output isn't a list of links. It's analysis:
- Who's getting money, for what, from whom
- What patterns are emerging across sources
- What does this suggest about where the sector is heading
- What's surprising or worth watching

This is your personal analyst that reads hundreds of government filings
so you don't have to.
"""

import os
import json
from datetime import datetime, timedelta
from typing import Optional

from src.storage import (
    get_recent_sbir_awards,
    get_recent_federal_awards,
    get_recent_edgar_filings,
    get_connection,
)
from src.config import BRIEFING_OUTPUT_DIR


def _build_data_context(days: int = 30) -> str:
    """
    Build the data context that gets passed to Claude for synthesis.
    This is where you control what the model sees.
    """
    sbir = get_recent_sbir_awards(days=days)
    federal = get_recent_federal_awards(days=days)
    edgar = get_recent_edgar_filings(days=days)
    
    sections = []
    
    # SBIR section
    if sbir:
        sbir_lines = []
        for a in sbir[:50]:  # Limit to top 50 to manage context
            amt = f"${a['award_amount']:,.0f}" if a['award_amount'] else "N/A"
            sbir_lines.append(
                f"- {a['firm']} | {a['agency']}/{a['branch']} | {a['phase']} | {amt} | "
                f"{a['award_title'][:100]}"
            )
            if a.get('abstract'):
                sbir_lines.append(f"  Abstract: {a['abstract'][:200]}")
        
        sections.append(
            f"## SBIR/STTR Awards ({len(sbir)} total, showing top {min(len(sbir), 50)})\n\n"
            + "\n".join(sbir_lines)
        )
    
    # Federal contracts section
    if federal:
        fed_lines = []
        for a in federal[:50]:
            amt = f"${a['award_amount']:,.0f}" if a['award_amount'] else "N/A"
            fed_lines.append(
                f"- {a['recipient']} | {a['awarding_agency']}/{a['awarding_sub_agency']} | "
                f"{amt} | {a['description'][:100]}"
            )
        
        sections.append(
            f"## Federal Contract Awards ({len(federal)} total, showing top {min(len(federal), 50)})\n\n"
            + "\n".join(fed_lines)
        )
    
    # EDGAR section
    if edgar:
        edgar_lines = []
        for f in edgar[:30]:
            edgar_lines.append(
                f"- {f['company_name']} | {f['form_type']} | Filed: {f['filed_date']} | "
                f"Matched: '{f['query_matched']}' | {f['description'][:100]}"
            )
        
        sections.append(
            f"## SEC Filings ({len(edgar)} total, showing top {min(len(edgar), 30)})\n\n"
            + "\n".join(edgar_lines)
        )
    
    if not sections:
        return "No data collected in the specified period."
    
    return "\n\n---\n\n".join(sections)


BRIEFING_SYSTEM_PROMPT = """You are an intelligence analyst specializing in the intersection 
of U.S. government spending, defense technology, and the commercial space sector. 

You are writing a weekly intelligence briefing for a single reader who:
- Works in private equity data operations and understands institutional finance
- Is deeply interested in space, defense, and dual-use technology
- Wants to understand where serious money is actually flowing, not just what's trending
- Appreciates direct, analytical writing — not marketing or hype

Your briefing should be structured as:

1. **Executive Summary** (3-4 sentences): The single most important development this period 
   and why it matters.

2. **Key Contract Awards**: The most significant government contracts awarded. For each,
   explain not just what was awarded, but what it signals about priorities.

3. **SBIR/STTR Signals**: Interesting patterns in small business innovation funding.
   Which companies are getting repeat awards? What technologies are DOD/NASA betting on?
   Are any companies graduating from Phase I to Phase II to Phase III?

4. **Public Company Activity**: Any SEC filings that reveal interesting information about
   space/defense companies — earnings, acquisitions, risk disclosures, new programs.

5. **Emerging Patterns**: Cross-reference the data. Are you seeing multiple signals
   pointing in the same direction? New companies appearing across multiple sources?
   Funding shifts between sectors?

6. **Watch List**: 2-3 companies or programs worth monitoring next period and why.

Write in a direct, analytical tone. No filler. Every sentence should contain information
or insight. If the data is thin for a section, say so briefly and move on.
"""


def generate_briefing(
    days: int = 30,
    api_key: Optional[str] = None,
) -> str:
    """
    Generate an intelligence briefing from collected data.
    
    If no API key is available, generates a structured data summary
    without LLM synthesis (still useful!).
    """
    context = _build_data_context(days=days)
    
    if not api_key:
        api_key = os.environ.get("ANTHROPIC_API_KEY")
    
    period_end = datetime.now().strftime("%Y-%m-%d")
    period_start = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
    
    if api_key:
        briefing = _generate_with_claude(context, period_start, period_end, api_key)
    else:
        briefing = _generate_structured_summary(context, period_start, period_end)
    
    # Save briefing
    _save_briefing(briefing, period_start, period_end)
    
    return briefing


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
                        f"Generate the weekly intelligence briefing for the period "
                        f"{period_start} to {period_end}.\n\n"
                        f"Here is the collected data from government sources:\n\n"
                        f"{context}"
                    ),
                }
            ],
        )
        
        briefing_text = message.content[0].text
        
        header = (
            f"# Orbital Capital Intelligence Briefing\n"
            f"**Period:** {period_start} to {period_end}\n"
            f"**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M')}\n\n"
            f"---\n\n"
        )
        
        return header + briefing_text
        
    except Exception as e:
        print(f"Claude API error: {e}")
        print("Falling back to structured summary...")
        return _generate_structured_summary(context, period_start, period_end)


def _generate_structured_summary(
    context: str,
    period_start: str,
    period_end: str,
) -> str:
    """
    Generate a briefing without LLM — just structured data summary.
    Still useful! This is what you'd read if you don't want to pay for API calls.
    """
    sbir = get_recent_sbir_awards(days=30)
    federal = get_recent_federal_awards(days=30)
    edgar = get_recent_edgar_filings(days=30)
    
    total_sbir = sum(a["award_amount"] or 0 for a in sbir)
    total_federal = sum(a["award_amount"] or 0 for a in federal)
    
    lines = [
        f"# Orbital Capital Intelligence — Data Summary",
        f"**Period:** {period_start} to {period_end}",
        f"**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        f"",
        f"*Note: No Claude API key set. This is a raw data summary.*",
        f"*Set ANTHROPIC_API_KEY to get AI-synthesized analysis.*",
        f"",
        f"---",
        f"",
        f"## Overview",
        f"- SBIR/STTR awards: {len(sbir)} (${total_sbir:,.0f} total)",
        f"- Federal contracts: {len(federal)} (${total_federal:,.0f} total)",
        f"- SEC filings flagged: {len(edgar)}",
        f"",
    ]
    
    # Top SBIR
    if sbir:
        lines.append("## Top SBIR Awards")
        for a in sorted(sbir, key=lambda x: x["award_amount"] or 0, reverse=True)[:10]:
            amt = f"${a['award_amount']:,.0f}" if a['award_amount'] else "N/A"
            lines.append(f"- **{a['firm']}** ({a['agency']}, {a['phase']}): {amt}")
            lines.append(f"  {a['award_title'][:120]}")
        lines.append("")
    
    # Top federal contracts
    if federal:
        lines.append("## Top Federal Contracts")
        for a in sorted(federal, key=lambda x: x["award_amount"] or 0, reverse=True)[:10]:
            amt = f"${a['award_amount']:,.0f}" if a['award_amount'] else "N/A"
            lines.append(f"- **{a['recipient']}** ({a['awarding_sub_agency']}): {amt}")
            lines.append(f"  {a['description'][:120]}")
        lines.append("")
    
    # EDGAR
    if edgar:
        lines.append("## SEC Filings of Interest")
        for f in edgar[:10]:
            lines.append(f"- **{f['company_name']}** — {f['form_type']} (filed {f['filed_date']})")
            lines.append(f"  Matched keyword: '{f['query_matched']}'")
        lines.append("")
    
    return "\n".join(lines)


def _save_briefing(briefing: str, period_start: str, period_end: str):
    """Save briefing to file and database."""
    os.makedirs(BRIEFING_OUTPUT_DIR, exist_ok=True)
    
    # Save as markdown file
    filename = f"briefing_{period_end}.md"
    filepath = os.path.join(BRIEFING_OUTPUT_DIR, filename)
    with open(filepath, "w") as f:
        f.write(briefing)
    print(f"✓ Briefing saved to {filepath}")
    
    # Save to database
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
