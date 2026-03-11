#!/usr/bin/env python3
"""
Suffer Score Trend Analysis
Analyzes Strava suffer score (Relative Effort) trends over a specified period.
"""

import json
from datetime import datetime, timedelta
from collections import defaultdict
from pathlib import Path
from typing import List, Dict, Optional
import statistics

from .client import StravaClient, format_pace, format_duration


def get_activities_in_date_range(client: StravaClient, days: int = 30) -> List[Dict]:
    """Fetch activities from the past N days."""
    after_timestamp = int((datetime.now() - timedelta(days=days)).timestamp())
    
    all_activities = []
    page = 1
    per_page = 50
    
    while True:
        activities = client.get_activities(per_page=per_page, page=page, after=after_timestamp)
        if not activities:
            break
        all_activities.extend(activities)
        page += 1
        if len(activities) < per_page:
            break
    
    return all_activities


def analyze_suffer_scores(activities: List[Dict]) -> Dict:
    """Analyze suffer score trends from activities."""
    # Filter activities with suffer scores (runs only)
    runs_with_suffer = [
        a for a in activities 
        if a.get('suffer_score') and a.get('sport_type') == 'Run'
    ]
    
    if not runs_with_suffer:
        return {'error': 'No runs with suffer scores found in the specified period'}
    
    # Sort by date
    runs_with_suffer.sort(key=lambda x: x['start_date_local'])
    
    # Extract suffer scores with dates
    suffer_data = []
    for run in runs_with_suffer:
        date = datetime.fromisoformat(run['start_date_local'].replace('Z', '+00:00'))
        suffer_data.append({
            'date': date.strftime('%Y-%m-%d'),
            'weekday': date.strftime('%A'),
            'name': run['name'],
            'suffer_score': run['suffer_score'],
            'distance_km': round(run['distance'] / 1000, 2),
            'duration_min': round(run['moving_time'] / 60, 1),
            'avg_hr': run.get('average_heartrate'),
            'max_hr': run.get('max_heartrate'),
        })
    
    # Calculate statistics
    scores = [d['suffer_score'] for d in suffer_data]
    
    # Weekly aggregation
    weekly_scores = defaultdict(list)
    for run in runs_with_suffer:
        date = datetime.fromisoformat(run['start_date_local'].replace('Z', '+00:00'))
        week_key = date.strftime('%Y-W%U')
        weekly_scores[week_key].append(run['suffer_score'])
    
    weekly_totals = {week: sum(scores) for week, scores in sorted(weekly_scores.items())}
    weekly_avgs = {week: round(statistics.mean(scores), 1) for week, scores in sorted(weekly_scores.items())}
    
    analysis = {
        'period_days': (datetime.now() - datetime.fromisoformat(
            runs_with_suffer[0]['start_date_local'].replace('Z', '+00:00')
        ).replace(tzinfo=None)).days + 1,
        'total_runs': len(runs_with_suffer),
        'total_suffer_score': sum(scores),
        'statistics': {
            'mean': round(statistics.mean(scores), 1),
            'median': round(statistics.median(scores), 1),
            'min': min(scores),
            'max': max(scores),
            'std_dev': round(statistics.stdev(scores), 1) if len(scores) > 1 else 0,
        },
        'weekly_totals': weekly_totals,
        'weekly_averages': weekly_avgs,
        'runs': suffer_data,
    }
    
    # Trend analysis (compare first half vs second half)
    mid = len(scores) // 2
    if mid > 0:
        first_half_avg = statistics.mean(scores[:mid])
        second_half_avg = statistics.mean(scores[mid:])
        trend_pct = ((second_half_avg - first_half_avg) / first_half_avg) * 100 if first_half_avg > 0 else 0
        analysis['trend'] = {
            'first_half_avg': round(first_half_avg, 1),
            'second_half_avg': round(second_half_avg, 1),
            'change_percent': round(trend_pct, 1),
            'direction': 'increasing' if trend_pct > 5 else 'decreasing' if trend_pct < -5 else 'stable'
        }
    
    return analysis


def print_suffer_score_report(analysis: Dict):
    """Print a formatted suffer score report."""
    if 'error' in analysis:
        print(f"❌ {analysis['error']}")
        return
    
    print("\n" + "=" * 60)
    print("💪 SUFFER SCORE TREND ANALYSIS")
    print("=" * 60)
    
    print(f"\n📅 Period: Last {analysis['period_days']} days")
    print(f"🏃 Total runs analyzed: {analysis['total_runs']}")
    print(f"🔥 Total suffer score: {analysis['total_suffer_score']}")
    
    stats = analysis['statistics']
    print(f"\n📊 STATISTICS")
    print("-" * 40)
    print(f"   Average: {stats['mean']}")
    print(f"   Median:  {stats['median']}")
    print(f"   Min:     {stats['min']}")
    print(f"   Max:     {stats['max']}")
    print(f"   Std Dev: {stats['std_dev']}")
    
    if 'trend' in analysis:
        trend = analysis['trend']
        arrow = "📈" if trend['direction'] == 'increasing' else "📉" if trend['direction'] == 'decreasing' else "➡️"
        print(f"\n{arrow} TREND: {trend['direction'].upper()}")
        print(f"   First half avg:  {trend['first_half_avg']}")
        print(f"   Second half avg: {trend['second_half_avg']}")
        print(f"   Change: {trend['change_percent']:+.1f}%")
    
    print(f"\n📆 WEEKLY TOTALS")
    print("-" * 40)
    for week, total in analysis['weekly_totals'].items():
        avg = analysis['weekly_averages'][week]
        print(f"   {week}: {total} total (avg: {avg})")
    
    print(f"\n🏃 INDIVIDUAL RUNS")
    print("-" * 40)
    for run in analysis['runs']:
        hr_info = f" | HR: {run['avg_hr']:.0f}" if run['avg_hr'] else ""
        print(f"   {run['date']} ({run['weekday'][:3]}): {run['suffer_score']:3} | "
              f"{run['distance_km']:.1f}km | {run['duration_min']:.0f}min{hr_info}")
        print(f"      └─ {run['name']}")


def main(days: int = 30):
    """Main function to run suffer score analysis."""
    print(f"🔍 Analyzing suffer score trends for the past {days} days...")
    
    client = StravaClient()
    activities = get_activities_in_date_range(client, days=days)
    
    print(f"✓ Found {len(activities)} activities")
    
    analysis = analyze_suffer_scores(activities)
    print_suffer_score_report(analysis)
    
    # Save to JSON
    output_path = Path(__file__).parent.parent / "data" / "output" / "suffer_score_analysis.json"
    with open(output_path, 'w') as f:
        json.dump(analysis, f, indent=2, default=str)
    print(f"\n✓ Full analysis saved to {output_path}")
    
    return analysis


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description="Analyze Strava suffer score trends")
    parser.add_argument('--days', '-d', type=int, default=30, help="Number of days to analyze (default: 30)")
    args = parser.parse_args()
    
    main(days=args.days)

