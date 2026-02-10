#!/usr/bin/env python3
"""
Command-line interface for running data analysis.
Makes it easy to query and analyze your running data.
"""

import sys
import json
from .analyze_runs import RunningAnalyzer


def print_json(data):
    """Pretty print JSON data."""
    print(json.dumps(data, indent=2))


def main():
    analyzer = RunningAnalyzer()
    
    if len(sys.argv) < 2:
        print("Running Data Analysis CLI")
        print("\nUsage: python running_cli.py <command> [args]")
        print("\nCommands:")
        print("  summary              - Overall running statistics")
        print("  recent [days]        - Recent runs (default: 7 days)")
        print("  weekly               - Weekly summary")
        print("  records              - Personal records")
        print("  pace                 - Pace progression over time")
        print("  distance <min> <max> - Find runs by distance range")
        print("\nExamples:")
        print("  python running_cli.py summary")
        print("  python running_cli.py recent 14")
        print("  python running_cli.py distance 3 5")
        return
    
    command = sys.argv[1].lower()
    
    if command == 'summary':
        print("\n=== Overall Running Summary ===")
        print_json(analyzer.get_summary())
    
    elif command == 'recent':
        days = int(sys.argv[2]) if len(sys.argv) > 2 else 7
        print(f"\n=== Recent Runs (Last {days} Days) ===")
        print_json(analyzer.get_recent_runs(days))
    
    elif command == 'weekly':
        print("\n=== Weekly Summary ===")
        print_json(analyzer.get_weekly_summary())
    
    elif command == 'records':
        print("\n=== Personal Records ===")
        print_json(analyzer.get_personal_records())
    
    elif command == 'pace':
        print("\n=== Pace Progression ===")
        print_json(analyzer.get_pace_progression())
    
    elif command == 'distance':
        if len(sys.argv) < 4:
            print("Usage: python running_cli.py distance <min_km> <max_km>")
            return
        
        min_km = float(sys.argv[2])
        max_km = float(sys.argv[3])
        print(f"\n=== Runs between {min_km}km and {max_km}km ===")
        print_json(analyzer.find_runs_by_distance(min_km, max_km))
    
    else:
        print(f"Unknown command: {command}")
        print("Run 'python running_cli.py' for help")


if __name__ == '__main__':
    main()

