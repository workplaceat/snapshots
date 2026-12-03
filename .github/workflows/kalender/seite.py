# -*- coding: utf-8 -*-
"""
Seite: die Wochenübersicht als HTML (1920×1080, reines HTML + CSS, kein JavaScript).

- Lädt sich alle 30 Minuten selbst neu (wie die Snapshot-Seiten)
- Aktueller Tag: dezente grüne Umrandung; Fußzeile immer am Seitenende
- Branding: Kopfzeilen-Grün fest im Code (#527A42), Logo aus assets/ eingebettet

Aussehen nicht ändern (Vorgabe des Nutzers, siehe CLAUDE.md): Die Seite füllt das Bild auf dem TV korrekt.
"""

from __future__ import annotations

import base64
import html
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List

# Logo liegt im Repo und wird als data:-URI eingebettet (keine Abhängigkeit von einem fremden CDN).
# Quelle: https://cdn.riverty.design/logo/riverty-logomark-green.svg
LOGO_DATEI = Path(__file__).resolve().parents[3] / "assets" / "riverty-logomark-green.svg"


def logo_data_uri() -> str:
    daten = base64.b64encode(LOGO_DATEI.read_bytes()).decode("ascii")
    return f"data:image/svg+xml;base64,{daten}"


def render_html(
    week_events: Dict[date, List[Dict[str, Any]]],
    monday_local: date,
    friday_local: date,
    now_local_dt: datetime,
) -> str:
    calendar_week = now_local_dt.isocalendar()[1]
    tz_local = now_local_dt.tzinfo  # type: ignore
    timestamp_local = datetime.now(tz_local).strftime("%d.%m.%Y um %H:%M:%S Uhr")

    def fmt_short(d: date) -> str:
        return d.strftime("%d.%m.")

    date_range_str = f"{fmt_short(monday_local)}–{fmt_short(friday_local)}"
    today_local_date = now_local_dt.date()

    days = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag"]

    parts: List[str] = []
    parts.append(f"""<!DOCTYPE html>
<html lang="de">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=1920, initial-scale=1">
<meta http-equiv="refresh" content="1800">
<title>Öffentlicher Wochenplan</title>
<style>
:root {{
  --bg: #f5f6f8;
  --card: #ffffff;
  --text: #1f2937;
  --muted: #6b7280;
  --border: #e5e7eb;
  --radius: 12px;

  --brand: #527A42;      /* Kopfzeilen-Grün (R82 G122 B66 / #527A42) */
  --brand2: #527A42;
  --accent: #4f9f5a;     /* Badges/Hervorhebung */
  --accent-soft: #eaf6ee;
}}

* {{ box-sizing: border-box; }}
html, body {{ height: 100%; }}
body {{
  margin: 0;
  background: var(--bg);
  color: var(--text);
  font: 21px/1.42 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial;
  display: flex;
  flex-direction: column;
  min-height: 100vh;
}}

header.topbar {{
  background: linear-gradient(135deg, var(--brand), var(--brand2));
  color: #fff;
  padding: 48px 32px 56px;
}}
.topbar-inner {{
  display: flex;
  align-items: center;
  margin-left: 0;
  margin-right: auto;
  flex-wrap: wrap;
}}
.logo {{
  margin-right: 72px;
  background: rgba(255, 255, 255, .9);
  border-radius: 999px;
  padding: 26px;
  min-width: 132px;
  min-height: 132px;
  display: flex; align-items: center; justify-content: center;
  box-shadow: 0 20px 44px rgba(0,0,0,.18);
}}
.logo img {{ width: 74px; height: 74px; display: block; }}
.headline {{
  display: flex;
  flex-direction: column;
  min-width: min(560px, 100%);
  padding-left: 8px;
}}
.headline > * + * {{ margin-top: 18px; }}
.headline-text {{
  display: flex;
  flex-direction: column;
}}
.headline-text > * + * {{ margin-top: 12px; }}
.title-meta {{
  font-size: 30px;
  font-weight: 600;
  letter-spacing: .24px;
  line-height: 1.14;
  opacity: .94;
}}
.title {{
  font-weight: 700;
  font-size: 48px;
  line-height: 1.08;
  letter-spacing: .3px;
}}
.sub {{
  font-size: 24px;
  font-weight: 500;
  letter-spacing: .18px;
  opacity: .92;
}}

main.container {{ padding: 16px 20px 8px; flex: 1; }}

.grid {{
  display: grid;
  grid-template-columns: repeat(5, 1fr);
  margin: 0 -12px;
  align-items: stretch;
}}

.day {{
  background: var(--card);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  box-shadow: 0 6px 18px rgba(0,0,0,.06);
  min-height: 380px;
  margin: 0 12px;
  display: flex; flex-direction: column;
}}
.day-header {{
  padding: 22px 24px;
  border-bottom: 1px solid var(--border);
  display: flex; align-items: baseline; justify-content: space-between;
  background: linear-gradient(180deg, rgba(0,0,0,.02), transparent);
}}
.day-name {{ font-weight: 700; font-size: 24px; }}
.day-date {{ color: var(--muted); font-size: 18px; }}

.day.today {{
  border-color: rgba(79,159,90,.55);
  box-shadow: 0 0 0 3px rgba(79,159,90,.14), 0 6px 18px rgba(0,0,0,.06);
}}
.day.today .day-header {{
  background: linear-gradient(180deg, var(--accent-soft), transparent);
  border-bottom-color: rgba(79,159,90,.35);
}}

.events {{
  padding: 22px 24px 26px;
  display: flex;
  flex-direction: column;
}}
.events > * + * {{ margin-top: 18px; }}
.event {{
  background: linear-gradient(180deg, rgba(79,159,90,.08), rgba(79,159,90,.02));
  border: 1px solid rgba(79,159,90,.28);
  border-radius: var(--radius);
  padding: 20px 22px 22px;
  box-shadow: 0 10px 24px rgba(0,0,0,.06);
  display: flex;
  flex-direction: column;
}}
.event > * + * {{ margin-top: 12px; }}
.event-time {{
  margin: 0;
  font-size: 24px;
  font-weight: 700;
  letter-spacing: .2px;
  color: var(--brand);
}}
.event-body {{
  font-size: 18px;
  line-height: 1.55;
  color: var(--text);
}}
.summary {{
  margin: 0;
  font-weight: 600;
}}
.event-body .meta {{ font-size: 16px; color: var(--muted); margin-top: 6px; }}

.no-events {{
  color: var(--muted);
  text-align: center;
  padding: 28px 16px 32px;
  font-style: italic;
}}

footer.foot {{
  color: #6b7280; font-size: 13px; text-align: center; padding: 6px 0 12px;
  margin-top: auto;
}}
</style>
</head>
<body>
<header class="topbar" role="banner">
  <div class="topbar-inner">
    <div class="logo" aria-hidden="true">
      <img src="{logo_data_uri()}" alt="Riverty Logo">
    </div>
    <div class="headline">
      <div class="headline-text">
        <div class="title">Öffentlicher Wochenplan</div>
        <div class="title-meta">Kalenderwoche {calendar_week}</div>
      </div>
      <div class="sub">{date_range_str}</div>
    </div>
  </div>
</header>

<main class="container" role="main">
  <section class="grid" aria-label="Wochentage">""")

    for i, day_name in enumerate(days):
        current_date = monday_local + timedelta(days=i)
        events = week_events.get(current_date, [])
        # Ganztägig zuerst, dann Startzeit, dann Titel
        events.sort(key=lambda x: (not x["is_all_day"], x["start_time"], x["summary"].lower()))
        is_today_cls = " today" if current_date == today_local_date else ""

        parts.append(
            "".join(
                [
                    f'<article class="day{is_today_cls}" aria-labelledby="d{i}-label">',
                    f'<div class="day-header"><div id="d{i}-label" class="day-name">{day_name}</div>',
                    f'<div class="day-date">{current_date.strftime("%d.%m.")}</div></div>',
                    '<div class="events">',
                ]
            )
        )

        if not events:
            parts.append('<div class="no-events">–</div>')
        else:
            for ev in events:
                loc_html = ""
                if ev.get("location"):
                    loc_html = f'<div class="meta">{html.escape(ev["location"])}</div>'
                body_html = f'<div class="summary">{ev["summary"]}</div>{loc_html}'
                parts.append(
                    "".join(
                        [
                            f'<article class="event"><h3 class="event-time">{ev["time"]}</h3>',
                            f'<div class="event-body">{body_html}</div></article>',
                        ]
                    )
                )

        parts.append("</div></article>")

    parts.append(
        f'</section></main><footer class="foot" role="contentinfo">Kalender zuletzt aktualisiert am {timestamp_local}</footer></body></html>'
    )
    return "".join(parts)
