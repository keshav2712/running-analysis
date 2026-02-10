# 🏃 Running Analytics

A personal running analytics toolkit that integrates data from **Strava** and **Apple Health** to provide insights, track progress, and support training goals.

## Features

### Strava Integration (`strava/`)
- **OAuth Authentication** - Secure token management with automatic refresh
- **Activity Fetching** - Retrieve runs, activities, laps, and streams
- **Smart Caching** - Reduces API calls with configurable TTL
- **Half Marathon Analysis** - Training plan generator and progress tracking
- **Suffer Score Analysis** - Analyze training intensity patterns

### Apple Health Integration (`apple_health/`)
- **Health Export Parser** - Convert Apple Health XML exports to structured data
- **Run Analysis** - Detailed statistics and insights from workout data
- **HIIT Analysis** - Analyze high-intensity interval training sessions
- **Run Visualization** - Generate visual representations of runs
- **CLI Interface** - Command-line tools for quick data queries

## Setup

### Prerequisites
- Python 3.8+
- Strava API credentials (for Strava features)
- Apple Health export (for Apple Health features)

### Installation

1. **Clone the repository**
   ```bash
   git clone https://github.com/yourusername/running.git
   cd running
   ```

2. **Create and activate virtual environment**
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

3. **Install dependencies**
   ```bash
   pip install requests  # Add other dependencies as needed
   ```

### Strava Setup

1. Create a Strava API application at https://www.strava.com/settings/api
2. Run the setup wizard:
   ```bash
   python -m strava.strava_api --setup
   ```
3. Follow the prompts to authorize and save your credentials

### Apple Health Setup

1. Export your health data from the Apple Health app on your iPhone
2. Place the `export.zip` in the `data/` directory
3. Run the parser:
   ```bash
   python -m apple_health.parse_apple_health
   ```

## Usage

### Strava CLI

```bash
# View recent runs
python -m strava.strava_api --runs 10

# Get detailed activity info
python -m strava.strava_api --activity 12345678

# View athlete statistics
python -m strava.strava_api --stats

# Cache management
python -m strava.strava_api --cache-stats
python -m strava.strava_api --clear-cache
```

### Apple Health CLI

```bash
# Overall running summary
python -m apple_health.running_cli summary

# Recent runs
python -m apple_health.running_cli recent 14

# Personal records
python -m apple_health.running_cli records

# Find runs by distance
python -m apple_health.running_cli distance 5 10
```

### Half Marathon Training

```bash
# Analyze current fitness and generate training plan
python -m strava.half_marathon_analysis
```

## Project Structure

```
running/
├── strava/                    # Strava API integration
│   ├── strava_api.py          # Main API client
│   ├── strava_cache.py        # Caching layer
│   ├── half_marathon_analysis.py
│   └── cache/                 # Cached API responses
├── apple_health/              # Apple Health integration
│   ├── parse_apple_health.py  # XML parser
│   ├── analyze_runs.py        # Run analysis
│   ├── running_cli.py         # CLI interface
│   └── visualize_run.py       # Visualization tools
├── data/                      # Personal data (gitignored)
│   ├── apple_health_export/   # Extracted health data
│   └── runs/                  # Parsed run data
└── AGENTS.md                  # AI coaching assistant config
```

## Privacy

This project handles personal health and fitness data. The `.gitignore` is configured to exclude:
- Apple Health exports and parsed data
- Strava API credentials and cached responses
- Any files in the `data/` directory

**Never commit personal health data to version control.**

## License

MIT License - See LICENSE file for details.

## Contributing

Contributions are welcome! Please ensure any PRs don't include personal data.

