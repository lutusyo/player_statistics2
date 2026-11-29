"""
performance_analysis/services/insights_engine.py

Automatic, multi-team analysis built on top of the `results` list that
generate_team_match_analysis() already produces.

What it adds on top of build_period_comparisons():
  1. PER-GAME metrics (periods with different match counts are comparable)
  2. Sample-size flags (a 1-match period is never treated as a trend)
  3. Trend status per metric: IMPROVING / DECLINING / STABLE
     (knows that for goals conceded, LOWER is better)
  4. Consecutive-decline detection (e.g. attack falling 2 periods in a row)
  5. Results vs expectation (points won vs what goal difference suggests)
  6. Home / away split, clean sheets, blanks, draws, big wins / heavy defeats
  7. Player dependency (optional, uses your get_player_stats output)
  8. Ranking of all teams inside each period + league-wide movers
  9. Plain-English findings (strengths / concerns / data warnings)

Usage (inside your report-building code):

    from .insights_engine import build_deep_analysis
    report["deep_analysis"] = build_deep_analysis(
        analysis,
        results,                                  # from generate_team_match_analysis
        player_analysis=report.get("player_analysis"),   # optional
    )
"""

MIN_SAMPLE = 5            # fewer matches than this = low-confidence period
EXPECTED_EXPONENT = 1.5   # Pythagorean-style exponent for football

# key, label, higher_is_better, change smaller than this = STABLE
TREND_METRICS = [
    ("points_per_game", "Points per game", True, 0.25),
    ("win_percentage", "Win %", True, 10),
    ("goals_for_per_game", "Goals scored per game", True, 0.30),
    ("goals_against_per_game", "Goals conceded per game", False, 0.30),
    ("goal_difference_per_game", "Goal difference per game", True, 0.30),
    ("clean_sheet_percentage", "Clean sheet %", True, 10),
    ("failed_to_score_percentage", "Games without scoring %", False, 10),
    ("conversion_rate", "Shot conversion %", True, 3),
    ("shooting_accuracy", "Shooting accuracy %", True, 5),
    ("pass_accuracy", "Pass accuracy %", True, 3),
]


# ----------------------------------------------------------------- helpers
def _pct(n, d):
    return round(n / d * 100, 1) if d else None


def _per(n, d):
    return round(n / d, 2) if d else None


def _expected_points_pct(gf, ga):
    """Share of points a team with this GF/GA would normally earn."""
    if not (gf or ga):
        return 50.0
    k = EXPECTED_EXPONENT
    return round(gf ** k / (gf ** k + ga ** k) * 100, 1)


def _games_from_row(row):
    """Convert match_results into (is_home, goals_for, goals_against)."""
    name = row["team_name"]
    games = []
    for m in row.get("match_results") or []:
        is_home = m["home_team"] == name
        gf = m["home_score"] if is_home else m["away_score"]
        ga = m["away_score"] if is_home else m["home_score"]
        games.append((is_home, gf, ga))
    return games


def _points(gf, ga):
    return 3 if gf > ga else 1 if gf == ga else 0


# ------------------------------------------------------- per-period metrics
def enrich_row(row):
    """Add per-game and match-derived metrics to one team/period row."""
    played = row.get("played") or 0
    gf = row.get("goals_for") or 0
    ga = row.get("goals_against") or 0
    shots = row.get("shots") or 0

    m = {
        "period_id": row.get("period_id"),
        "period_name": row.get("period_name"),
        "team_id": row.get("team_id"),
        "team_name": row.get("team_name"),
        "age_group": row.get("age_group"),
        "played": played,
        "won": row.get("won", 0),
        "drawn": row.get("drawn", 0),
        "lost": row.get("lost", 0),
        "goals_for": gf,
        "goals_against": ga,
        "goal_difference": gf - ga,
        "points": row.get("points", 0),
        "win_percentage": row.get("win_percentage"),
        "points_per_game": _per(row.get("points", 0), played),
        "points_percentage": _pct(row.get("points", 0), played * 3),
        "goals_for_per_game": _per(gf, played),
        "goals_against_per_game": _per(ga, played),
        "goal_difference_per_game": _per(gf - ga, played),
        "draw_percentage": _pct(row.get("drawn", 0), played),
        "expected_points_percentage": _expected_points_pct(gf, ga) if played else None,
        "low_sample": played < MIN_SAMPLE,
        "shots": shots or None,
        "shooting_accuracy": row.get("shooting_accuracy"),
        "pass_accuracy": row.get("pass_accuracy"),
        "conversion_rate": _pct(gf, shots) if shots else None,
        "players_used": row.get("players_used"),
    }

    # derived from individual matches (None when match_results is missing)
    for key in ("clean_sheets", "clean_sheet_percentage", "failed_to_score",
                "failed_to_score_percentage", "big_wins", "heavy_defeats",
                "home_played", "home_points_per_game",
                "away_played", "away_points_per_game"):
        m[key] = None

    games = _games_from_row(row)
    if games:
        n = len(games)
        m["clean_sheets"] = sum(1 for _, f, a in games if a == 0)
        m["clean_sheet_percentage"] = _pct(m["clean_sheets"], n)
        m["failed_to_score"] = sum(1 for _, f, a in games if f == 0)
        m["failed_to_score_percentage"] = _pct(m["failed_to_score"], n)
        m["big_wins"] = sum(1 for _, f, a in games if f - a >= 3)
        m["heavy_defeats"] = sum(1 for _, f, a in games if a - f >= 3)
        for venue, flag in (("home", True), ("away", False)):
            subset = [g for g in games if g[0] == flag]
            m[f"{venue}_played"] = len(subset)
            m[f"{venue}_points_per_game"] = _per(
                sum(_points(f, a) for _, f, a in subset), len(subset)
            )
    return m


def compare(current, previous):
    """Metric-by-metric comparison with direction-aware status."""
    changes = []
    for key, label, higher_better, threshold in TREND_METRICS:
        cur, prev = current.get(key), previous.get(key)
        if cur is None or prev is None:
            continue
        delta = round(cur - prev, 2)
        if abs(delta) < threshold:
            status = "STABLE"
        else:
            status = "IMPROVING" if (delta > 0) == higher_better else "DECLINING"
        changes.append({
            "metric": key, "label": label,
            "previous": prev, "current": cur,
            "change": delta, "status": status,
        })
    return changes


def _decline_streak(periods, key, higher_better, threshold):
    """How many consecutive periods (ending at the latest) got worse."""
    streak = 0
    for i in range(len(periods) - 1, 0, -1):
        cur, prev = periods[i].get(key), periods[i - 1].get(key)
        if cur is None or prev is None:
            break
        delta = cur - prev
        worse = delta < -threshold if higher_better else delta > threshold
        if worse:
            streak += 1
        else:
            break
    return streak


# -------------------------------------------------------------- player data
def _player_lookup(player_analysis):
    """{(period_name, team_id): [player dicts]} from report['player_analysis']."""
    lookup = {}
    for period in player_analysis or []:
        for team in period.get("teams", []):
            lookup[(period.get("period_name"), team.get("team_id"))] = team
    return lookup


# ----------------------------------------------------------------- findings
def _finding(category, severity, message):
    return {"category": category, "severity": severity, "message": message}


def build_findings(periods, comparisons, player_lookup):
    """Plain-English findings for one team."""
    findings = []
    if not periods:
        return findings

    latest = periods[-1]
    name = latest["period_name"]

    # --- data-quality warnings
    for p in periods:
        if p["low_sample"]:
            findings.append(_finding(
                "Data quality", "info",
                f"{p['period_name']} has only {p['played']} match(es). "
                f"Treat it as a data point, not a trend."
            ))

    reliable = [p for p in periods if not p["low_sample"]]

    # --- latest vs previous reliable period
    if not latest["low_sample"] and len(reliable) >= 2:
        previous = reliable[-2]
        for c in compare(latest, previous):
            if c["status"] == "IMPROVING":
                findings.append(_finding(
                    "Strength", "positive",
                    f"{c['label']} improved from {c['previous']} to {c['current']} "
                    f"({c['change']:+}) vs {previous['period_name']}."
                ))
            elif c["status"] == "DECLINING":
                findings.append(_finding(
                    "Concern", "warning",
                    f"{c['label']} got worse: {c['previous']} to {c['current']} "
                    f"({c['change']:+}) vs {previous['period_name']}."
                ))

    # --- sustained declines (2+ periods in a row)
    for key, label, higher_better, threshold in TREND_METRICS:
        streak = _decline_streak(reliable, key, higher_better, threshold)
        if streak >= 2:
            findings.append(_finding(
                "Concern", "critical",
                f"{label} has worsened for {streak} consecutive periods."
            ))

    # --- imbalance: defence up, attack down (or the reverse)
    if len(reliable) >= 2 and not latest["low_sample"]:
        by_key = {c["metric"]: c for c in compare(latest, reliable[-2])}
        atk = by_key.get("goals_for_per_game")
        dfn = by_key.get("goals_against_per_game")
        if atk and dfn:
            if dfn["status"] == "IMPROVING" and atk["status"] == "DECLINING":
                findings.append(_finding(
                    "Balance", "warning",
                    "Improvement is defence-led while scoring is falling. "
                    "Results may be fragile against strong opponents."
                ))
            elif atk["status"] == "IMPROVING" and dfn["status"] == "DECLINING":
                findings.append(_finding(
                    "Balance", "warning",
                    "Scoring is up but the team is conceding more. "
                    "Defensive structure needs attention."
                ))

    # --- results vs expectation
    if not latest["low_sample"] and latest["points_percentage"] is not None:
        gap = latest["points_percentage"] - latest["expected_points_percentage"]
        if gap <= -10:
            findings.append(_finding(
                "Efficiency", "warning",
                f"{name}: won {latest['points_percentage']}% of points but goal "
                f"numbers suggest about {latest['expected_points_percentage']}%. "
                f"Points were dropped in close games (draws or narrow losses)."
            ))
        elif gap >= 10:
            findings.append(_finding(
                "Efficiency", "info",
                f"{name}: won {latest['points_percentage']}% of points vs about "
                f"{latest['expected_points_percentage']}% expected from goal numbers. "
                f"Some regression is possible."
            ))

    # --- home vs away
    hp, ap = latest["home_points_per_game"], latest["away_points_per_game"]
    if (hp is not None and ap is not None
            and (latest["home_played"] or 0) >= 3
            and (latest["away_played"] or 0) >= 3
            and abs(hp - ap) >= 1.0):
        better, worse = ("home", "away") if hp > ap else ("away", "home")
        findings.append(_finding(
            "Venue", "warning",
            f"{name}: much stronger {better} ({max(hp, ap)} pts/game) "
            f"than {worse} ({min(hp, ap)} pts/game)."
        ))

    # --- draws and blanks
    if (latest["draw_percentage"] or 0) >= 30 and not latest["low_sample"]:
        findings.append(_finding(
            "Closing games", "warning",
            f"{name}: {latest['draw_percentage']}% of games were draws. "
            f"Check how many were games we were leading."
        ))
    if (latest["failed_to_score_percentage"] or 0) >= 25 and not latest["low_sample"]:
        findings.append(_finding(
            "Attack", "warning",
            f"{name}: failed to score in {latest['failed_to_score']} of "
            f"{latest['played']} games."
        ))
    if (latest["heavy_defeats"] or 0) > 0:
        findings.append(_finding(
            "Defence", "warning",
            f"{name}: {latest['heavy_defeats']} heavy defeat(s) (3+ goals margin)."
        ))

    # --- finishing efficiency
    if latest["shots"] and latest["conversion_rate"] is not None:
        if latest["conversion_rate"] < 8:
            findings.append(_finding(
                "Finishing", "warning",
                f"{name}: shot conversion is {latest['conversion_rate']}%. "
                f"Chances are being created but not converted."
            ))

    # --- player dependency
    team = player_lookup.get((latest["period_name"], latest["team_id"]))
    if team:
        players = team.get("players", [])
        total_goals = sum(p.get("goals", 0) for p in players)
        if total_goals >= 6:
            top = max(players, key=lambda p: p.get("goals", 0))
            share = round(top["goals"] / total_goals * 100)
            if share >= 40:
                findings.append(_finding(
                    "Dependency", "warning",
                    f"{name}: {top['player_name']} scored {share}% of the team's "
                    f"player goals ({top['goals']}/{total_goals}). "
                    f"Attack relies heavily on one player."
                ))

    return findings


# ------------------------------------------------------------- ranking
def rank_teams_per_period(enriched_rows):
    """Add rank-in-period (by points/game, then GD/game, then GF/game)."""
    by_period = {}
    for row in enriched_rows:
        by_period.setdefault(row["period_id"], []).append(row)

    for rows in by_period.values():
        rows.sort(
            key=lambda r: (
                r["points_per_game"] or 0,
                r["goal_difference_per_game"] or 0,
                r["goals_for_per_game"] or 0,
            ),
            reverse=True,
        )
        for position, row in enumerate(rows, start=1):
            row["rank_in_period"] = position
            row["teams_in_period"] = len(rows)


# ------------------------------------------------------------- cumulative
def build_cumulative(team_rows):
    """Season-to-date totals for a team, recomputed through enrich_row."""
    def total(key):
        return sum((r.get(key) or 0) for r in team_rows)

    combined = {
        "period_id": None, "period_name": "All periods",
        "team_id": team_rows[0]["team_id"],
        "team_name": team_rows[0]["team_name"],
        "age_group": team_rows[0].get("age_group"),
        "played": total("played"), "won": total("won"),
        "drawn": total("drawn"), "lost": total("lost"),
        "goals_for": total("goals_for"), "goals_against": total("goals_against"),
        "points": total("points"),
        "shots": total("shots"),
        "match_results": [m for r in team_rows for m in (r.get("match_results") or [])],
    }
    combined["win_percentage"] = _pct(combined["won"], combined["played"])
    return enrich_row(combined)


# ------------------------------------------------------------- main entry
def build_deep_analysis(analysis, results, player_analysis=None):
    """
    Returns:
      {
        "teams":  [ per-team analysis ... ],
        "league": {"most_improved": [...], "biggest_decline": [...]},
        "settings": {...}
      }
    """
    period_order = {p.id: i for i, p in enumerate(analysis.periods.all().order_by("order"))}
    lookup = _player_lookup(player_analysis)

    enriched = [enrich_row(row) for row in results]
    rank_teams_per_period(enriched)

    raw_by_key = {(r["period_id"], r["team_id"]): r for r in results}
    teams = {}
    for row in enriched:
        teams.setdefault(row["team_id"], []).append(row)

    output, movers = [], []

    for team_id, rows in teams.items():
        rows.sort(key=lambda r: period_order.get(r["period_id"], 0))

        comparisons = []
        for prev, cur in zip(rows, rows[1:]):
            comparisons.append({
                "period_name": cur["period_name"],
                "previous_period_name": prev["period_name"],
                "reliable": not (cur["low_sample"] or prev["low_sample"]),
                "metrics": compare(cur, prev),
            })

        # cumulative uses raw rows so match_results can be merged
        cumulative = build_cumulative(
            [raw_by_key[(r["period_id"], team_id)] for r in rows]
        )

        findings = build_findings(rows, comparisons, lookup)

        output.append({
            "team_id": team_id,
            "team_name": rows[0]["team_name"],
            "age_group": rows[0]["age_group"],
            "periods": rows,
            "comparisons": comparisons,
            "cumulative": cumulative,
            "findings": findings,
        })

        reliable_comps = [c for c in comparisons if c["reliable"]]
        if reliable_comps:
            ppg = next((m for m in reliable_comps[-1]["metrics"]
                        if m["metric"] == "points_per_game"), None)
            if ppg:
                movers.append({
                    "team_name": rows[0]["team_name"],
                    "period_name": reliable_comps[-1]["period_name"],
                    "change": ppg["change"],
                    "previous": ppg["previous"],
                    "current": ppg["current"],
                })

    movers.sort(key=lambda m: m["change"], reverse=True)
    return {
        "teams": output,
        "league": {
            "most_improved": [m for m in movers if m["change"] > 0][:3],
            "biggest_decline": [m for m in reversed(movers) if m["change"] < 0][:3],
        },
        "settings": {
            "min_sample": MIN_SAMPLE,
            "note": ("Per-game metrics are used so periods with different "
                     "match counts are comparable."),
        },
    }
