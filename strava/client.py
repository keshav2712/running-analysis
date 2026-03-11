#!/usr/bin/env python3
"""
Strava API Client for fetching and managing running data.
Handles OAuth token refresh and provides easy access to activity data.
"""

import json
import os
import requests
from pathlib import Path
from datetime import datetime
from typing import Optional, List, Dict, Any

from .cache import StravaCache


class StravaClient:
    """Client for interacting with the Strava API."""

    BASE_URL = "https://www.strava.com/api/v3"
    TOKEN_URL = "https://www.strava.com/oauth/token"

    def __init__(self, config_path: str = None, use_cache: bool = True):
        """
        Initialize the Strava client.

        Args:
            config_path: Path to the configuration file
            use_cache: Whether to enable caching (default: True)
        """
        if config_path is None:
            # Default to config/strava_config.json in the project root
            config_path = Path(__file__).parent.parent / "config" / "strava_config.json"
        self.config_path = Path(config_path)
        self.config = self._load_config()
        self._ensure_valid_token()

        # Initialize cache
        self.use_cache = use_cache
        self.cache = StravaCache() if use_cache else None

    def _load_config(self) -> Dict[str, Any]:
        """Load configuration from file or environment."""
        if self.config_path.exists():
            with open(self.config_path) as f:
                return json.load(f)

        # Fall back to environment variables
        config = {
            "client_id": os.environ.get("STRAVA_CLIENT_ID"),
            "client_secret": os.environ.get("STRAVA_CLIENT_SECRET"),
            "access_token": os.environ.get("STRAVA_ACCESS_TOKEN"),
            "refresh_token": os.environ.get("STRAVA_REFRESH_TOKEN"),
            "expires_at": int(os.environ.get("STRAVA_EXPIRES_AT", 0))
        }

        if not all([config["client_id"], config["client_secret"], config["refresh_token"]]):
            raise ValueError(
                f"Strava config not found. Create {self.config_path} or set environment variables.\n"
                "Run: python -m strava.client --setup"
            )
        return config

    def _save_config(self):
        """Save current configuration to file."""
        with open(self.config_path, 'w') as f:
            json.dump(self.config, f, indent=2)
        print(f"✓ Config saved to {self.config_path}")

    def _ensure_valid_token(self):
        """Refresh access token if expired."""
        if datetime.now().timestamp() >= self.config.get("expires_at", 0) - 300:
            self._refresh_token()

    def _refresh_token(self):
        """Refresh the access token using refresh token."""
        print("🔄 Refreshing access token...")
        response = requests.post(self.TOKEN_URL, data={
            "client_id": self.config["client_id"],
            "client_secret": self.config["client_secret"],
            "refresh_token": self.config["refresh_token"],
            "grant_type": "refresh_token"
        })
        response.raise_for_status()
        data = response.json()

        self.config["access_token"] = data["access_token"]
        self.config["refresh_token"] = data["refresh_token"]
        self.config["expires_at"] = data["expires_at"]
        self._save_config()
        print("✓ Token refreshed successfully")

    def _request(self, endpoint: str, params: Optional[Dict] = None,
                 use_cache: bool = True) -> Any:
        """
        Make an authenticated request to the Strava API with optional caching.

        Args:
            endpoint: API endpoint (e.g., 'athlete/activities')
            params: Query parameters
            use_cache: Whether to use cache for this request (default: True)

        Returns:
            API response data
        """
        # Check cache first
        if self.cache and use_cache:
            cached_data = self.cache.get(endpoint, params)
            if cached_data is not None:
                print(f"  📦 Using cached data for {endpoint}")
                return cached_data

        # Make API request
        self._ensure_valid_token()
        headers = {"Authorization": f"Bearer {self.config['access_token']}"}
        response = requests.get(f"{self.BASE_URL}/{endpoint}", headers=headers, params=params)
        response.raise_for_status()
        data = response.json()

        # Cache the response
        if self.cache and use_cache:
            self.cache.set(endpoint, data, params)

        return data

    def get_athlete(self) -> Dict:
        """Get authenticated athlete profile."""
        return self._request("athlete")

    def get_activities(self, per_page: int = 30, page: int = 1,
                       after: Optional[int] = None, before: Optional[int] = None) -> List[Dict]:
        """Get list of activities."""
        params = {"per_page": per_page, "page": page}
        if after:
            params["after"] = after
        if before:
            params["before"] = before
        return self._request("athlete/activities", params)

    def get_all_activities(self, max_activities: int = 200) -> List[Dict]:
        """Get all activities with pagination."""
        all_activities = []
        page = 1
        per_page = 50

        while len(all_activities) < max_activities:
            activities = self.get_activities(per_page=per_page, page=page)
            if not activities:
                break
            all_activities.extend(activities)
            page += 1
            print(f"  Fetched {len(all_activities)} activities...")

        return all_activities[:max_activities]

    def get_activity(self, activity_id: int, include_all_efforts: bool = False) -> Dict:
        """Get detailed activity data."""
        params = {"include_all_efforts": include_all_efforts}
        return self._request(f"activities/{activity_id}", params)

    def get_activity_streams(self, activity_id: int,
                             stream_types: List[str] = None) -> Dict:
        """Get activity streams (GPS, heart rate, etc.)."""
        if stream_types is None:
            stream_types = ["time", "distance", "latlng", "altitude",
                          "heartrate", "cadence", "watts", "velocity_smooth"]
        params = {
            "keys": ",".join(stream_types),
            "key_by_type": "true"
        }
        return self._request(f"activities/{activity_id}/streams", params)

    def get_activity_laps(self, activity_id: int) -> List[Dict]:
        """Get activity laps/splits."""
        return self._request(f"activities/{activity_id}/laps")

    def get_activity_zones(self, activity_id: int) -> Dict:
        """Get activity heart rate and power zones."""
        return self._request(f"activities/{activity_id}/zones")

    def get_runs(self, limit: int = 50) -> List[Dict]:
        """Get only running activities."""
        activities = self.get_all_activities(max_activities=limit * 2)
        return [a for a in activities if a.get("sport_type") == "Run"][:limit]

    def get_athlete_stats(self, athlete_id: int = None) -> Dict:
        """Get athlete statistics (totals, recent, YTD)."""
        if athlete_id is None:
            athlete_id = self.get_athlete()["id"]
        return self._request(f"athletes/{athlete_id}/stats")

    # Cache management methods
    def clear_cache(self) -> int:
        """
        Clear all cached data.

        Returns:
            Number of cache files removed
        """
        if self.cache:
            count = self.cache.clear()
            print(f"🗑️  Cleared {count} cached items")
            return count
        return 0

    def get_cache_stats(self) -> Dict:
        """
        Get cache statistics.

        Returns:
            Dictionary with cache statistics
        """
        if self.cache:
            return self.cache.get_stats()
        return {'enabled': False}

    def refresh_data(self, endpoint: str, params: Optional[Dict] = None) -> Any:
        """
        Force refresh data from API, bypassing cache.

        Args:
            endpoint: API endpoint to refresh
            params: Query parameters

        Returns:
            Fresh API response data
        """
        if self.cache:
            self.cache.invalidate(endpoint, params)
        return self._request(endpoint, params, use_cache=True)


def format_pace(speed_mps: float) -> str:
    """Convert m/s to min:sec/km pace."""
    if speed_mps <= 0:
        return "N/A"
    pace_sec_per_km = 1000 / speed_mps
    minutes = int(pace_sec_per_km // 60)
    seconds = int(pace_sec_per_km % 60)
    return f"{minutes}:{seconds:02d}/km"


def format_duration(seconds: int) -> str:
    """Format seconds to HH:MM:SS or MM:SS."""
    seconds = int(seconds)
    hours = seconds // 3600
    minutes = (seconds % 3600) // 60
    secs = seconds % 60
    if hours > 0:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def format_activity(activity: Dict) -> Dict:
    """Format activity data for display."""
    return {
        "id": activity["id"],
        "name": activity["name"],
        "date": activity["start_date_local"][:10],
        "type": activity.get("sport_type", activity.get("type")),
        "distance_km": round(activity["distance"] / 1000, 2),
        "duration": format_duration(activity["moving_time"]),
        "pace": format_pace(activity.get("average_speed", 0)),
        "avg_hr": activity.get("average_heartrate"),
        "max_hr": activity.get("max_heartrate"),
        "elevation_gain": activity.get("total_elevation_gain", 0),
        "calories": activity.get("kilojoules", 0) * 0.239 if activity.get("kilojoules") else None,
        "suffer_score": activity.get("suffer_score"),
    }


def print_activities_table(activities: List[Dict]):
    """Print activities in a formatted table."""
    print(f"\n{'Date':<12} {'Name':<30} {'Dist':>8} {'Time':>10} {'Pace':>10} {'Avg HR':>7} {'Max HR':>7}")
    print("-" * 95)
    for a in activities:
        fa = format_activity(a)
        name = fa['name'][:28] + '..' if len(fa['name']) > 30 else fa['name']
        hr_avg = str(int(fa['avg_hr'])) if fa['avg_hr'] else '-'
        hr_max = str(int(fa['max_hr'])) if fa['max_hr'] else '-'
        print(f"{fa['date']:<12} {name:<30} {fa['distance_km']:>7.2f}km {fa['duration']:>10} {fa['pace']:>10} {hr_avg:>7} {hr_max:>7}")


def setup_config():
    """Interactive setup for Strava configuration."""
    print("\n🏃 Strava API Setup\n")
    print("Get your credentials from: https://www.strava.com/settings/api\n")

    client_id = input("Enter Client ID: ").strip()
    client_secret = input("Enter Client Secret: ").strip()

    print(f"\nNow authorize the app by visiting this URL:\n")
    auth_url = (f"https://www.strava.com/oauth/authorize?client_id={client_id}"
                f"&response_type=code&redirect_uri=http://localhost/exchange_token"
                f"&approval_prompt=force&scope=activity:read_all,profile:read_all")
    print(auth_url)
    print("\nAfter authorizing, copy the 'code' parameter from the redirect URL.")

    auth_code = input("\nEnter authorization code: ").strip()

    # Exchange code for tokens
    response = requests.post("https://www.strava.com/oauth/token", data={
        "client_id": client_id,
        "client_secret": client_secret,
        "code": auth_code,
        "grant_type": "authorization_code"
    })

    if response.status_code != 200:
        print(f"❌ Error: {response.json()}")
        return

    data = response.json()
    config = {
        "client_id": client_id,
        "client_secret": client_secret,
        "access_token": data["access_token"],
        "refresh_token": data["refresh_token"],
        "expires_at": data["expires_at"],
        "athlete_id": data["athlete"]["id"],
        "athlete_name": f"{data['athlete']['firstname']} {data['athlete']['lastname']}"
    }

    config_path = Path(__file__).parent.parent / "config" / "strava_config.json"
    with open(config_path, 'w') as f:
        json.dump(config, f, indent=2)

    print(f"\n✅ Setup complete! Config saved to {config_path}")
    print(f"   Athlete: {config['athlete_name']} (ID: {config['athlete_id']})")



def main():
    """CLI interface for Strava API."""
    import argparse

    parser = argparse.ArgumentParser(description="Strava API Client")
    parser.add_argument("--setup", action="store_true", help="Run interactive setup")
    parser.add_argument("--activities", "-a", type=int, nargs="?", const=20,
                        help="List recent activities (default: 20)")
    parser.add_argument("--runs", "-r", type=int, nargs="?", const=20,
                        help="List recent runs only (default: 20)")
    parser.add_argument("--activity", "-d", type=int, help="Get detailed activity by ID")
    parser.add_argument("--streams", "-s", type=int, help="Get activity streams by ID")
    parser.add_argument("--laps", "-l", type=int, help="Get activity laps by ID")
    parser.add_argument("--stats", action="store_true", help="Get athlete statistics")
    parser.add_argument("--profile", action="store_true", help="Get athlete profile")
    parser.add_argument("--json", action="store_true", help="Output as JSON")
    parser.add_argument("--save", type=str, help="Save output to file")

    # Cache-related arguments
    parser.add_argument("--no-cache", action="store_true", help="Disable caching for this request")
    parser.add_argument("--clear-cache", action="store_true", help="Clear all cached data")
    parser.add_argument("--cleanup-cache", action="store_true", help="Remove expired cache files")
    parser.add_argument("--cache-stats", action="store_true", help="Show cache statistics")

    args = parser.parse_args()

    if args.setup:
        setup_config()
        return

    try:
        client = StravaClient(use_cache=not args.no_cache)
    except ValueError as e:
        print(f"❌ {e}")
        return

    # Handle cache commands
    if args.clear_cache:
        count = client.clear_cache()
        print(f"✓ Cleared {count} cached items")
        return

    if args.cleanup_cache:
        if client.cache:
            result = client.cache.cleanup_expired()
            print(f"\n🧹 Cache Cleanup")
            print(f"   Removed: {result['removed']} expired files")
            print(f"   Kept: {result['kept']} valid files")
            if result['removed_files']:
                print(f"\n   Removed files:")
                for f in result['removed_files']:
                    print(f"     - {f['endpoint']} (age: {f['age_hours']}h, ttl: {f['ttl_hours']}h)")
        else:
            print("Cache is disabled")
        return

    if args.cache_stats:
        stats = client.get_cache_stats()
        print(f"\n📦 Cache Statistics")
        print(f"   Cached items: {stats.get('cached_items', 0)}")
        print(f"   Total size: {stats.get('total_size_mb', 0)} MB")
        print(f"   Cache hits: {stats.get('hits', 0)}")
        print(f"   Cache misses: {stats.get('misses', 0)}")
        print(f"   Hit rate: {stats.get('hit_rate', 0):.1%}")
        print(f"   Cache dir: {stats.get('cache_dir', 'N/A')}")
        return

    output = None

    if args.profile:
        output = client.get_athlete()
        if not args.json:
            print(f"\n👤 Athlete Profile")
            print(f"   Name: {output['firstname']} {output['lastname']}")
            print(f"   ID: {output['id']}")
            print(f"   Location: {output.get('city', 'N/A')}, {output.get('state', 'N/A')}")
            print(f"   Premium: {'Yes' if output.get('premium') else 'No'}")

    elif args.stats:
        output = client.get_athlete_stats()
        if not args.json:
            print(f"\n📊 Athlete Statistics")
            ytd = output.get("ytd_run_totals", {})
            all_time = output.get("all_run_totals", {})
            print(f"\n   Year-to-Date Running:")
            print(f"     Runs: {ytd.get('count', 0)}")
            print(f"     Distance: {ytd.get('distance', 0)/1000:.1f} km")
            print(f"     Time: {format_duration(ytd.get('moving_time', 0))}")
            print(f"\n   All-Time Running:")
            print(f"     Runs: {all_time.get('count', 0)}")
            print(f"     Distance: {all_time.get('distance', 0)/1000:.1f} km")

    elif args.activities:
        activities = client.get_activities(per_page=args.activities)
        output = [format_activity(a) for a in activities]
        if not args.json:
            print(f"\n📋 Recent Activities ({len(activities)})")
            print_activities_table(activities)

    elif args.runs:
        runs = client.get_runs(limit=args.runs)
        output = [format_activity(r) for r in runs]
        if not args.json:
            print(f"\n🏃 Recent Runs ({len(runs)})")
            print_activities_table(runs)

    elif args.activity:
        output = client.get_activity(args.activity, include_all_efforts=True)
        if not args.json:
            a = output
            print(f"\n🏃 Activity Details: {a['name']}")
            print(f"   Date: {a['start_date_local'][:10]}")
            print(f"   Type: {a.get('sport_type', a.get('type'))}")
            print(f"   Distance: {a['distance']/1000:.2f} km")
            print(f"   Duration: {format_duration(a['moving_time'])}")
            print(f"   Pace: {format_pace(a.get('average_speed', 0))}")
            print(f"   Elevation: +{a.get('total_elevation_gain', 0):.0f}m")
            if a.get('average_heartrate'):
                print(f"   Heart Rate: {a['average_heartrate']:.0f} avg / {a.get('max_heartrate', 0):.0f} max")
            if a.get('average_cadence'):
                print(f"   Cadence: {a['average_cadence']*2:.0f} spm")
            if a.get('suffer_score'):
                print(f"   Suffer Score: {a['suffer_score']}")

    elif args.streams:
        output = client.get_activity_streams(args.streams)
        if not args.json:
            print(f"\n📈 Activity Streams for ID {args.streams}")
            for key, data in output.items():
                print(f"   {key}: {len(data.get('data', []))} data points")

    elif args.laps:
        output = client.get_activity_laps(args.laps)
        if not args.json:
            print(f"\n🔄 Laps for Activity {args.laps}")
            for i, lap in enumerate(output, 1):
                print(f"   Lap {i}: {lap['distance']/1000:.2f}km in {format_duration(lap['moving_time'])} "
                      f"@ {format_pace(lap.get('average_speed', 0))}")

    else:
        # Default: show recent runs
        runs = client.get_runs(limit=10)
        output = [format_activity(r) for r in runs]
        if not args.json:
            print(f"\n🏃 Recent Runs")
            print_activities_table(runs)
            print(f"\nUse --help for more options")

    # Handle JSON output
    if args.json and output:
        print(json.dumps(output, indent=2, default=str))

    # Save to file
    if args.save and output:
        with open(args.save, 'w') as f:
            json.dump(output, f, indent=2, default=str)
        print(f"\n✓ Saved to {args.save}")


if __name__ == "__main__":
    main()

