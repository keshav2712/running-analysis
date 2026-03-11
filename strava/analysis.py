#!/usr/bin/env python3
"""
Half Marathon Training Plan Generator
Analyzes Strava running data and creates a personalized 6-month training plan.
"""

import json
from datetime import datetime, timedelta
from collections import defaultdict
from pathlib import Path
from .client import StravaClient, format_pace, format_duration
import statistics


def analyze_running_data():
    """Fetch and analyze all running data from Strava."""
    client = StravaClient()
    
    print("🏃 Fetching your running data from Strava...")
    runs = client.get_runs(limit=100)
    stats = client.get_athlete_stats()
    
    print(f"✓ Found {len(runs)} runs\n")
    
    # Filter runs with heart rate data
    runs_with_hr = [r for r in runs if r.get('average_heartrate')]
    
    analysis = {
        'total_runs': len(runs),
        'runs_with_hr': len(runs_with_hr),
        'stats': stats,
        'runs': runs
    }
    
    # Calculate key metrics
    distances = [r['distance'] / 1000 for r in runs]
    paces = [1000 / r['average_speed'] / 60 for r in runs if r.get('average_speed', 0) > 0]
    heart_rates = [r['average_heartrate'] for r in runs_with_hr]
    max_heart_rates = [r['max_heartrate'] for r in runs_with_hr if r.get('max_heartrate')]
    
    analysis['metrics'] = {
        'avg_distance_km': round(statistics.mean(distances), 2),
        'max_distance_km': round(max(distances), 2),
        'min_distance_km': round(min(distances), 2),
        'avg_pace_min_per_km': round(statistics.mean(paces), 2),
        'fastest_pace_min_per_km': round(min(paces), 2),
        'slowest_pace_min_per_km': round(max(paces), 2),
        'avg_heart_rate': round(statistics.mean(heart_rates), 1) if heart_rates else None,
        'max_heart_rate_observed': max(max_heart_rates) if max_heart_rates else None,
    }
    
    # Weekly volume analysis
    weekly_volume = defaultdict(lambda: {'distance': 0, 'runs': 0, 'time': 0})
    for run in runs:
        date = datetime.fromisoformat(run['start_date_local'].replace('Z', '+00:00'))
        week_key = date.strftime('%Y-W%U')
        weekly_volume[week_key]['distance'] += run['distance'] / 1000
        weekly_volume[week_key]['runs'] += 1
        weekly_volume[week_key]['time'] += run['moving_time'] / 60
    
    recent_weeks = sorted(weekly_volume.keys())[-8:]
    recent_weekly_distances = [weekly_volume[w]['distance'] for w in recent_weeks]
    
    analysis['weekly'] = {
        'avg_weekly_distance_km': round(statistics.mean(recent_weekly_distances), 2) if recent_weekly_distances else 0,
        'max_weekly_distance_km': round(max(recent_weekly_distances), 2) if recent_weekly_distances else 0,
        'avg_runs_per_week': round(statistics.mean([weekly_volume[w]['runs'] for w in recent_weeks]), 1) if recent_weeks else 0,
    }
    
    # Heart rate zone analysis
    if heart_rates and max_heart_rates:
        estimated_max_hr = max(max_heart_rates)
        analysis['heart_rate_zones'] = calculate_hr_zones(estimated_max_hr)
        analysis['estimated_max_hr'] = estimated_max_hr
        
        # Categorize runs by intensity
        easy_runs = [r for r in runs_with_hr if r['average_heartrate'] < estimated_max_hr * 0.75]
        tempo_runs = [r for r in runs_with_hr if estimated_max_hr * 0.75 <= r['average_heartrate'] < estimated_max_hr * 0.85]
        hard_runs = [r for r in runs_with_hr if r['average_heartrate'] >= estimated_max_hr * 0.85]
        
        analysis['intensity_distribution'] = {
            'easy_runs': len(easy_runs),
            'tempo_runs': len(tempo_runs),
            'hard_runs': len(hard_runs),
            'easy_percentage': round(len(easy_runs) / len(runs_with_hr) * 100, 1),
        }
    
    # Long run analysis
    long_runs = [r for r in runs if r['distance'] / 1000 >= 8]
    analysis['long_runs'] = {
        'count': len(long_runs),
        'max_distance_km': round(max([r['distance'] / 1000 for r in long_runs]), 2) if long_runs else 0,
        'avg_pace_long_runs': round(statistics.mean([1000 / r['average_speed'] / 60 for r in long_runs if r.get('average_speed', 0) > 0]), 2) if long_runs else 0,
    }
    
    return analysis


def calculate_hr_zones(max_hr):
    """Calculate heart rate training zones."""
    return {
        'zone1_recovery': {'min': int(max_hr * 0.50), 'max': int(max_hr * 0.60), 'description': 'Recovery/Warm-up'},
        'zone2_easy': {'min': int(max_hr * 0.60), 'max': int(max_hr * 0.70), 'description': 'Easy/Aerobic Base'},
        'zone3_aerobic': {'min': int(max_hr * 0.70), 'max': int(max_hr * 0.80), 'description': 'Aerobic/Marathon Pace'},
        'zone4_threshold': {'min': int(max_hr * 0.80), 'max': int(max_hr * 0.90), 'description': 'Threshold/Tempo'},
        'zone5_vo2max': {'min': int(max_hr * 0.90), 'max': max_hr, 'description': 'VO2 Max/Speed'},
    }


def estimate_race_times(analysis):
    """Estimate race times based on current fitness."""
    # Use recent 5K and 10K performances to estimate
    runs = analysis['runs']
    
    # Find best recent 5K-ish runs (4.5-5.5km)
    runs_5k = [r for r in runs if 4.5 <= r['distance'] / 1000 <= 5.5]
    runs_10k = [r for r in runs if 9.5 <= r['distance'] / 1000 <= 10.5]
    
    estimates = {}
    
    if runs_5k:
        best_5k = min(runs_5k, key=lambda r: r['moving_time'] / r['distance'])
        pace_5k = best_5k['moving_time'] / (best_5k['distance'] / 1000)  # sec/km
        estimates['5k_pace_sec_per_km'] = pace_5k
        estimates['5k_time_estimate'] = pace_5k * 5
        # Riegel formula: T2 = T1 * (D2/D1)^1.06
        estimates['half_marathon_estimate'] = estimates['5k_time_estimate'] * (21.1 / 5) ** 1.06
    
    if runs_10k:
        best_10k = min(runs_10k, key=lambda r: r['moving_time'] / r['distance'])
        pace_10k = best_10k['moving_time'] / (best_10k['distance'] / 1000)
        estimates['10k_pace_sec_per_km'] = pace_10k
        estimates['10k_time_estimate'] = pace_10k * 10
        estimates['half_marathon_from_10k'] = estimates['10k_time_estimate'] * (21.1 / 10) ** 1.06
    
    return estimates


def generate_training_plan(analysis, race_date=None):
    """Generate a personalized half marathon training plan."""
    if race_date is None:
        race_date = datetime.now() + timedelta(weeks=26)  # 6 months from now

    weeks_until_race = (race_date - datetime.now()).days // 7

    # Current fitness assessment
    current_weekly_km = analysis['weekly']['avg_weekly_distance_km']
    max_long_run = analysis['long_runs']['max_distance_km']
    avg_pace = analysis['metrics']['avg_pace_min_per_km']

    # Training paces based on current fitness
    easy_pace = avg_pace + 1.0  # Easy runs 1 min/km slower
    tempo_pace = avg_pace - 0.5  # Tempo runs slightly faster
    long_run_pace = avg_pace + 0.5  # Long runs slightly slower

    plan = {
        'race_date': race_date.strftime('%Y-%m-%d'),
        'weeks_until_race': weeks_until_race,
        'current_fitness': {
            'weekly_volume_km': current_weekly_km,
            'longest_run_km': max_long_run,
            'avg_pace_min_per_km': avg_pace,
        },
        'training_paces': {
            'easy_pace': f"{int(easy_pace)}:{int((easy_pace % 1) * 60):02d}/km",
            'tempo_pace': f"{int(tempo_pace)}:{int((tempo_pace % 1) * 60):02d}/km",
            'long_run_pace': f"{int(long_run_pace)}:{int((long_run_pace % 1) * 60):02d}/km",
            'race_pace_target': f"{int(avg_pace)}:{int((avg_pace % 1) * 60):02d}/km",
        },
        'phases': [],
        'weekly_schedule': []
    }

    # Phase 1: Base Building (Weeks 1-8)
    plan['phases'].append({
        'name': 'Base Building',
        'weeks': '1-8',
        'focus': 'Build aerobic base, increase weekly mileage gradually',
        'weekly_increase': '10% per week',
        'long_run_target': '12-14 km by end of phase',
    })

    # Phase 2: Build Phase (Weeks 9-16)
    plan['phases'].append({
        'name': 'Build Phase',
        'weeks': '9-16',
        'focus': 'Introduce tempo runs, increase long run distance',
        'long_run_target': '16-18 km by end of phase',
    })

    # Phase 3: Peak Phase (Weeks 17-22)
    plan['phases'].append({
        'name': 'Peak Phase',
        'weeks': '17-22',
        'focus': 'Race-specific workouts, peak long runs',
        'long_run_target': '18-20 km',
    })

    # Phase 4: Taper (Weeks 23-26)
    plan['phases'].append({
        'name': 'Taper',
        'weeks': '23-26',
        'focus': 'Reduce volume, maintain intensity, rest for race',
        'volume_reduction': '40-60% reduction',
    })

    return plan


def print_analysis_report(analysis, estimates, plan):
    """Print a comprehensive analysis report."""
    print("\n" + "="*70)
    print("🏃 HALF MARATHON TRAINING ANALYSIS & PLAN")
    print("="*70)

    print("\n📊 CURRENT FITNESS ASSESSMENT")
    print("-"*40)
    m = analysis['metrics']
    print(f"  Total runs analyzed: {analysis['total_runs']}")
    print(f"  Runs with HR data: {analysis['runs_with_hr']}")
    print(f"  Average distance: {m['avg_distance_km']} km")
    print(f"  Longest run: {m['max_distance_km']} km")
    print(f"  Average pace: {m['avg_pace_min_per_km']:.2f} min/km")
    print(f"  Fastest pace: {m['fastest_pace_min_per_km']:.2f} min/km")

    print("\n❤️ HEART RATE ANALYSIS")
    print("-"*40)
    if m.get('avg_heart_rate'):
        print(f"  Average HR: {m['avg_heart_rate']} bpm")
        print(f"  Max HR observed: {m['max_heart_rate_observed']} bpm")

        if 'heart_rate_zones' in analysis:
            print("\n  Training Zones:")
            for zone, data in analysis['heart_rate_zones'].items():
                print(f"    {zone}: {data['min']}-{data['max']} bpm ({data['description']})")

        if 'intensity_distribution' in analysis:
            dist = analysis['intensity_distribution']
            print(f"\n  Intensity Distribution:")
            print(f"    Easy runs: {dist['easy_runs']} ({dist['easy_percentage']}%)")
            print(f"    Tempo runs: {dist['tempo_runs']}")
            print(f"    Hard runs: {dist['hard_runs']}")

    print("\n📅 WEEKLY VOLUME")
    print("-"*40)
    w = analysis['weekly']
    print(f"  Avg weekly distance: {w['avg_weekly_distance_km']} km")
    print(f"  Max weekly distance: {w['max_weekly_distance_km']} km")
    print(f"  Avg runs per week: {w['avg_runs_per_week']}")

    print("\n🎯 RACE TIME ESTIMATES")
    print("-"*40)
    if estimates.get('half_marathon_estimate'):
        hm_time = estimates['half_marathon_estimate']
        hours = int(hm_time // 3600)
        mins = int((hm_time % 3600) // 60)
        secs = int(hm_time % 60)
        print(f"  Half Marathon (from 5K): {hours}:{mins:02d}:{secs:02d}")
    if estimates.get('half_marathon_from_10k'):
        hm_time = estimates['half_marathon_from_10k']
        hours = int(hm_time // 3600)
        mins = int((hm_time % 3600) // 60)
        secs = int(hm_time % 60)
        print(f"  Half Marathon (from 10K): {hours}:{mins:02d}:{secs:02d}")


def print_training_plan(plan, analysis):
    """Print the training plan."""
    print("\n" + "="*70)
    print("📋 6-MONTH HALF MARATHON TRAINING PLAN")
    print("="*70)

    print(f"\n🎯 Race Date: {plan['race_date']}")
    print(f"   Weeks until race: {plan['weeks_until_race']}")

    print("\n🏃 TRAINING PACES")
    print("-"*40)
    for pace_type, pace in plan['training_paces'].items():
        print(f"  {pace_type.replace('_', ' ').title()}: {pace}")

    print("\n📈 TRAINING PHASES")
    print("-"*40)
    for phase in plan['phases']:
        print(f"\n  {phase['name']} (Weeks {phase['weeks']})")
        print(f"    Focus: {phase['focus']}")
        if 'long_run_target' in phase:
            print(f"    Long run target: {phase['long_run_target']}")
        if 'volume_reduction' in phase:
            print(f"    Volume: {phase['volume_reduction']}")


if __name__ == '__main__':
    analysis = analyze_running_data()
    estimates = estimate_race_times(analysis)
    plan = generate_training_plan(analysis)

    print_analysis_report(analysis, estimates, plan)
    print_training_plan(plan, analysis)

    # Save full analysis to JSON
    output = {
        'analysis': {k: v for k, v in analysis.items() if k != 'runs'},
        'estimates': estimates,
        'plan': plan
    }
    output_path = Path(__file__).parent.parent / "data" / "output" / "half_marathon_plan.json"
    with open(output_path, 'w') as f:
        json.dump(output, f, indent=2, default=str)
    print(f"\n✓ Full analysis saved to {output_path}")

