#!/usr/bin/env python3
"""
Parse Apple Health export.xml and extract running workouts.
Converts XML data into structured JSON format for analysis.
"""

import xml.etree.ElementTree as ET
import json
from datetime import datetime
from pathlib import Path
import re


def parse_datetime(date_str):
    """Parse Apple Health datetime format to ISO format."""
    # Format: "2024-11-24 16:43:47 +0530"
    try:
        # Remove timezone for simplicity, convert to UTC-aware later if needed
        dt = datetime.strptime(date_str.split('+')[0].strip(), "%Y-%m-%d %H:%M:%S")
        return dt.isoformat()
    except Exception as e:
        print(f"Error parsing date {date_str}: {e}")
        return date_str


def convert_pace(speed_kmh):
    """Convert speed in km/h to pace in min/km."""
    if speed_kmh == 0:
        return 0
    pace_min_per_km = 60 / speed_kmh
    return round(pace_min_per_km, 2)


def parse_workout(workout_elem):
    """Parse a single workout element into structured data."""
    # Only process running workouts
    if workout_elem.get('workoutActivityType') != 'HKWorkoutActivityTypeRunning':
        return None
    
    # Basic workout info
    workout_data = {
        'date': parse_datetime(workout_elem.get('startDate')),
        'start_time': workout_elem.get('startDate'),
        'end_time': workout_elem.get('endDate'),
        'duration_minutes': round(float(workout_elem.get('duration', 0)), 2),
        'source': workout_elem.get('sourceName'),
        'device': workout_elem.get('device', ''),
    }
    
    # Extract metadata
    metadata = {}
    for meta in workout_elem.findall('MetadataEntry'):
        key = meta.get('key')
        value = meta.get('value')
        
        if key == 'HKWeatherTemperature':
            # Extract temperature value
            temp_match = re.search(r'([\d.]+)', value)
            if temp_match:
                metadata['temperature_f'] = float(temp_match.group(1))
        elif key == 'HKWeatherHumidity':
            # Extract humidity percentage
            hum_match = re.search(r'(\d+)', value)
            if hum_match:
                metadata['humidity_percent'] = int(hum_match.group(1)) / 100
        elif key == 'HKIndoorWorkout':
            metadata['indoor'] = value == '1'
        elif key == 'HKElevationAscended':
            elev_match = re.search(r'([\d.]+)', value)
            if elev_match:
                metadata['elevation_gain_cm'] = float(elev_match.group(1))
        elif key == 'HKAverageMETs':
            mets_match = re.search(r'([\d.]+)', value)
            if mets_match:
                metadata['average_mets'] = float(mets_match.group(1))
    
    workout_data['metadata'] = metadata
    
    # Extract workout statistics
    stats = {}
    for stat in workout_elem.findall('WorkoutStatistics'):
        stat_type = stat.get('type')
        
        if stat_type == 'HKQuantityTypeIdentifierDistanceWalkingRunning':
            distance = float(stat.get('sum', 0))
            unit = stat.get('unit', 'km')
            stats['distance_km'] = distance if unit == 'km' else distance / 1000
        elif stat_type == 'HKQuantityTypeIdentifierRunningSpeed':
            avg_speed = float(stat.get('average', 0))
            max_speed = float(stat.get('maximum', 0))
            stats['average_speed_kmh'] = round(avg_speed, 2)
            stats['average_pace_min_per_km'] = convert_pace(avg_speed)
            stats['max_speed_kmh'] = round(max_speed, 2)
            stats['max_pace_min_per_km'] = convert_pace(max_speed)
        elif stat_type == 'HKQuantityTypeIdentifierActiveEnergyBurned':
            stats['calories_burned'] = round(float(stat.get('sum', 0)), 1)
        elif stat_type == 'HKQuantityTypeIdentifierStepCount':
            stats['step_count'] = int(float(stat.get('sum', 0)))
        elif stat_type == 'HKQuantityTypeIdentifierRunningPower':
            stats['avg_power_watts'] = round(float(stat.get('average', 0)), 1)
            stats['max_power_watts'] = round(float(stat.get('maximum', 0)), 1)
        elif stat_type == 'HKQuantityTypeIdentifierRunningStrideLength':
            stats['avg_stride_length_m'] = round(float(stat.get('average', 0)), 2)
        elif stat_type == 'HKQuantityTypeIdentifierRunningVerticalOscillation':
            stats['avg_vertical_oscillation_cm'] = round(float(stat.get('average', 0)), 2)
        elif stat_type == 'HKQuantityTypeIdentifierRunningGroundContactTime':
            stats['avg_ground_contact_time_ms'] = round(float(stat.get('average', 0)), 1)
    
    workout_data['stats'] = stats
    
    # Extract segments (splits)
    segments = []
    for event in workout_elem.findall('WorkoutEvent'):
        if event.get('type') == 'HKWorkoutEventTypeSegment':
            segments.append({
                'date': parse_datetime(event.get('date')),
                'duration_minutes': round(float(event.get('duration', 0)), 2)
            })
    
    if segments:
        workout_data['segments'] = segments
    
    # Check for route data
    route = workout_elem.find('WorkoutRoute')
    if route is not None:
        file_ref = route.find('FileReference')
        if file_ref is not None:
            workout_data['route_file'] = file_ref.get('path')
    
    return workout_data


def parse_apple_health_export(xml_file_path):
    """Parse the Apple Health export.xml file and extract running workouts."""
    print(f"Parsing {xml_file_path}...")
    
    tree = ET.parse(xml_file_path)
    root = tree.getroot()
    
    workouts = []
    for workout in root.findall('Workout'):
        workout_data = parse_workout(workout)
        if workout_data:
            workouts.append(workout_data)
    
    # Sort by date
    workouts.sort(key=lambda x: x['date'])
    
    print(f"Found {len(workouts)} running workouts")
    return workouts


def save_workouts(workouts, output_dir='data/runs'):
    """Save workouts to individual JSON files organized by date."""
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    
    for workout in workouts:
        # Create filename from date
        date_obj = datetime.fromisoformat(workout['date'])
        filename = f"{date_obj.strftime('%Y-%m-%d_%H-%M')}.json"
        filepath = output_path / filename
        
        with open(filepath, 'w') as f:
            json.dump(workout, f, indent=2)
    
    print(f"Saved {len(workouts)} workouts to {output_dir}/")
    
    # Also save a summary file
    summary_path = output_path / '_summary.json'
    summary = {
        'total_runs': len(workouts),
        'first_run': workouts[0]['date'] if workouts else None,
        'last_run': workouts[-1]['date'] if workouts else None,
        'total_distance_km': sum(w['stats'].get('distance_km', 0) for w in workouts),
        'total_duration_hours': sum(w['duration_minutes'] for w in workouts) / 60,
    }
    
    with open(summary_path, 'w') as f:
        json.dump(summary, f, indent=2)
    
    print(f"Summary saved to {summary_path}")


if __name__ == '__main__':
    # Parse the export
    xml_path = 'data/apple_health_export/export.xml'
    workouts = parse_apple_health_export(xml_path)
    
    # Save to JSON files
    save_workouts(workouts)
    
    print("\n✅ Import complete! Your running data is now in data/runs/")

