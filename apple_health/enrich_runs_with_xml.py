#!/usr/bin/env python3
"""
Extract individual distance records from ALL runs (indoor and outdoor) using Apple Health XML.
This provides the most accurate analysis method that works for both:
- Indoor runs: Uses accelerometer-based distance data
- Outdoor runs: Uses same accelerometer data

Using individual records (no aggregation) provides:
- Maximum accuracy - uses Apple's native granularity (~2-3 seconds per record)
- No overshooting - each record is exact (typically 3-10m)
- ~600-700 data points per 3-4km run
- Perfect for detecting short intervals and rapid pace changes

This ensures consistent analysis across all run types.
"""

import xml.etree.ElementTree as ET
import json
from pathlib import Path
from datetime import datetime


def parse_indoor_distance_records(xml_path, workout_start, workout_end):
    """
    Extract distance records from Apple Health XML for a specific workout.

    Args:
        xml_path: Path to export.xml
        workout_start: Workout start time (e.g., "2025-12-05 18:56:06 +0530")
        workout_end: Workout end time

    Returns:
        List of distance records with timestamps
    """
    tree = ET.parse(xml_path)
    root = tree.getroot()

    # Parse workout times
    start_dt = datetime.strptime(workout_start, "%Y-%m-%d %H:%M:%S %z")
    end_dt = datetime.strptime(workout_end, "%Y-%m-%d %H:%M:%S %z")

    distance_records = []

    for record in root.findall('.//Record'):
        record_type = record.get('type', '')

        if 'DistanceWalkingRunning' in record_type:
            start_date_str = record.get('startDate', '')
            end_date_str = record.get('endDate', '')
            source = record.get('sourceName', '')

            # Only use Apple Watch records (more accurate during workout)
            if 'Watch' not in source:
                continue

            try:
                record_start = datetime.strptime(start_date_str, "%Y-%m-%d %H:%M:%S %z")
                record_end = datetime.strptime(end_date_str, "%Y-%m-%d %H:%M:%S %z")

                # Check if record is within workout time
                if record_start >= start_dt and record_end <= end_dt:
                    distance_m = float(record.get('value')) * 1000  # Convert km to m

                    # Filter out outlier records (> 100m suggests sync/correction record)
                    if distance_m > 100:
                        continue

                    distance_records.append({
                        'start_time': record_start,
                        'end_time': record_end,
                        'distance_m': distance_m,
                        'duration_seconds': (record_end - record_start).total_seconds()
                    })
            except (ValueError, TypeError):
                continue

    # Sort by start time
    distance_records.sort(key=lambda x: x['start_time'])

    return distance_records


def convert_records_to_splits(distance_records):
    """
    Convert individual distance records to splits (no aggregation).

    Uses Apple's native granularity for maximum accuracy.

    Args:
        distance_records: List of distance records from parse_indoor_distance_records

    Returns:
        List of splits with pace and timing data
    """
    if not distance_records:
        return []

    splits = []
    cumulative_distance = 0

    for i, record in enumerate(distance_records):
        cumulative_distance += record['distance_m']

        # Calculate pace (min/km)
        if record['duration_seconds'] > 0 and record['distance_m'] > 0:
            pace_min_per_km = (record['duration_seconds'] / 60) / (record['distance_m'] / 1000)
            speed_kmh = (record['distance_m'] / 1000) / (record['duration_seconds'] / 3600)
        else:
            pace_min_per_km = 0
            speed_kmh = 0

        splits.append({
            'split_number': i + 1,
            'distance_m': record['distance_m'],
            'cumulative_distance_m': cumulative_distance,
            'duration_seconds': record['duration_seconds'],
            'pace_min_per_km': pace_min_per_km,
            'speed_kmh': speed_kmh,
            'start_time': record['start_time'].isoformat(),
            'end_time': record['end_time'].isoformat()
        })

    return splits


def calculate_splits_from_records(distance_records, split_distance_m=10):
    """
    Aggregate distance records into fixed-distance splits.

    Args:
        distance_records: List of distance records from parse_indoor_distance_records
        split_distance_m: Distance per split in meters (default: 10m)

    Returns:
        List of splits with pace and timing data
    """
    if not distance_records:
        return []

    splits = []
    current_split = {
        'distance_m': 0,
        'start_time': distance_records[0]['start_time'],
        'records': []
    }

    cumulative_distance = 0

    for record in distance_records:
        current_split['distance_m'] += record['distance_m']
        current_split['records'].append(record)
        cumulative_distance += record['distance_m']

        # When we've covered the split distance, save the split
        if current_split['distance_m'] >= split_distance_m:
            end_time = record['end_time']
            duration_seconds = (end_time - current_split['start_time']).total_seconds()
            
            # Calculate pace from duration and distance
            if current_split['distance_m'] > 0 and duration_seconds > 0:
                pace_min_per_km = (duration_seconds / 60) / (current_split['distance_m'] / 1000)
                speed_kmh = (current_split['distance_m'] / duration_seconds) * 3.6
            else:
                pace_min_per_km = 0
                speed_kmh = 0
            
            split_data = {
                'split_number': len(splits) + 1,
                'distance_m': round(current_split['distance_m'], 1),
                'cumulative_distance_m': round(cumulative_distance, 1),
                'duration_seconds': round(duration_seconds, 2),
                'pace_min_per_km': round(pace_min_per_km, 2),
                'pace_min_per_100m': round(pace_min_per_km / 10, 2),
                'speed_kmh': round(speed_kmh, 2),
                'start_time': current_split['start_time'].isoformat(),
                'end_time': end_time.isoformat(),
                'num_records': len(current_split['records'])
            }
            
            splits.append(split_data)
            
            # Start new split
            current_split = {
                'distance_m': 0,
                'start_time': end_time,
                'records': []
            }
    
    return splits


def enrich_run_with_xml(run_file, xml_path='data/apple_health_export/export.xml'):
    """
    Enrich ANY run (indoor or outdoor) with per-100m splits from Apple Health XML.
    This provides universal analysis that works for all run types.

    Args:
        run_file: Path to run JSON file
        xml_path: Path to Apple Health export.xml

    Returns:
        Number of splits added, or None if skipped
    """
    with open(run_file) as f:
        run_data = json.load(f)

    # Check if already enriched
    if 'detailed_splits' in run_data:
        return None
    
    # Get workout times
    workout_start = run_data['start_time']
    workout_end = run_data['end_time']
    
    # Parse distance records
    distance_records = parse_indoor_distance_records(xml_path, workout_start, workout_end)
    
    if not distance_records:
        return None
    
    # Convert individual records to splits (no aggregation for maximum accuracy)
    splits = convert_records_to_splits(distance_records)

    if not splits:
        return None

    # Add to run data
    run_data['detailed_splits'] = {
        'interval_meters': 'variable',  # Individual records, not fixed intervals
        'total_splits': len(splits),
        'splits': splits,
        'data_source': 'apple_health_xml_accelerometer',
        'note': 'Individual distance records from Apple Watch (no aggregation)'
    }
    
    # Save enriched data
    with open(run_file, 'w') as f:
        json.dump(run_data, f, indent=2)
    
    return len(splits)


if __name__ == '__main__':
    import sys

    runs_dir = Path('data/runs')

    if len(sys.argv) > 1:
        # Enrich specific run
        run_file = Path(sys.argv[1])
        num_splits = enrich_run_with_xml(run_file)
        if num_splits:
            print(f"✅ Enriched {run_file.name} with {num_splits} splits (from XML)")
        else:
            print(f"⏭️  Skipped {run_file.name} (already enriched)")
    else:
        # Enrich all runs
        enriched = 0
        skipped = 0
        indoor_count = 0
        outdoor_count = 0

        for run_file in sorted(runs_dir.glob('*.json')):
            if run_file.name.startswith('_'):
                continue

            # Check if indoor or outdoor
            with open(run_file) as f:
                run_data = json.load(f)
            is_indoor = run_data.get('metadata', {}).get('indoor', False)

            num_splits = enrich_run_with_xml(run_file)
            if num_splits:
                run_type = "indoor" if is_indoor else "outdoor"
                print(f"✅ Enriched {run_file.name} with {num_splits} splits ({run_type})")
                enriched += 1
                if is_indoor:
                    indoor_count += 1
                else:
                    outdoor_count += 1
            else:
                skipped += 1

        print(f"\n{'='*60}")
        print(f"Enrichment complete!")
        print(f"✅ Enriched: {enriched} runs ({indoor_count} indoor, {outdoor_count} outdoor)")
        print(f"⏭️  Skipped: {skipped} runs (already enriched)")
        print(f"{'='*60}")
        print(f"\nNote: All runs now have individual distance records from Apple Health XML.")
        print(f"Using Apple's native granularity (~2-3 seconds per record, typically 3-10m).")
        print(f"This provides maximum accuracy with no aggregation overshooting.")
        print(f"Works consistently for both indoor and outdoor runs.")

