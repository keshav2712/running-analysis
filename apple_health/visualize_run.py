#!/usr/bin/env python3
"""
Create ASCII visualizations of running data.
Shows pace graphs, elevation profiles, and interval patterns.
"""

import json
from pathlib import Path


def create_pace_graph(splits, width=70, height=15):
    """Create ASCII graph of pace over distance."""
    if not splits:
        return "No splits data available"
    
    paces = [s['pace_min_per_km'] for s in splits]
    min_pace = min(paces)
    max_pace = max(paces)
    pace_range = max_pace - min_pace
    
    if pace_range == 0:
        pace_range = 1
    
    # Create graph
    graph = []
    graph.append(f"\nPace Graph (min/km) - {len(splits)} x 100m splits")
    graph.append(f"{'='*width}")
    
    # Y-axis labels and graph
    for row in range(height):
        pace_value = max_pace - (row * pace_range / (height - 1))
        
        # Y-axis label
        line = f"{pace_value:5.2f} |"
        
        # Plot points
        for i, split in enumerate(splits):
            col = int((i / len(splits)) * (width - 10))
            pace = split['pace_min_per_km']
            
            # Normalize pace to graph height
            normalized = (max_pace - pace) / pace_range
            row_position = int(normalized * (height - 1))
            
            if row == row_position:
                if len(line) <= col + 7:
                    line += ' ' * (col + 7 - len(line))
                    line += '*'
        
        graph.append(line)
    
    # X-axis
    graph.append(f"      +{'-'*(width-10)}")
    graph.append(f"      0m{' '*(width-20)}{splits[-1]['cumulative_distance_m']:.0f}m")
    graph.append(f"\nFastest: {min_pace:.2f} min/km | Slowest: {max_pace:.2f} min/km | Avg: {sum(paces)/len(paces):.2f} min/km")
    
    return '\n'.join(graph)


def create_elevation_profile(splits, width=70, height=10):
    """Create ASCII elevation profile."""
    if not splits:
        return "No elevation data available"
    
    elevations = [s.get('end_elevation_m', 0) for s in splits if s.get('end_elevation_m')]
    
    if not elevations or all(e == 0 for e in elevations):
        return "No elevation data available"
    
    min_elev = min(elevations)
    max_elev = max(elevations)
    elev_range = max_elev - min_elev
    
    if elev_range == 0:
        return "Flat terrain (no elevation change)"
    
    graph = []
    graph.append(f"\nElevation Profile (meters)")
    graph.append(f"{'='*width}")
    
    for row in range(height):
        elev_value = max_elev - (row * elev_range / (height - 1))
        line = f"{elev_value:6.1f} |"
        
        for i, split in enumerate(splits):
            if split.get('end_elevation_m'):
                col = int((i / len(splits)) * (width - 10))
                elev = split['end_elevation_m']
                
                normalized = (max_elev - elev) / elev_range
                row_position = int(normalized * (height - 1))
                
                if row == row_position:
                    if len(line) <= col + 8:
                        line += ' ' * (col + 8 - len(line))
                        line += '█'
        
        graph.append(line)
    
    graph.append(f"       +{'-'*(width-10)}")
    graph.append(f"       0m{' '*(width-20)}{splits[-1]['cumulative_distance_m']:.0f}m")
    graph.append(f"\nElevation gain: {sum(s.get('elevation_gain_m', 0) for s in splits):.1f}m")
    
    return '\n'.join(graph)


def visualize_run(run_file):
    """Create complete visualization of a run."""
    with open(run_file) as f:
        run_data = json.load(f)
    
    if 'detailed_splits' not in run_data:
        return "No detailed splits. Run enrich_runs_with_xml.py first."
    
    splits = run_data['detailed_splits']['splits']
    
    output = []
    output.append(f"\n{'='*70}")
    output.append(f"RUN VISUALIZATION: {run_data['date']}")
    output.append(f"{'='*70}")
    output.append(f"Distance: {run_data['stats'].get('distance_km', 0):.2f} km")
    output.append(f"Duration: {run_data['duration_minutes']:.1f} minutes")
    output.append(f"Overall Pace: {run_data['stats'].get('average_pace_min_per_km', 0):.2f} min/km")
    output.append(f"Calories: {run_data['stats'].get('calories_burned', 0):.0f} kcal")
    
    # Pace graph
    output.append(create_pace_graph(splits))
    
    # Elevation profile
    output.append(create_elevation_profile(splits))
    
    # Split summary
    output.append(f"\n{'='*70}")
    output.append("SPLIT SUMMARY (every 1km)")
    output.append(f"{'='*70}")
    
    km_splits = []
    current_km = {'distance': 0, 'time': 0, 'splits': []}
    
    for split in splits:
        current_km['distance'] += split['distance_m']
        current_km['time'] += split['duration_seconds']
        current_km['splits'].append(split)
        
        if current_km['distance'] >= 1000:
            pace = (current_km['time'] / 60) / (current_km['distance'] / 1000)
            km_splits.append({
                'km': len(km_splits) + 1,
                'distance': current_km['distance'],
                'time': current_km['time'],
                'pace': pace
            })
            current_km = {'distance': 0, 'time': 0, 'splits': []}
    
    # Add remaining distance
    if current_km['distance'] > 0:
        pace = (current_km['time'] / 60) / (current_km['distance'] / 1000)
        km_splits.append({
            'km': len(km_splits) + 1,
            'distance': current_km['distance'],
            'time': current_km['time'],
            'pace': pace
        })
    
    output.append(f"{'KM':<5} {'Distance':<12} {'Time':<12} {'Pace':<15}")
    output.append(f"{'-'*50}")
    
    for km in km_splits:
        output.append(f"{km['km']:<5} {km['distance']:.0f}m{'':<7} "
                     f"{km['time']:.0f}s{'':<7} {km['pace']:.2f} min/km")
    
    output.append(f"{'='*70}\n")
    
    return '\n'.join(output)


if __name__ == '__main__':
    import sys
    
    if len(sys.argv) < 2:
        print("Usage: python3 visualize_run.py <run_file>")
        print("Example: python3 visualize_run.py data/runs/2026-01-11_18-27.json")
    else:
        run_file = Path(sys.argv[1])
        print(visualize_run(run_file))

