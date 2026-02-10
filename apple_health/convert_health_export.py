#!/usr/bin/env python3
"""
Convert Apple Health export JSON to our run data format.

This handles the JSON format that iPhone Shortcuts exports from Health app.
"""

import json
import sys
from datetime import datetime
from pathlib import Path


def convert_health_export_to_run_data(health_export):
    """
    Convert Apple Health export JSON to our run data format.
    
    Args:
        health_export: Dict from Apple Health export
    
    Returns:
        Dict in our run data format
    """
    # Extract workout data
    # Note: The exact structure depends on what iPhone Shortcuts exports
    # This is a template - we'll need to adjust based on actual export format
    
    workout = health_export
    
    # Parse times
    start_time = workout.get('startDate') or workout.get('start_time')
    end_time = workout.get('endDate') or workout.get('end_time')
    
    # Calculate duration
    if start_time and end_time:
        start_dt = datetime.fromisoformat(start_time.replace('Z', '+00:00'))
        end_dt = datetime.fromisoformat(end_time.replace('Z', '+00:00'))
        duration_minutes = (end_dt - start_dt).total_seconds() / 60
    else:
        duration_minutes = workout.get('duration', 0)
    
    # Extract distance (might be in different units)
    distance_km = workout.get('totalDistance', 0)
    if distance_km > 100:  # Probably in meters
        distance_km = distance_km / 1000
    
    # Build our format
    run_data = {
        'start_time': start_time,
        'end_time': end_time,
        'duration_minutes': duration_minutes,
        'workout_type': workout.get('workoutActivityType', 'Running'),
        'source': 'iPhone Shortcut',
        'stats': {
            'distance_km': distance_km,
            'avg_heart_rate': workout.get('averageHeartRate'),
            'max_heart_rate': workout.get('maxHeartRate'),
            'active_calories': workout.get('activeEnergyBurned'),
            'total_calories': workout.get('totalEnergyBurned'),
        },
        'metadata': {
            'device': workout.get('sourceName', 'Apple Watch'),
            'indoor': workout.get('indoor', False),
        }
    }
    
    # Remove None values
    run_data['stats'] = {k: v for k, v in run_data['stats'].items() if v is not None}
    
    return run_data


def main():
    """Convert a Health export file."""
    if len(sys.argv) < 2:
        print("Usage: python3 convert_health_export.py <health_export.json>")
        sys.exit(1)
    
    input_file = Path(sys.argv[1])
    
    if not input_file.exists():
        print(f"Error: File not found: {input_file}")
        sys.exit(1)
    
    # Read input
    with open(input_file) as f:
        health_export = json.load(f)
    
    # Convert
    run_data = convert_health_export_to_run_data(health_export)
    
    # Generate output filename
    start_time = run_data['start_time']
    try:
        dt = datetime.fromisoformat(start_time.replace('Z', '+00:00'))
        filename = dt.strftime("%Y-%m-%d_%H-%M.json")
    except:
        filename = f"run_{datetime.now().strftime('%Y-%m-%d_%H-%M')}.json"
    
    # Save
    output_dir = Path('data/runs')
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / filename
    
    with open(output_path, 'w') as f:
        json.dump(run_data, f, indent=2)
    
    print(f"✅ Converted: {input_file.name} → {output_path}")
    print(f"   Distance: {run_data['stats']['distance_km']:.2f} km")
    print(f"   Duration: {run_data['duration_minutes']:.1f} min")


if __name__ == '__main__':
    main()

