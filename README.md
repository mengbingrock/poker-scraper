# Poker Scraper

A web scraper for extracting poker hand history data from [pokerbattle.ai](https://pokerbattle.ai/hand-history).

## Features

- Scrapes hand history data including:
  - Hand IDs and summaries
  - Action logs for all betting rounds (blinds, pre-flop, flop, turn, river)
  - Community cards (flop, turn, river)
  - Player actions and bet amounts
- Handles pagination to scrape multiple pages
- Exports structured data to JSON format

## Requirements

- Python 3.9 or higher
- Chrome browser (for Selenium WebDriver)
- UV package manager (recommended) or pip

## Installation

### Using UV (recommended)

```bash
# Install UV if you haven't already
curl -LsSf https://astral.sh/uv/install.sh | sh

# Create virtual environment and install dependencies
uv venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
uv pip install -e .
```

### Using pip

```bash
# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

## Usage

Run the scraper:

```bash
python poker_scraper.py
```

The script will:
1. Open Chrome browser (visible by default, comment out headless mode in code if needed)
2. Navigate to pokerbattle.ai hand history page
3. Scrape hand data from the sidebar
4. Save results to `poker_history_full.json`

### Configuration

You can modify these variables in `poker_scraper.py`:
- `max_hands_to_scrape`: Limit the number of hands to scrape (default: 2 for debugging)
- Comment/uncomment `options.add_argument('--headless')` to run browser in background

## Output Format

The scraper generates a JSON file with structured hand data:

```json
[
  {
    "hand_id": "123",
    "summary": "Hand #123 summary...",
    "action_log": ["action lines..."],
    "community_cards": {
      "flop": ["9d", "Kh", "3s"],
      "turn": "7c",
      "river": "Ad"
    },
    "structured": {
      "blinds": [...],
      "pre_flop": {"actions": [...]},
      "flop": {"community_cards": [...], "actions": [...]},
      "turn": {"community_card": "7c", "actions": [...]},
      "river": {"community_card": "Ad", "actions": [...]}
    }
  }
]
```

## License

MIT
