# QUICKSTART — Run This On Your Mac

# 1. Clone or copy this project
cd ~/projects  # or wherever you keep things
# git clone <your-repo-url> orbital-capital
# cd orbital-capital

# 2. Create virtual environment
python3 -m venv venv
source venv/bin/activate

# 3. Install dependencies (just two!)
pip install -r requirements.txt

# 4. Set your Anthropic API key (get one at console.anthropic.com)
export ANTHROPIC_API_KEY=sk-ant-...

# 5. Run it!
python run.py

# That's it. The first run will:
# - Create the SQLite database
# - Fetch SBIR awards from DOD, NASA, DHS
# - Fetch federal contracts from USAspending
# - Search SEC EDGAR for space/defense filings
# - Generate a markdown briefing in output/

# ---

# Other useful commands:

# Just collect data, no briefing:
python run.py --collect-only --days 90

# Just generate briefing from existing data:
python run.py --briefing-only

# Check what's in the database:
python run.py --stats

# Deep dive on a specific company:
python run.py --company "Rocket Lab"
python run.py --company "Anduril"

# Look at the raw database:
sqlite3 data/orbital_capital.db
> SELECT firm, award_amount, award_title FROM sbir_awards ORDER BY award_amount DESC LIMIT 20;
> SELECT recipient, award_amount, description FROM federal_awards ORDER BY award_amount DESC LIMIT 20;
> .quit

# ---

# To set up automated weekly runs:
# 1. Push to GitHub
# 2. Add ANTHROPIC_API_KEY as a GitHub Actions secret
# 3. The workflow in .github/workflows/ runs every Sunday at 8am EST
