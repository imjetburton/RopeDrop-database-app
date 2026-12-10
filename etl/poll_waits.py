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

VALID_STATUSES = {"OPERATING", "DOWN", "CLOSED", "REFURBISHMENT"}


def poll_all_parks():
  conn = None
  cursor = None
  total_updated = 0

  try:
    conn = mysql.connector.connect(**DB_CONFIG)
    cursor = conn.cursor()

    cursor.execute("SELECT park_id FROM parks WHERE is_active = 1")
    park_ids = [row[0] for row in cursor.fetchall()]

    upsert_attraction = """
            INSERT INTO attractions (attraction_id, park_id, name, status, wait_time_minutes)
            VALUES (%s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                name = VALUES(name),
                status = VALUES(status),
                wait_time_minutes = VALUES(wait_time_minutes)
        """

    insert_history = """
            INSERT INTO wait_time_records (attraction_id, status, wait_time_minutes)
            VALUES (%s, %s, %s)
        """

    for park_id in park_ids:
      try:
        resp = requests.get(
            f"https://api.themeparks.wiki/v1/entity/{park_id}/live", timeout=15
        )
        if resp.status_code != 200:
          print(
              f"[{datetime.now()}] Skipping {park_id}: HTTP {resp.status_code}"
          )
          continue

        for item in resp.json().get("liveData", []):
          if item.get("entityType") != "ATTRACTION":
            continue

          attr_id = item["id"]
          name = item["name"][:128]
          status = (
              item.get("status")
              if item.get("status") in VALID_STATUSES
              else "CLOSED"
          )

          standby = item.get("queue", {}).get("STANDBY", {})
          raw_wait = standby.get("waitTime")
          wait_mins = int(raw_wait) if raw_wait is not None else None

          cursor.execute(
              upsert_attraction, (attr_id, park_id, name, status, wait_mins)
          )
          cursor.execute(insert_history, (attr_id, status, wait_mins))
          total_updated += 1

        conn.commit()
      except Exception as park_err:
        conn.rollback()
        print(f"[{datetime.now()}] Error polling {park_id}: {park_err}")

      time.sleep(0.25)

    print(
        f"[{datetime.now()}] Poll complete: {total_updated} attractions updated"
        f" across {len(park_ids)} parks."
    )

  except mysql.connector.Error as db_err:
    print(f"[{datetime.now()}] Database connection error: {db_err}")
  finally:
    if cursor:
      cursor.close()
    if conn and conn.is_connected():
      conn.close()


if __name__ == "__main__":
  poll_all_parks()
