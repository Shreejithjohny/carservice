import logging
import math
import os

from .external import ExternalServiceError, fetch_json

logger = logging.getLogger(__name__)


def haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """
    Calculate the great circle distance between two points on the earth in kilometers
    using the Haversine formula.
    """
    R = 6371.0  # Earth radius in kilometers

    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(dlon / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    distance = R * c
    return round(distance, 2)


def estimate_travel_time(distance_km: float, speed_kmh: float = 30.0) -> int:
    """
    Estimate travel time in minutes based on distance in km and average urban speed (default 30 km/h).
    Adds a minimum threshold of 5 minutes for short urban trips.
    """
    if distance_km <= 0:
        return 0
    time_hours = distance_km / speed_kmh
    minutes = int(math.ceil(time_hours * 60))
    return max(5, minutes)


def get_route_info(origin_lat: float, origin_lng: float, dest_lat: float, dest_lng: float):
    """
    Attempts to fetch route information from Google Distance Matrix API if GOOGLE_MAPS_API_KEY
    is set in environment variables. Otherwise falls back to Haversine calculation.
    """
    api_key = os.environ.get("GOOGLE_MAPS_API_KEY", "").strip()

    if api_key:
        try:
            url = f"https://maps.googleapis.com/maps/api/distancematrix/json?origins={origin_lat},{origin_lng}&destinations={dest_lat},{dest_lng}&key={api_key}"
            data = fetch_json("google-distance", url, {"User-Agent": "SmartDoorstepBackend/1.0"}, timeout=3)
            if data.get("status") == "OK" and data.get("rows"):
                elements = data["rows"][0].get("elements", [])
                if elements and elements[0].get("status") == "OK":
                    return {
                        "distance_km": round(elements[0]["distance"]["value"] / 1000.0, 2),
                        "duration_minutes": max(1, math.ceil(elements[0]["duration"]["value"] / 60.0)),
                        "source": "google_maps_api",
                    }
        except (ExternalServiceError, KeyError, TypeError, AttributeError) as exc:
            logger.warning("Google distance lookup failed (%s); using the straight-line estimate", type(exc).__name__)

    # Fallback using Haversine calculation
    dist_km = haversine_distance(origin_lat, origin_lng, dest_lat, dest_lng)
    dur_mins = estimate_travel_time(dist_km)
    return {
        "distance_km": dist_km,
        "duration_minutes": dur_mins,
        "source": "haversine_formula",
    }
