import os
import time
from dotenv import load_dotenv
from geopy.geocoders import Nominatim
import mysql.connector
import requests

load_dotenv()

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "127.0.0.1"),
    "port": int(os.getenv("DB_PORT", 3308)),
    "user": os.getenv("DB_USER"),
    "password": os.getenv("DB_PASSWORD"),
    "database": os.getenv("DB_NAME"),
    "connection_timeout": 5,
}

US_STATE_ABBREV = {
    "Alabama": "AL",
    "Alaska": "AK",
    "Arizona": "AZ",
    "Arkansas": "AR",
    "California": "CA",
    "Colorado": "CO",
    "Connecticut": "CT",
    "Delaware": "DE",
    "Florida": "FL",
    "Georgia": "GA",
    "Hawaii": "HI",
    "Idaho": "ID",
    "Illinois": "IL",
    "Indiana": "IN",
    "Iowa": "IA",
    "Kansas": "KS",
    "Kentucky": "KY",
    "Louisiana": "LA",
    "Maine": "ME",
    "Maryland": "MD",
    "Massachusetts": "MA",
    "Michigan": "MI",
    "Minnesota": "MN",
    "Mississippi": "MS",
    "Missouri": "MO",
    "Montana": "MT",
    "Nebraska": "NE",
    "Nevada": "NV",
    "New Hampshire": "NH",
    "New Jersey": "NJ",
    "New Mexico": "NM",
    "New York": "NY",
    "North Carolina": "NC",
    "North Dakota": "ND",
    "Ohio": "OH",
    "Oklahoma": "OK",
    "Oregon": "OR",
    "Pennsylvania": "PA",
    "Rhode Island": "RI",
    "South Carolina": "SC",
    "South Dakota": "SD",
    "Tennessee": "TN",
    "Texas": "TX",
    "Utah": "UT",
    "Vermont": "VT",
    "Virginia": "VA",
    "Washington": "WA",
    "West Virginia": "WV",
    "Wisconsin": "WI",
    "Wyoming": "WY",
}


def backfill_park_locations():
  conn = mysql.connector.connect(**DB_CONFIG)
  cursor = conn.cursor()
  geolocator = Nominatim(user_agent="ropedrop_cs2300_seeder")

  cursor.execute("SELECT park_id, name FROM parks")
  parks = cursor.fetchall()

  for park_id, name in parks:
    details = requests.get(
        f"https://api.themeparks.wiki/v1/entity/{park_id}", timeout=15
    ).json()
    loc = details.get("location") or {}
    lat, lon = loc.get("latitude"), loc.get("longitude")

    if lat is None or lon is None:
      print(f"Skipping {name}: no coordinates in API", flush=True)
      continue

    geo = geolocator.reverse((lat, lon), exactly_one=True, language="en")
    if geo and "address" in geo.raw:
      addr = geo.raw["address"]
      city = (
          addr.get("city")
          or addr.get("town")
          or addr.get("village")
          or addr.get("municipality")
          or addr.get("county")
          or "Unknown"
      )
      state_full = addr.get("state", "")
      state = US_STATE_ABBREV.get(state_full, "US")

      cursor.execute(
          "UPDATE parks SET city = %s, state = %s WHERE park_id = %s",
          (city[:128], state, park_id),
      )
      conn.commit()
      print(f"Updated {name} -> {city}, {state}", flush=True)

    time.sleep(1.1)

  cursor.close()
  conn.close()


if __name__ == "__main__":
  backfill_park_locations()
