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


def sync_schedules():
  conn = mysql.connector.connect(**DB_CONFIG)
  cursor = conn.cursor()

  cursor.execute("SELECT park_id FROM parks WHERE is_active = 1")
  park_ids = [row[0] for row in cursor.fetchall()]

  sql = """
        INSERT INTO park_schedules (park_id, date, opening_time, closing_time, is_open)
        VALUES (%s, %s, %s, %s, 1)
        ON DUPLICATE KEY UPDATE
            opening_time = VALUES(opening_time),
            closing_time = VALUES(closing_time),
            is_open = 1
    """

  for park_id in park_ids:
    resp = requests.get(
        f"https://api.themeparks.wiki/v1/entity/{park_id}/schedule", timeout=15
    )
    if resp.status_code != 200:
      continue

    for entry in resp.json().get("schedule", []):
      if entry.get("type") != "OPERATING":
        continue

      date_str = entry["date"]
      open_time = datetime.fromisoformat(entry["openingTime"]).strftime(
          "%H:%M:%S"
      )
      close_time = datetime.fromisoformat(entry["closingTime"]).strftime(
          "%H:%M:%S"
      )

      cursor.execute(sql, (park_id, date_str, open_time, close_time))

    conn.commit()

  cursor.close()
  conn.close()


if __name__ == "__main__":
  sync_schedules()
