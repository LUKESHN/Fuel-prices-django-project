import os
import requests
import pandas as pd
from math import radians, cos, sin, sqrt, atan2
from rest_framework.decorators import api_view
from rest_framework.response import Response
from dotenv import load_dotenv

load_dotenv()

ORS_API_KEY = os.getenv("ORS_API_KEY")

# -------------------------------
# Helper: Haversine Distance
# -------------------------------
def haversine(lat1, lon1, lat2, lon2):
    R = 3958.8  # miles
    dlat = radians(lat2 - lat1)
    dlon = radians(lon2 - lon1)

    a = sin(dlat/2)**2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon/2)**2
    c = 2 * atan2(sqrt(a), sqrt(1-a))
    return R * c

# -------------------------------
# Get Coordinates from ORS
# -------------------------------
def get_coordinates(place):
    url = "https://api.openrouteservice.org/geocode/search"
    headers = {"Authorization": ORS_API_KEY}
    params = {"text": place}

    res = requests.get(url, headers=headers, params=params).json()
    coords = res['features'][0]['geometry']['coordinates']
    return coords  # [lon, lat]

# -------------------------------
# Get Route from ORS
# -------------------------------
def get_route(start_coords, end_coords):
    url = "https://api.openrouteservice.org/v2/directions/driving-car"
    headers = {"Authorization": ORS_API_KEY}

    body = {
        "coordinates": [start_coords, end_coords]
    }

    res = requests.post(url, json=body, headers=headers).json()

    route = res['routes'][0]
    distance_miles = route['summary']['distance'] / 1609

    geometry = route['geometry']  # encoded polyline

    return distance_miles, geometry

# -------------------------------
# Load Fuel Data
# -------------------------------
def load_fuel_data():
    return pd.read_csv("fuel_prices.csv")

# -------------------------------
# Find Cheapest Station Near Point
# -------------------------------
def find_cheapest_station(lat, lon, df, radius=100):
    candidates = []

    for _, row in df.iterrows():
        d = haversine(lat, lon, row['lat'], row['lon'])
        if d <= radius:
            candidates.append((row, d))

    if not candidates:
        return None

    candidates.sort(key=lambda x: x[0]['price'])
    return candidates[0][0]

# -------------------------------
# Generate Fuel Stops
# -------------------------------
def calculate_stops(start_coords, end_coords, total_distance, df):
    max_range = 500  # miles
    mpg = 10

    stops = []
    segments = int(total_distance // max_range)

    start_lat, start_lon = start_coords[1], start_coords[0]
    end_lat, end_lon = end_coords[1], end_coords[0]

    for i in range(1, segments + 1):
        ratio = i / (segments + 1)

        lat = start_lat + (end_lat - start_lat) * ratio
        lon = start_lon + (end_lon - start_lon) * ratio

        station = find_cheapest_station(lat, lon, df)

        if station is not None:
            gallons = max_range / mpg
            cost = gallons * station['price']

            stops.append({
                "city": station['city'],
                "state": station['state'],
                "price_per_gallon": station['price'],
                "gallons": gallons,
                "cost": round(cost, 2)
            })

    return stops

# -------------------------------
# MAIN API
# -------------------------------
@api_view(['POST'])
def route_fuel_api(request):
    start = request.data.get("start")
    end = request.data.get("end")

    if not start or not end:
        return Response({"error": "Start and end required"}, status=400)

    try:
        # Step 1: Coordinates
        start_coords = get_coordinates(start)
        end_coords = get_coordinates(end)

        # Step 2: Route
        distance, geometry = get_route(start_coords, end_coords)

        # Step 3: Fuel Data
        df = load_fuel_data()

        # Step 4: Stops
        stops = calculate_stops(start_coords, end_coords, distance, df)

        total_cost = sum(s['cost'] for s in stops)

        return Response({
            "distance_miles": round(distance, 2),
            "route_geometry": geometry,
            "fuel_stops": stops,
            "total_cost": round(total_cost, 2)
        })

    except Exception as e:
        return Response({"error": str(e)}, status=500)