"""
Strava API integration and analysis module.

This module contains tools for:
- Interacting with the Strava API
- Fetching and managing running data from Strava
- Half marathon training plan generation and analysis
"""

from .client import (
    StravaClient,
    format_pace,
    format_duration,
    format_activity,
    print_activities_table,
    setup_config,
)
from .analysis import (
    analyze_running_data,
    calculate_hr_zones,
    estimate_race_times,
    generate_training_plan,
)

