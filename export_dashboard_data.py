from __future__ import annotations

import json
import sqlite3
from pathlib import Path

DB_PATH = Path("smart_ev_system.db")
OUTPUT_PATH = Path("web/data.js")


def rows_to_dicts(cursor: sqlite3.Cursor, query: str, params: tuple = ()):
    rows = cursor.execute(query, params).fetchall()
    cols = [c[0] for c in cursor.description]
    return [dict(zip(cols, row)) for row in rows]


def main() -> None:
    if not DB_PATH.exists():
        raise FileNotFoundError("smart_ev_system.db not found. Run seed_sample_data.py first.")

    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.cursor()

        totals = rows_to_dicts(
            cur,
            """
            SELECT
                (SELECT COUNT(*) FROM iot_readings) AS total_readings,
                (SELECT ROUND(SUM(energy_saved_kwh), 2) FROM iot_readings) AS total_saved_kwh,
                (SELECT ROUND(AVG(battery_soc), 2) FROM iot_readings) AS avg_battery_soc,
                (SELECT ROUND(SUM(ev_energy_from_saved_kwh), 2) FROM iot_readings) AS ev_reused_kwh,
                (SELECT COUNT(*) FROM charging_sessions) AS total_sessions,
                (SELECT ROUND(SUM(session_cost), 2) FROM charging_sessions) AS total_revenue
            """,
        )[0]

        duplicate_counts = rows_to_dicts(
            cur,
            """
            SELECT
                (SELECT COUNT(*) FROM (
                    SELECT ts, zone, occupancy_detected, current_amp, load_kw, energy_saved_kwh,
                           battery_soc, ev_energy_from_saved_kwh, auto_cutoff_event, appliance_state,
                           COUNT(*) c
                    FROM iot_readings
                    GROUP BY ts, zone, occupancy_detected, current_amp, load_kw, energy_saved_kwh,
                             battery_soc, ev_energy_from_saved_kwh, auto_cutoff_event, appliance_state
                    HAVING COUNT(*) > 1
                )) AS duplicated_iot_groups,
                (SELECT COUNT(*) FROM (
                    SELECT vehicle_id, station_id, started_at, ended_at, energy_kwh,
                           price_per_kwh, session_cost, payment_status, COUNT(*) c
                    FROM charging_sessions
                    GROUP BY vehicle_id, station_id, started_at, ended_at, energy_kwh,
                             price_per_kwh, session_cost, payment_status
                    HAVING COUNT(*) > 1
                )) AS duplicated_session_groups
            """,
        )[0]

        zone_saved = rows_to_dicts(
            cur,
            """
            SELECT zone, ROUND(SUM(energy_saved_kwh), 2) AS saved_kwh
            FROM iot_readings
            GROUP BY zone
            ORDER BY saved_kwh DESC
            """,
        )

        daily_trend = rows_to_dicts(
            cur,
            """
            SELECT DATE(ts) AS day,
                   ROUND(SUM(load_kw), 2) AS load_kw,
                   ROUND(SUM(energy_saved_kwh), 2) AS saved_kwh,
                   ROUND(SUM(ev_energy_from_saved_kwh), 2) AS ev_kwh
            FROM iot_readings
            GROUP BY DATE(ts)
            ORDER BY DATE(ts)
            """,
        )

        appliance_state = rows_to_dicts(
            cur,
            """
            SELECT appliance_state, COUNT(*) AS count
            FROM iot_readings
            GROUP BY appliance_state
            ORDER BY count DESC
            """,
        )

    payload = {
        "totals": totals,
        "duplicates": duplicate_counts,
        "zone_saved": zone_saved,
        "daily_trend": daily_trend,
        "appliance_state": appliance_state,
    }

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text("window.dashboardData = " + json.dumps(payload, indent=2) + ";\n", encoding="utf-8")
    print(f"Wrote {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
