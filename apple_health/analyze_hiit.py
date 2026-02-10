#!/usr/bin/env python3
"""
Analyze HIIT (High-Intensity Interval Training) workouts.
Detects intervals, analyzes pace variations, and provides coaching insights.
"""

import json
from pathlib import Path
import statistics


def detect_hiit_workout(run_data, pace_std_threshold=2.5, pace_range_threshold=10.0):
    """
    Detect if a run is a HIIT workout based on pace variations.

    HIIT workouts have dramatic pace changes between fast intervals and recovery periods.
    Steady-state runs have natural variation from hills/fatigue but much less extreme.

    Args:
        run_data: Run data with detailed_splits
        pace_std_threshold: Min standard deviation (min/km) to consider HIIT (default: 2.5)
        pace_range_threshold: Min pace range (min/km) to consider HIIT (default: 10.0)

    Returns:
        True if HIIT detected, False otherwise

    Detection criteria:
        - Standard deviation > 2.5 min/km (indicates dramatic pace swings)
        - OR pace range > 10.0 min/km (indicates very slow recovery periods)
        - Typical HIIT: std dev 3-8 min/km, range 15-40 min/km
        - Typical steady run: std dev 0.5-1.5 min/km, range 2-6 min/km
    """
    if 'detailed_splits' not in run_data:
        return False

    splits = run_data['detailed_splits']['splits']
    if len(splits) < 10:  # Need enough data
        return False

    paces = [s['pace_min_per_km'] for s in splits if s['pace_min_per_km'] > 0]
    if not paces:
        return False

    # Check for significant pace variation
    pace_std = statistics.stdev(paces)
    pace_range = max(paces) - min(paces)

    # HIIT typically has VERY high pace variation due to recovery periods
    # Steady runs have natural variation but much less extreme
    return pace_std > pace_std_threshold or pace_range > pace_range_threshold


def analyze_hiit_intervals(run_data, min_fast_pace=7.0, max_fast_pace=5.0):
    """
    Analyze HIIT intervals by detecting fast and slow segments.
    
    Args:
        run_data: Run data with detailed_splits
        min_fast_pace: Slowest pace to consider "fast" (min/km)
        max_fast_pace: Fastest pace to consider "fast" (min/km)
    """
    if 'detailed_splits' not in run_data:
        return None
    
    splits = run_data['detailed_splits']['splits']
    
    # Calculate median pace to distinguish fast vs recovery
    paces = [s['pace_min_per_km'] for s in splits if s['pace_min_per_km'] > 0]
    median_pace = statistics.median(paces)
    
    # Identify fast intervals (below median pace)
    intervals = []
    current_interval = None
    
    for split in splits:
        pace = split['pace_min_per_km']
        
        # Fast segment
        if pace < median_pace and pace > max_fast_pace:
            if current_interval is None:
                current_interval = {
                    'type': 'fast',
                    'splits': [],
                    'start_split': split['split_number']
                }
            current_interval['splits'].append(split)
        
        # Recovery or slow segment
        else:
            if current_interval is not None and current_interval['type'] == 'fast':
                # Save the fast interval
                if len(current_interval['splits']) >= 2:  # At least 200m
                    intervals.append(current_interval)
                current_interval = None
    
    # Add last interval if exists
    if current_interval is not None and len(current_interval['splits']) >= 2:
        intervals.append(current_interval)
    
    # Calculate interval statistics
    interval_stats = []
    for i, interval in enumerate(intervals):
        total_distance = sum(s['distance_m'] for s in interval['splits'])
        total_time = sum(s['duration_seconds'] for s in interval['splits'])
        avg_pace = sum(s['pace_min_per_km'] for s in interval['splits']) / len(interval['splits'])
        
        interval_stats.append({
            'interval_number': i + 1,
            'distance_m': round(total_distance, 1),
            'duration_seconds': round(total_time, 1),
            'avg_pace_min_per_km': round(avg_pace, 2),
            'num_splits': len(interval['splits']),
            'start_split': interval['start_split']
        })
    
    return {
        'is_hiit': len(interval_stats) >= 3,
        'num_intervals': len(interval_stats),
        'intervals': interval_stats,
        'median_pace': round(median_pace, 2)
    }


def get_hiit_summary(run_file):
    """Get HIIT analysis summary for a run."""
    with open(run_file) as f:
        run_data = json.load(f)
    
    if 'detailed_splits' not in run_data:
        return {"error": "No detailed splits. Run enrich_runs_with_xml.py first."}
    
    is_hiit = detect_hiit_workout(run_data)
    
    if not is_hiit:
        return {
            "is_hiit": False,
            "message": "This appears to be a steady-state run, not HIIT"
        }
    
    analysis = analyze_hiit_intervals(run_data)
    
    return {
        "is_hiit": True,
        "date": run_data['date'],
        "total_distance_km": run_data['stats'].get('distance_km', 0),
        "overall_pace": run_data['stats'].get('average_pace_min_per_km', 0),
        "analysis": analysis
    }


def find_all_hiit_workouts(runs_dir='data/runs'):
    """Find all HIIT workouts in the runs directory."""
    runs_path = Path(runs_dir)
    hiit_workouts = []
    
    for run_file in sorted(runs_path.glob('*.json')):
        if run_file.name.startswith('_'):
            continue
        
        with open(run_file) as f:
            run_data = json.load(f)
        
        if detect_hiit_workout(run_data):
            analysis = analyze_hiit_intervals(run_data)
            hiit_workouts.append({
                'file': run_file.name,
                'date': run_data['date'],
                'distance_km': run_data['stats'].get('distance_km', 0),
                'num_intervals': analysis['num_intervals'] if analysis else 0
            })
    
    return hiit_workouts


def display_hiit_analysis(run_file):
    """Display detailed HIIT analysis for a run."""
    summary = get_hiit_summary(run_file)
    
    if not summary.get('is_hiit'):
        print(summary.get('message', 'Not a HIIT workout'))
        return
    
    print(f"\n{'='*70}")
    print(f"HIIT WORKOUT ANALYSIS")
    print(f"{'='*70}")
    print(f"Date: {summary['date']}")
    print(f"Total Distance: {summary['total_distance_km']:.2f} km")
    print(f"Overall Pace: {summary['overall_pace']:.2f} min/km")
    
    analysis = summary['analysis']
    print(f"\nMedian Pace: {analysis['median_pace']:.2f} min/km")
    print(f"Detected Intervals: {analysis['num_intervals']}")
    
    print(f"\n{'Interval':<10} {'Distance':<12} {'Time':<12} {'Pace':<15} {'Splits':<10}")
    print(f"{'-'*70}")
    
    for interval in analysis['intervals']:
        print(f"{interval['interval_number']:<10} "
              f"{interval['distance_m']:.0f}m{'':<7} "
              f"{interval['duration_seconds']:.1f}s{'':<7} "
              f"{interval['avg_pace_min_per_km']:.2f} min/km{'':<5} "
              f"{interval['num_splits']} x 100m")
    
    print(f"\n{'='*70}")


if __name__ == '__main__':
    import sys
    
    if len(sys.argv) > 1:
        # Analyze specific run
        run_file = Path(sys.argv[1])
        display_hiit_analysis(run_file)
    else:
        # Find all HIIT workouts
        print("Searching for HIIT workouts...")
        hiit_workouts = find_all_hiit_workouts()
        
        if not hiit_workouts:
            print("No HIIT workouts detected.")
        else:
            print(f"\nFound {len(hiit_workouts)} HIIT workouts:")
            print(f"\n{'Date':<20} {'Distance':<12} {'Intervals':<12} {'File':<30}")
            print(f"{'-'*80}")
            for workout in hiit_workouts:
                print(f"{workout['date']:<20} {workout['distance_km']:.2f} km{'':<6} "
                      f"{workout['num_intervals']:<12} {workout['file']:<30}")

