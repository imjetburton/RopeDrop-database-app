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

US_TIMEZONES = {
    "America/New_York",
    "America/Chicago",
    "America/Denver",
    "America/Los_Angeles",
    "America/Phoenix",
    "America/Anchorage",
    "Pacific/Honolulu",
}


def seed_us_parks():
  conn = mysql.connector.connect(**DB_CONFIG)
  cursor = conn.cursor()

  destinations = requests.get(
      "https://api.themeparks.wiki/v1/destinations", timeout=15
  ).json()["destinations"]

  sql = """
        INSERT INTO parks (park_id, name, city, state, timezone, is_active)
        VALUES (%s, %s, %s, %s, %s, 1)
        ON DUPLICATE KEY UPDATE
            name = VALUES(name),
            timezone = VALUES(timezone)
    """

  inserted = 0
  for dest in destinations:
    for park in dest.get("parks", []):
      park_id = park["id"]
      details = requests.get(
          f"https://api.themeparks.wiki/v1/entity/{park_id}", timeout=15
      ).json()
      tz = details.get("timezone", "")

      if tz not in US_TIMEZONES:
        continue

      city = details.get("city") or "Unknown"
      state = (details.get("state") or "US")[:2].upper()

      cursor.execute(sql, (park_id, details["name"], city, state, tz))
      inserted += 1

  conn.commit()
  cursor.close()
  conn.close()
  print(f"Seeded {inserted} US parks.")


if __name__ == "__main__":
  seed_us_parks()
