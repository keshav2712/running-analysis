#!/usr/bin/env python3
"""
Analyze running data from parsed Apple Health workouts.
Provides various analysis functions for running insights.
"""

import json
from pathlib import Path
from datetime import datetime, timedelta
from collections import defaultdict
import statistics


class RunningAnalyzer:
    """Analyze running workouts and provide insights."""
    
    def __init__(self, runs_dir='data/runs'):
        self.runs_dir = Path(runs_dir)
        self.runs = self._load_runs()
    
    def _load_runs(self):
        """Load all run data from JSON files."""
        runs = []
        if not self.runs_dir.exists():
            print(f"Warning: {self.runs_dir} does not exist")
            return runs
        
        for json_file in sorted(self.runs_dir.glob('*.json')):
            if json_file.name.startswith('_'):
                continue  # Skip summary files
            
            with open(json_file) as f:
                run = json.load(f)
                run['_file'] = json_file.name
                runs.append(run)
        
        print(f"Loaded {len(runs)} runs")
        return runs
    
    def get_summary(self):
        """Get overall running summary statistics."""
        if not self.runs:
            return {"error": "No runs found"}
        
        total_distance = sum(r['stats'].get('distance_km', 0) for r in self.runs)
        total_duration = sum(r['duration_minutes'] for r in self.runs)
        
        paces = [r['stats'].get('average_pace_min_per_km', 0) 
                for r in self.runs if r['stats'].get('average_pace_min_per_km', 0) > 0]
        
        return {
            'total_runs': len(self.runs),
            'total_distance_km': round(total_distance, 2),
            'total_duration_hours': round(total_duration / 60, 2),
            'average_distance_km': round(total_distance / len(self.runs), 2),
            'average_pace_min_per_km': round(statistics.mean(paces), 2) if paces else 0,
            'fastest_pace_min_per_km': round(min(paces), 2) if paces else 0,
            'slowest_pace_min_per_km': round(max(paces), 2) if paces else 0,
            'first_run_date': self.runs[0]['date'],
            'last_run_date': self.runs[-1]['date'],
        }
    
    def get_recent_runs(self, days=7):
        """Get runs from the last N days."""
        cutoff = datetime.now() - timedelta(days=days)
        recent = [r for r in self.runs 
                 if datetime.fromisoformat(r['date']) >= cutoff]
        
        if not recent:
            return {"message": f"No runs in the last {days} days"}
        
        total_distance = sum(r['stats'].get('distance_km', 0) for r in recent)
        avg_pace = statistics.mean([r['stats'].get('average_pace_min_per_km', 0) 
                                   for r in recent 
                                   if r['stats'].get('average_pace_min_per_km', 0) > 0])
        
        return {
            'period': f'Last {days} days',
            'run_count': len(recent),
            'total_distance_km': round(total_distance, 2),
            'average_pace_min_per_km': round(avg_pace, 2),
            'runs': [self._format_run_summary(r) for r in recent]
        }
    
    def get_weekly_summary(self):
        """Get weekly running summary."""
        weeks = defaultdict(lambda: {'runs': [], 'distance': 0, 'duration': 0})
        
        for run in self.runs:
            date = datetime.fromisoformat(run['date'])
            week_key = date.strftime('%Y-W%U')  # Year-Week format
            
            weeks[week_key]['runs'].append(run)
            weeks[week_key]['distance'] += run['stats'].get('distance_km', 0)
            weeks[week_key]['duration'] += run['duration_minutes']
        
        weekly_data = []
        for week, data in sorted(weeks.items()):
            paces = [r['stats'].get('average_pace_min_per_km', 0) 
                    for r in data['runs'] 
                    if r['stats'].get('average_pace_min_per_km', 0) > 0]
            
            weekly_data.append({
                'week': week,
                'run_count': len(data['runs']),
                'total_distance_km': round(data['distance'], 2),
                'total_duration_hours': round(data['duration'] / 60, 2),
                'average_pace_min_per_km': round(statistics.mean(paces), 2) if paces else 0
            })
        
        return weekly_data
    
    def get_personal_records(self):
        """Get personal records (fastest pace, longest run, etc.)."""
        if not self.runs:
            return {"error": "No runs found"}
        
        # Longest run
        longest = max(self.runs, key=lambda r: r['stats'].get('distance_km', 0))
        
        # Fastest pace
        runs_with_pace = [r for r in self.runs if r['stats'].get('average_pace_min_per_km', 0) > 0]
        fastest = min(runs_with_pace, key=lambda r: r['stats']['average_pace_min_per_km']) if runs_with_pace else None
        
        # Most calories
        most_calories = max(self.runs, key=lambda r: r['stats'].get('calories_burned', 0))
        
        return {
            'longest_run': {
                'distance_km': longest['stats'].get('distance_km', 0),
                'date': longest['date'],
                'duration_minutes': longest['duration_minutes']
            },
            'fastest_pace': {
                'pace_min_per_km': fastest['stats']['average_pace_min_per_km'],
                'date': fastest['date'],
                'distance_km': fastest['stats'].get('distance_km', 0)
            } if fastest else None,
            'most_calories': {
                'calories': most_calories['stats'].get('calories_burned', 0),
                'date': most_calories['date'],
                'distance_km': most_calories['stats'].get('distance_km', 0)
            }
        }
    
    def get_pace_progression(self):
        """Analyze pace progression over time."""
        pace_data = []
        
        for run in self.runs:
            pace = run['stats'].get('average_pace_min_per_km', 0)
            if pace > 0:
                pace_data.append({
                    'date': run['date'],
                    'pace_min_per_km': pace,
                    'distance_km': run['stats'].get('distance_km', 0)
                })
        
        return pace_data
    
    def _format_run_summary(self, run):
        """Format a run for display."""
        return {
            'date': run['date'],
            'distance_km': run['stats'].get('distance_km', 0),
            'duration_minutes': run['duration_minutes'],
            'pace_min_per_km': run['stats'].get('average_pace_min_per_km', 0),
            'calories': run['stats'].get('calories_burned', 0)
        }
    
    def find_runs_by_distance(self, min_km=None, max_km=None):
        """Find runs within a distance range."""
        filtered = self.runs
        
        if min_km:
            filtered = [r for r in filtered if r['stats'].get('distance_km', 0) >= min_km]
        if max_km:
            filtered = [r for r in filtered if r['stats'].get('distance_km', 0) <= max_km]
        
        return [self._format_run_summary(r) for r in filtered]


if __name__ == '__main__':
    analyzer = RunningAnalyzer()
    
    print("\n=== Overall Summary ===")
    print(json.dumps(analyzer.get_summary(), indent=2))
    
    print("\n=== Last 7 Days ===")
    print(json.dumps(analyzer.get_recent_runs(7), indent=2))
    
    print("\n=== Personal Records ===")
    print(json.dumps(analyzer.get_personal_records(), indent=2))

