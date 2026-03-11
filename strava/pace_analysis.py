#!/usr/bin/env python3
"""
Analyze per-km splits from recent Strava runs to derive actual training paces.
Uses streams API (distance, heartrate, velocity) to break runs into km segments.
"""

import json
import statistics
from collections import defaultdict
from .client import StravaClient, format_pace, format_duration


# HR zones based on max HR 201, resting HR ~55
MAX_HR = 201
RESTING_HR = 55
HRR = MAX_HR - RESTING_HR

HR_ZONES = {
    "Zone 1 (Recovery)":   (RESTING_HR + 0.50 * HRR, RESTING_HR + 0.60 * HRR),  # 128-143
    "Zone 2 (Easy)":       (RESTING_HR + 0.60 * HRR, RESTING_HR + 0.70 * HRR),  # 143-157
    "Zone 3 (Tempo)":      (RESTING_HR + 0.70 * HRR, RESTING_HR + 0.80 * HRR),  # 157-172
    "Zone 4 (VO2 Max)":    (RESTING_HR + 0.80 * HRR, RESTING_HR + 0.90 * HRR),  # 172-186
    "Zone 5 (Sprint)":     (RESTING_HR + 0.90 * HRR, MAX_HR),                     # 186-201
}


def get_hr_zone(hr: float) -> str:
    """Classify a heart rate value into a zone."""
    for zone_name, (low, high) in HR_ZONES.items():
        if low <= hr < high:
            return zone_name
    if hr < RESTING_HR + 0.50 * HRR:
        return "Below Zone 1"
    return "Zone 5 (Sprint)"


def extract_km_splits(streams: dict) -> list[dict]:
    """
    Break a run's stream data into per-km segments.

    Returns list of dicts with: km_number, avg_pace_sec_per_km, avg_hr, distance_m
    """
    distance_data = streams.get("distance", {}).get("data", [])
    hr_data = streams.get("heartrate", {}).get("data", [])
    time_data = streams.get("time", {}).get("data", [])
    velocity_data = streams.get("velocity_smooth", {}).get("data", [])

    if not distance_data or not time_data:
        return []

    has_hr = len(hr_data) == len(distance_data)
    has_velocity = len(velocity_data) == len(distance_data)

    splits = []
    km_number = 1
    km_start_idx = 0

    for i in range(1, len(distance_data)):
        current_km_distance = distance_data[i] - distance_data[km_start_idx]

        if current_km_distance >= 1000:
            # Complete km segment
            elapsed_sec = time_data[i] - time_data[km_start_idx]
            pace_sec_per_km = elapsed_sec / (current_km_distance / 1000) if current_km_distance > 0 else 0

            # Average HR for this km
            avg_hr = None
            if has_hr:
                hr_segment = hr_data[km_start_idx:i+1]
                avg_hr = statistics.mean(hr_segment) if hr_segment else None

            # Average velocity for this km
            avg_velocity = None
            if has_velocity:
                vel_segment = [v for v in velocity_data[km_start_idx:i+1] if v > 0]
                avg_velocity = statistics.mean(vel_segment) if vel_segment else None

            splits.append({
                "km": km_number,
                "pace_sec_per_km": pace_sec_per_km,
                "pace_str": format_pace_from_sec(pace_sec_per_km),
                "avg_hr": round(avg_hr, 1) if avg_hr else None,
                "hr_zone": get_hr_zone(avg_hr) if avg_hr else None,
                "distance_m": current_km_distance,
                "elapsed_sec": elapsed_sec,
            })

            km_number += 1
            km_start_idx = i

    # Don't include partial last km (< 500m) to avoid skewed paces
    remaining_distance = distance_data[-1] - distance_data[km_start_idx]
    if remaining_distance >= 500 and km_start_idx < len(distance_data) - 1:
        elapsed_sec = time_data[-1] - time_data[km_start_idx]
        pace_sec_per_km = elapsed_sec / (remaining_distance / 1000) if remaining_distance > 0 else 0

        avg_hr = None
        if has_hr:
            hr_segment = hr_data[km_start_idx:]
            avg_hr = statistics.mean(hr_segment) if hr_segment else None

        splits.append({
            "km": km_number,
            "pace_sec_per_km": pace_sec_per_km,
            "pace_str": format_pace_from_sec(pace_sec_per_km),
            "avg_hr": round(avg_hr, 1) if avg_hr else None,
            "hr_zone": get_hr_zone(avg_hr) if avg_hr else None,
            "distance_m": remaining_distance,
            "elapsed_sec": elapsed_sec,
            "partial": True,
        })

    return splits


def format_pace_from_sec(pace_sec_per_km: float) -> str:
    """Format pace in seconds/km to MM:SS/km string."""
    if pace_sec_per_km <= 0:
        return "N/A"
    minutes = int(pace_sec_per_km // 60)
    seconds = int(pace_sec_per_km % 60)
    return f"{minutes}:{seconds:02d}/km"


def classify_run_effort(activity: dict) -> str:
    """Classify a run as easy/tempo/long/race based on available data."""
    distance_km = activity["distance"] / 1000
    avg_hr = activity.get("average_heartrate", 0)
    avg_speed = activity.get("average_speed", 0)
    pace_sec = 1000 / avg_speed if avg_speed > 0 else 999

    name = activity.get("name", "").lower()

    # Check name for hints
    if any(w in name for w in ["race", "tuffman", "event", "competition"]):
        return "Race"
    if any(w in name for w in ["tempo", "threshold", "fartlek"]):
        return "Tempo"
    if any(w in name for w in ["interval", "speed", "track"]):
        return "Interval"

    # By distance and effort
    if distance_km >= 10 and avg_hr and avg_hr < 170:
        return "Long Run"
    if avg_hr and avg_hr >= 170:
        return "Hard"
    if pace_sec >= 420:  # 7:00/km or slower
        return "Easy"
    if pace_sec >= 330:  # 5:30/km or slower
        return "Moderate"

    return "Hard"


def analyze_recent_runs(num_runs: int = 15):
    """
    Fetch recent runs and analyze per-km splits to derive training paces.
    """
    client = StravaClient()

    print("=" * 70)
    print("  PACE ANALYSIS FROM STRAVA DATA")
    print("=" * 70)

    # Fetch recent runs
    print(f"\nFetching last {num_runs} runs...")
    runs = client.get_runs(limit=num_runs)
    print(f"Found {len(runs)} runs\n")

    all_km_splits = []  # Every km split across all runs
    runs_analyzed = []

    zone_paces = defaultdict(list)  # zone -> list of pace_sec_per_km

    for run in runs:
        run_id = run["id"]
        run_name = run["name"]
        run_date = run["start_date_local"][:10]
        distance_km = run["distance"] / 1000
        avg_hr = run.get("average_heartrate")

        # Skip very short runs (< 2km) — likely warm-ups
        if distance_km < 2:
            continue

        effort_type = classify_run_effort(run)

        print(f"📍 {run_date} — {run_name}")
        print(f"   {distance_km:.1f} km | Avg HR: {avg_hr or 'N/A'} | Type: {effort_type}")

        # Get streams for per-km analysis
        try:
            streams = client.get_activity_streams(
                run_id,
                stream_types=["time", "distance", "heartrate", "velocity_smooth"]
            )
        except Exception as e:
            print(f"   ⚠ Could not fetch streams: {e}")
            continue

        splits = extract_km_splits(streams)

        if not splits:
            print(f"   ⚠ No split data available")
            continue

        # Print per-km table
        print(f"   {'KM':>3}  {'Pace':>9}  {'HR':>6}  {'Zone'}")
        print(f"   {'---':>3}  {'----':>9}  {'--':>6}  {'----'}")
        for s in splits:
            hr_str = f"{s['avg_hr']:.0f}" if s['avg_hr'] else "—"
            zone_str = s['hr_zone'] or "—"
            partial = " (partial)" if s.get("partial") else ""
            print(f"   {s['km']:>3}  {s['pace_str']:>9}  {hr_str:>6}  {zone_str}{partial}")

            # Collect data for aggregation (skip partial kms)
            if not s.get("partial") and s["avg_hr"]:
                zone_paces[s["hr_zone"]].append(s["pace_sec_per_km"])
                all_km_splits.append({
                    **s,
                    "run_date": run_date,
                    "run_name": run_name,
                    "run_type": effort_type,
                })

        runs_analyzed.append({
            "date": run_date,
            "name": run_name,
            "distance_km": distance_km,
            "effort_type": effort_type,
            "splits": splits,
        })
        print()

    # ── Aggregate Analysis ──
    print("\n" + "=" * 70)
    print("  PACE BY HEART RATE ZONE")
    print("=" * 70)

    for zone_name in HR_ZONES:
        paces = zone_paces.get(zone_name, [])
        if not paces:
            print(f"\n  {zone_name}: No data")
            continue

        avg_pace = statistics.mean(paces)
        median_pace = statistics.median(paces)
        min_pace = min(paces)  # fastest
        max_pace = max(paces)  # slowest

        print(f"\n  {zone_name} ({len(paces)} km splits)")
        print(f"    Average:  {format_pace_from_sec(avg_pace)}")
        print(f"    Median:   {format_pace_from_sec(median_pace)}")
        print(f"    Fastest:  {format_pace_from_sec(min_pace)}")
        print(f"    Slowest:  {format_pace_from_sec(max_pace)}")

    # ── Derive Training Paces ──
    print("\n" + "=" * 70)
    print("  RECOMMENDED TRAINING PACES (from actual data)")
    print("=" * 70)

    # Easy = Zone 1 + Zone 2 paces
    easy_paces = zone_paces.get("Zone 1 (Recovery)", []) + zone_paces.get("Zone 2 (Easy)", [])
    # Tempo = Zone 3
    tempo_paces = zone_paces.get("Zone 3 (Tempo)", [])
    # Hard = Zone 4+
    hard_paces = zone_paces.get("Zone 4 (VO2 Max)", []) + zone_paces.get("Zone 5 (Sprint)", [])

    recommendations = {}

    if easy_paces:
        p10 = sorted(easy_paces)[max(0, int(len(easy_paces) * 0.1))]
        p90 = sorted(easy_paces)[min(len(easy_paces)-1, int(len(easy_paces) * 0.9))]
        avg = statistics.mean(easy_paces)
        recommendations["easy"] = {
            "range": f"{format_pace_from_sec(p10)} — {format_pace_from_sec(p90)}",
            "average": format_pace_from_sec(avg),
            "sample_size": len(easy_paces),
        }
        print(f"\n  Easy Runs (Zone 1-2, {len(easy_paces)} splits)")
        print(f"    Range:   {recommendations['easy']['range']}")
        print(f"    Average: {recommendations['easy']['average']}")

    if tempo_paces:
        p10 = sorted(tempo_paces)[max(0, int(len(tempo_paces) * 0.1))]
        p90 = sorted(tempo_paces)[min(len(tempo_paces)-1, int(len(tempo_paces) * 0.9))]
        avg = statistics.mean(tempo_paces)
        recommendations["tempo"] = {
            "range": f"{format_pace_from_sec(p10)} — {format_pace_from_sec(p90)}",
            "average": format_pace_from_sec(avg),
            "sample_size": len(tempo_paces),
        }
        print(f"\n  Tempo/Threshold (Zone 3, {len(tempo_paces)} splits)")
        print(f"    Range:   {recommendations['tempo']['range']}")
        print(f"    Average: {recommendations['tempo']['average']}")

    if hard_paces:
        p10 = sorted(hard_paces)[max(0, int(len(hard_paces) * 0.1))]
        p90 = sorted(hard_paces)[min(len(hard_paces)-1, int(len(hard_paces) * 0.9))]
        avg = statistics.mean(hard_paces)
        recommendations["hard"] = {
            "range": f"{format_pace_from_sec(p10)} — {format_pace_from_sec(p90)}",
            "average": format_pace_from_sec(avg),
            "sample_size": len(hard_paces),
        }
        print(f"\n  Hard/Intervals (Zone 4-5, {len(hard_paces)} splits)")
        print(f"    Range:   {recommendations['hard']['range']}")
        print(f"    Average: {recommendations['hard']['average']}")

    # Save analysis results
    output = {
        "analyzed_date": "2026-03-11",
        "runs_analyzed": len(runs_analyzed),
        "total_km_splits": len(all_km_splits),
        "pace_by_zone": {
            zone: {
                "count": len(paces),
                "avg_sec": round(statistics.mean(paces), 1) if paces else None,
                "avg_pace": format_pace_from_sec(statistics.mean(paces)) if paces else None,
                "median_pace": format_pace_from_sec(statistics.median(paces)) if paces else None,
            }
            for zone, paces in zone_paces.items()
        },
        "recommendations": recommendations,
        "per_run_splits": [
            {
                "date": r["date"],
                "name": r["name"],
                "distance_km": r["distance_km"],
                "type": r["effort_type"],
                "splits": [
                    {
                        "km": s["km"],
                        "pace": s["pace_str"],
                        "pace_sec": round(s["pace_sec_per_km"], 1),
                        "hr": s["avg_hr"],
                        "zone": s["hr_zone"],
                    }
                    for s in r["splits"]
                ]
            }
            for r in runs_analyzed
        ],
    }

    return output


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Analyze per-km paces from Strava data")
    parser.add_argument("--runs", "-n", type=int, default=15, help="Number of recent runs to analyze")
    parser.add_argument("--save", "-s", type=str, help="Save analysis JSON to file")
    parser.add_argument("--json", action="store_true", help="Output raw JSON")
    args = parser.parse_args()

    output = analyze_recent_runs(num_runs=args.runs)

    if args.json:
        print(json.dumps(output, indent=2))

    if args.save:
        with open(args.save, 'w') as f:
            json.dump(output, f, indent=2)
        print(f"\n✓ Analysis saved to {args.save}")


if __name__ == "__main__":
    main()
