"""
Apple Health data parsing and analysis module.

This module contains tools for:
- Parsing Apple Health export.xml files
- Converting health export JSON to run data format
- Enriching runs with detailed splits from XML
- Analyzing running data
- Detecting and analyzing HIIT workouts
- Visualizing run data
"""

from .parse_apple_health import (
    parse_apple_health_export,
    parse_workout,
    save_workouts,
)
from .convert_health_export import convert_health_export_to_run_data
from .enrich_runs_with_xml import (
    parse_indoor_distance_records,
    convert_records_to_splits,
    calculate_splits_from_records,
    enrich_run_with_xml,
)
from .analyze_runs import RunningAnalyzer
from .analyze_hiit import (
    detect_hiit_workout,
    analyze_hiit_intervals,
    get_hiit_summary,
    find_all_hiit_workouts,
)
from .visualize_run import (
    create_pace_graph,
    create_elevation_profile,
    visualize_run,
)

