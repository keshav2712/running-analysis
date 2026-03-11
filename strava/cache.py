#!/usr/bin/env python3
"""
Strava API Cache Module
File-based JSON caching for Strava API responses to prevent rate limiting.
"""

import json
import hashlib
import fnmatch
from pathlib import Path
from datetime import datetime, timedelta
from typing import Optional, Any, Dict


class StravaCache:
    """File-based JSON cache for Strava API responses."""

    # Default TTL (time-to-live) in seconds for different endpoint patterns
    DEFAULT_TTL = {
        'athlete': 86400,                # 24 hours - profile rarely changes
        'athlete/activities': 3600,      # 1 hour - new activities may be added
        'activities/*/streams': 2592000, # 30 days - streams never change
        'activities/*/laps': 2592000,    # 30 days - laps never change
        'activities/*/zones': 2592000,   # 30 days - zones never change
        'activities/*': 604800,          # 7 days - activity details rarely change
        'athletes/*/stats': 21600,       # 6 hours - stats update with new activities
    }

    DEFAULT_TTL_SECONDS = 3600  # 1 hour default

    def __init__(self, cache_dir: Optional[Path] = None):
        """
        Initialize the cache.

        Args:
            cache_dir: Directory to store cache files. Defaults to data/strava_cache/
        """
        if cache_dir is None:
            cache_dir = Path(__file__).parent.parent / "data" / "strava_cache"
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        
        # Statistics
        self._hits = 0
        self._misses = 0

    def _generate_cache_key(self, endpoint: str, params: Optional[Dict] = None) -> str:
        """Generate a unique cache key from endpoint and parameters."""
        key_data = endpoint
        if params:
            key_data += ":" + json.dumps(params, sort_keys=True)
        return hashlib.md5(key_data.encode()).hexdigest()

    def _get_cache_path(self, cache_key: str) -> Path:
        """Get the file path for a cache key."""
        return self.cache_dir / f"{cache_key}.json"

    def _get_ttl_for_endpoint(self, endpoint: str) -> int:
        """Get the TTL for a specific endpoint based on pattern matching."""
        for pattern, ttl in self.DEFAULT_TTL.items():
            if fnmatch.fnmatch(endpoint, pattern):
                return ttl
        return self.DEFAULT_TTL_SECONDS

    def get(self, endpoint: str, params: Optional[Dict] = None) -> Optional[Any]:
        """
        Get cached data for an endpoint.

        Args:
            endpoint: API endpoint (e.g., 'athlete/activities')
            params: Request parameters

        Returns:
            Cached data if valid, None otherwise
        """
        cache_key = self._generate_cache_key(endpoint, params)
        cache_path = self._get_cache_path(cache_key)

        if not cache_path.exists():
            self._misses += 1
            return None

        try:
            with open(cache_path, 'r') as f:
                cached = json.load(f)

            cached_time = datetime.fromisoformat(cached['timestamp'])
            ttl = cached.get('ttl', self._get_ttl_for_endpoint(endpoint))

            if datetime.now() - cached_time < timedelta(seconds=ttl):
                self._hits += 1
                return cached['data']
            else:
                self._misses += 1
                return None

        except (json.JSONDecodeError, KeyError, ValueError):
            self._misses += 1
            return None

    def set(self, endpoint: str, data: Any, params: Optional[Dict] = None,
            ttl_seconds: Optional[int] = None) -> None:
        """
        Cache data for an endpoint.

        Args:
            endpoint: API endpoint
            data: Data to cache
            params: Request parameters
            ttl_seconds: Custom TTL in seconds (uses default if not specified)
        """
        cache_key = self._generate_cache_key(endpoint, params)
        cache_path = self._get_cache_path(cache_key)

        if ttl_seconds is None:
            ttl_seconds = self._get_ttl_for_endpoint(endpoint)

        cache_entry = {
            'timestamp': datetime.now().isoformat(),
            'endpoint': endpoint,
            'params': params,
            'ttl': ttl_seconds,
            'data': data
        }

        with open(cache_path, 'w') as f:
            json.dump(cache_entry, f, indent=2, default=str)

    def invalidate(self, endpoint: str, params: Optional[Dict] = None) -> bool:
        """
        Invalidate (remove) cached data for an endpoint.

        Args:
            endpoint: API endpoint
            params: Request parameters

        Returns:
            True if cache was removed, False if it didn't exist
        """
        cache_key = self._generate_cache_key(endpoint, params)
        cache_path = self._get_cache_path(cache_key)

        if cache_path.exists():
            cache_path.unlink()
            return True
        return False

    def clear(self) -> int:
        """
        Clear all cached data.

        Returns:
            Number of cache files removed
        """
        count = 0
        for cache_file in self.cache_dir.glob("*.json"):
            cache_file.unlink()
            count += 1
        self._hits = 0
        self._misses = 0
        return count

    def cleanup_expired(self) -> Dict[str, Any]:
        """
        Remove all expired cache files.

        Returns:
            Dictionary with cleanup results:
            - removed: Number of expired files removed
            - kept: Number of valid files kept
            - removed_files: List of removed file details (endpoint, age)
        """
        removed = 0
        kept = 0
        removed_files = []

        for cache_file in self.cache_dir.glob("*.json"):
            try:
                with open(cache_file, 'r') as f:
                    cached = json.load(f)

                cached_time = datetime.fromisoformat(cached['timestamp'])
                endpoint = cached.get('endpoint', 'unknown')
                ttl = cached.get('ttl', self._get_ttl_for_endpoint(endpoint))
                age = datetime.now() - cached_time

                if age > timedelta(seconds=ttl):
                    removed_files.append({
                        'endpoint': endpoint,
                        'age_hours': round(age.total_seconds() / 3600, 1),
                        'ttl_hours': round(ttl / 3600, 1),
                    })
                    cache_file.unlink()
                    removed += 1
                else:
                    kept += 1

            except (json.JSONDecodeError, KeyError, ValueError):
                # Corrupted file, remove it
                cache_file.unlink()
                removed += 1

        return {
            'removed': removed,
            'kept': kept,
            'removed_files': removed_files,
        }

    def get_stats(self) -> Dict[str, Any]:
        """Get cache statistics."""
        cache_files = list(self.cache_dir.glob("*.json"))
        total_size = sum(f.stat().st_size for f in cache_files)

        return {
            'hits': self._hits,
            'misses': self._misses,
            'hit_rate': self._hits / (self._hits + self._misses) if (self._hits + self._misses) > 0 else 0,
            'cached_items': len(cache_files),
            'total_size_bytes': total_size,
            'total_size_mb': round(total_size / (1024 * 1024), 2),
            'cache_dir': str(self.cache_dir),
        }

