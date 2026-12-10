import os
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
import mysql.connector

load_dotenv()

app = FastAPI()


def get_db_connection():
    return mysql.connector.connect(
        host=os.getenv("DB_HOST", "127.0.0.1"),
        port=int(os.getenv("DB_PORT", 3308)),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        database=os.getenv("DB_NAME")
    )


@app.get("/api/ride-history")
def get_ride_history(attraction_id: str):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("""
            SELECT
                DATE(COALESCE(
                    CONVERT_TZ(w.recorded_at, @@session.time_zone, COALESCE(p.timezone, 'America/Chicago')),
                    w.recorded_at
                )) AS local_date,
                DATE_FORMAT(
                    COALESCE(
                        CONVERT_TZ(w.recorded_at, @@session.time_zone, COALESCE(p.timezone, 'America/Chicago')),
                        w.recorded_at
                    ),
                    '%m/%d'
                ) AS date_str,
                DATEDIFF(
                    DATE(COALESCE(
                        CONVERT_TZ(NOW(), @@session.time_zone, COALESCE(p.timezone, 'America/Chicago')),
                        NOW()
                    )),
                    DATE(COALESCE(
                        CONVERT_TZ(w.recorded_at, @@session.time_zone, COALESCE(p.timezone, 'America/Chicago')),
                        w.recorded_at
                    ))
                ) AS days_ago,
                ROUND(AVG(w.wait_time_minutes)) AS avg_wait
            FROM wait_time_records w
            JOIN attractions a ON w.attraction_id = a.attraction_id
            JOIN parks p ON a.park_id = p.park_id
            WHERE w.attraction_id = %s
              AND w.wait_time_minutes IS NOT NULL
              AND w.status = 'OPERATING'
              AND w.recorded_at >= DATE_SUB(NOW(), INTERVAL 6 DAY)
            GROUP BY local_date, date_str, days_ago
            HAVING days_ago BETWEEN 0 AND 4
            ORDER BY local_date DESC
        """, (attraction_id,))
        rows = cursor.fetchall()

        history = []
        for r in rows:
            label = f"{r['date_str']} (today)" if r["days_ago"] == 0 else r["date_str"]

            history.append({
                "label": label,
                "avg_wait": int(r["avg_wait"]) if r["avg_wait"] is not None else None
            })

        return history
    finally:
        cursor.close()
        conn.close()


@app.get("/api/stats")
def get_global_stats():
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("""
            SELECT COUNT(DISTINCT s.park_id) AS open_parks
            FROM park_schedules s
            JOIN parks p ON s.park_id = p.park_id
            WHERE s.opening_time IS NOT NULL
              AND s.closing_time IS NOT NULL
              AND (
                (s.closing_time > s.opening_time
                 AND s.date = DATE(CONVERT_TZ(NOW(), @@session.time_zone, COALESCE(p.timezone, 'America/Chicago')))
                 AND TIME(CONVERT_TZ(NOW(), @@session.time_zone, COALESCE(p.timezone, 'America/Chicago'))) >= s.opening_time
                 AND TIME(CONVERT_TZ(NOW(), @@session.time_zone, COALESCE(p.timezone, 'America/Chicago'))) < s.closing_time)
                OR
                (s.closing_time <= s.opening_time
                 AND (
                   (s.date = DATE(CONVERT_TZ(NOW(), @@session.time_zone, COALESCE(p.timezone, 'America/Chicago')))
                    AND TIME(CONVERT_TZ(NOW(), @@session.time_zone, COALESCE(p.timezone, 'America/Chicago'))) >= s.opening_time)
                   OR
                   (s.date = DATE_SUB(DATE(CONVERT_TZ(NOW(), @@session.time_zone, COALESCE(p.timezone, 'America/Chicago'))), INTERVAL 1 DAY)
                    AND TIME(CONVERT_TZ(NOW(), @@session.time_zone, COALESCE(p.timezone, 'America/Chicago'))) < s.closing_time)
                 ))
              )
        """)
        open_parks = cursor.fetchone()["open_parks"] or 0

        cursor.execute("""
            SELECT
                ROUND(AVG(wait_time_minutes)) AS avg_wait,
                MAX(wait_time_minutes) AS max_wait,
                COUNT(*) AS operating_rides
            FROM attractions
            WHERE status = 'OPERATING'
              AND wait_time_minutes IS NOT NULL
        """)
        ride_stats = cursor.fetchone()

        return {
            "open_parks": open_parks,
            "avg_wait": int(ride_stats["avg_wait"]) if ride_stats["avg_wait"] is not None else 0,
            "max_wait": int(ride_stats["max_wait"]) if ride_stats["max_wait"] is not None else 0,
            "operating_rides": ride_stats["operating_rides"] or 0,
        }
    finally:
        cursor.close()
        conn.close()


@app.get("/api/schedule")
def get_park_schedule(park_id: str):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("""
            SELECT COUNT(*) AS is_open_now
            FROM park_schedules s
            JOIN parks p ON s.park_id = p.park_id
            WHERE s.park_id = %s
              AND s.opening_time IS NOT NULL
              AND s.closing_time IS NOT NULL
              AND (
                (s.closing_time > s.opening_time
                 AND s.date = DATE(CONVERT_TZ(NOW(), @@session.time_zone, COALESCE(p.timezone, 'America/Chicago')))
                 AND TIME(CONVERT_TZ(NOW(), @@session.time_zone, COALESCE(p.timezone, 'America/Chicago'))) >= s.opening_time
                 AND TIME(CONVERT_TZ(NOW(), @@session.time_zone, COALESCE(p.timezone, 'America/Chicago'))) < s.closing_time)
                OR
                (s.closing_time <= s.opening_time
                 AND (
                   (s.date = DATE(CONVERT_TZ(NOW(), @@session.time_zone, COALESCE(p.timezone, 'America/Chicago')))
                    AND TIME(CONVERT_TZ(NOW(), @@session.time_zone, COALESCE(p.timezone, 'America/Chicago'))) >= s.opening_time)
                   OR
                   (s.date = DATE_SUB(DATE(CONVERT_TZ(NOW(), @@session.time_zone, COALESCE(p.timezone, 'America/Chicago'))), INTERVAL 1 DAY)
                    AND TIME(CONVERT_TZ(NOW(), @@session.time_zone, COALESCE(p.timezone, 'America/Chicago'))) < s.closing_time)
                 ))
              )
        """, (park_id,))
        is_open_now = cursor.fetchone()["is_open_now"] > 0

        cursor.execute("""
            SELECT
                DATE_FORMAT(date, '%a, %b %e') AS date_label,
                TIME_FORMAT(opening_time, '%l:%i %p') AS open_str,
                TIME_FORMAT(closing_time, '%l:%i %p') AS close_str
            FROM park_schedules
            WHERE park_id = %s
              AND date BETWEEN CURDATE() AND DATE_ADD(CURDATE(), INTERVAL 30 DAY)
            ORDER BY date ASC
        """, (park_id,))
        upcoming = cursor.fetchall()

        return {
            "is_open": is_open_now,
            "upcoming": upcoming,
        }
    finally:
        cursor.close()
        conn.close()


@app.get("/api/parks")
def get_parks():
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT park_id, name FROM parks ORDER BY name ASC")
        return cursor.fetchall()
    finally:
        cursor.close()
        conn.close()


@app.get("/api/rides")
def get_rides_by_park(park_id: str):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("""
            SELECT attraction_id, name, wait_time_minutes, status
            FROM attractions
            WHERE park_id = %s
            ORDER BY
                CASE WHEN status = 'OPERATING' THEN 0 ELSE 1 END,
                wait_time_minutes DESC,
                name ASC
        """, (park_id,))
        return cursor.fetchall()
    finally:
        cursor.close()
        conn.close()


@app.get("/api/wait-time")
def read_wait_time(NoR: str):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("""
            SELECT name, wait_time_minutes, status
            FROM attractions
            WHERE name = %s
            LIMIT 1
        """, (NoR,))
        row = cursor.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="No wait time records found")
        return row
    finally:
        cursor.close()
        conn.close()