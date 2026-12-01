"""
performance_analysis/services/games_summary.py

Games summary table (Games / Win / Draw / Lose + total) for every reporting
period, plus the data for a win/draw/lose pie chart.

Reads only the `results` list from generate_team_match_analysis().

    games_summary = build_games_summary(results)
"""

import re
from datetime import date


def _format_date(value):
    """'2026-10-05' -> '05 Oct 2026' (falls back to the raw value)."""
    try:
        return date.fromisoformat(value).strftime("%d %b %Y")
    except (TypeError, ValueError):
        return value or ""


def _column_sort_key(column):
    """Oldest age group first (U20, U17...), non-numeric (Development) last."""
    match = re.search(r"\d+", column["label"])
    if match:
        return (0, -int(match.group()), column["team_name"])
    return (1, 0, column["label"].lower())


def _pct(part, whole):
    return round(part / whole * 100, 1) if whole else 0


def _result_percentages(won, drawn, lost):
    """Win / draw / lose percentages that always add up to 100."""
    total = won + drawn + lost
    if not total:
        return 0, 0, 0
    win = round(won / total * 100, 1)
    draw = round(drawn / total * 100, 1)
    # '+ 0.0' turns a tiny negative rounding result (-0.0) into 0.0
    loss = max(round(100 - win - draw, 1), 0.0) + 0.0
    return win, draw, loss


def build_games_summary(results):
    periods = {}

    for row in results:
        period = periods.setdefault(row["period_id"], {
            "period_id": row["period_id"],
            "period_name": row["period_name"],
            "start_date": _format_date(row.get("start_date")),
            "end_date": _format_date(row.get("end_date")),
            "teams": [],
        })

        label = row.get("age_group") or row["team_name"]

        period["teams"].append({
            "team_id": row["team_id"],
            "team_name": row["team_name"],
            "label": str(label),
            "played": row.get("played", 0) or 0,
            "won": row.get("won", 0) or 0,
            "drawn": row.get("drawn", 0) or 0,
            "lost": row.get("lost", 0) or 0,
        })

    summaries = []

    for period in periods.values():
        teams = period["teams"]

        # Two teams in the same age group: keep the columns distinguishable.
        label_counts = {}
        for team in teams:
            label_counts[team["label"]] = label_counts.get(team["label"], 0) + 1

        for team in teams:
            if label_counts[team["label"]] > 1:
                team["label"] = f"{team['label']} ({team['team_name']})"
            team["subtitle"] = (
                team["team_name"] if team["team_name"] != team["label"] else ""
            )
            team["win_percentage"] = _pct(team["won"], team["played"])

        teams.sort(key=_column_sort_key)

        totals = {
            key: sum(team[key] for team in teams)
            for key in ("played", "won", "drawn", "lost")
        }
        win_pct, draw_pct, loss_pct = _result_percentages(
            totals["won"], totals["drawn"], totals["lost"]
        )
        totals["win_percentage"] = win_pct
        totals["draw_percentage"] = draw_pct
        totals["loss_percentage"] = loss_pct

        period["totals"] = totals

        # Data for the pie chart (TOTAL column)
        period["pie"] = {
            "labels": ["Win", "Draw", "Lose"],
            "values": [totals["won"], totals["drawn"], totals["lost"]],
            "percentages": [win_pct, draw_pct, loss_pct],
        }

        summaries.append(period)

    return summaries
