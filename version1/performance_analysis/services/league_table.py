"""
performance_analysis/services/league_table.py

League standings for the analysis report.

For every analysis period it finds the competitions the SELECTED teams played
in during that period, then builds the table of each competition from the
START of the competition season up to the period END date (inclusive).
Matches before the period start are therefore counted on purpose: a league
table is cumulative.

    league_tables = build_league_tables(analysis)

Rules
-----
* Only FINISHED matches count.
* A table is built per competition season (and per group, if the competition
  uses groups). Matches without competition_season fall back to
  competition + season.
* Ranking: points, goal difference, goals scored, then team name.
  (Head-to-head and other competition-specific tie-breakers are not applied.)
* Every team that appears in the competition's matches is ranked, so the table
  is only as complete as the matches stored in the Match table.
* Teams that did NOT play a match inside the period (start date to end date)
  are hidden. They are still ranked, so every visible team keeps its real
  league position (positions can therefore have gaps, e.g. 1, 2, 4, 5).
"""

from django.db.models import Q

from version1.matches_app.models import Match
from version1.performance_analysis.services.match_analysis import get_period_teams

FINISHED_STATUS = "FINISHED"
OUR_TEAM_TYPE = "OUR_TEAM"

# Set to a tuple of Competition.type values to build tables only for league
# competitions, e.g. ("LEAGUE",). None = every competition the teams played in.
LEAGUE_COMPETITION_TYPES = None

# True if ONE competition holds several age groups that must be ranked
# separately (needs Match.age_group filled in for every match).
SPLIT_BY_AGE_GROUP = False

# If the teams in a table have played this many games more / fewer than each
# other, warn that some matches may be missing.
INCOMPLETE_SPREAD = 3

EXCLUDED_COMPETITION_TYPES = ("Local Friendly",)  


# ------------------------------------------------------------- helpers
def _format_date(value):
    return value.strftime("%d %b %Y") if hasattr(value, "strftime") else (value or "")


def _league_key(match):
    if match.competition_season_id:
        return ("cs", match.competition_season_id)
    if match.competition_id:
        return ("c", match.competition_id, match.season)
    return None


def _competition(match):
    if match.competition_season_id:
        return match.competition_season.competition
    return match.competition


def _season_label(match):
    if match.competition_season_id:
        return match.competition_season.season
    return match.season


def _partition_key(match):
    key = _league_key(match)
    if key is None:
        return None
    group = (match.group or "").strip()
    age_group = match.age_group_id if SPLIT_BY_AGE_GROUP else None
    return (key, group, age_group)


def _standings(matches, up_to=None):
    """Ranked rows from the given matches (optionally only up to a date)."""
    stats = {}

    for match in matches:
        if up_to is not None and match.date > up_to:
            continue

        for team, goals_for, goals_against in (
            (match.home_team, match.home_score, match.away_score),
            (match.away_team, match.away_score, match.home_score),
        ):
            row = stats.setdefault(team.id, {
                "team_id": team.id,
                "team_name": team.name,
                "is_ours": getattr(team, "team_type", None) == OUR_TEAM_TYPE,
                "played": 0, "won": 0, "drawn": 0, "lost": 0,
                "goals_for": 0, "goals_against": 0, "points": 0,
            })

            row["played"] += 1
            row["goals_for"] += goals_for
            row["goals_against"] += goals_against

            if goals_for > goals_against:
                row["won"] += 1
                row["points"] += 3
            elif goals_for == goals_against:
                row["drawn"] += 1
                row["points"] += 1
            else:
                row["lost"] += 1

    rows = list(stats.values())

    for row in rows:
        row["goal_difference"] = row["goals_for"] - row["goals_against"]

    rows.sort(key=lambda r: (
        -r["points"], -r["goal_difference"], -r["goals_for"],
        r["team_name"].lower(),
    ))

    for position, row in enumerate(rows, start=1):
        row["position"] = position

    return rows


# ------------------------------------------------- pure table building
def build_period_tables(matches, selected_ids, previous_end=None,
                        period_start=None, period_end=None):
    """
    matches: every finished match of the relevant competitions up to the
    period end date. Returns one table per competition (and group) in which
    at least one selected team appears. No database access.

    period_start / period_end: teams with no match inside this window are
    hidden (they keep their real position in the ranking). Leave
    period_start as None to show every team.
    """
    partitions = {}

    for match in matches:
        key = _partition_key(match)
        if key is not None:
            partitions.setdefault(key, []).append(match)

    tables = []

    for partition_matches in partitions.values():
        rows = _standings(partition_matches)

        # Teams that played at least one match inside the period
        if period_start is None:
            active_ids = {row["team_id"] for row in rows}
        else:
            active_ids = set()
            for match in partition_matches:
                if match.date < period_start:
                    continue
                if period_end is not None and match.date > period_end:
                    continue
                active_ids.add(match.home_team.id)
                active_ids.add(match.away_team.id)

        if not any(
            row["team_id"] in selected_ids and row["team_id"] in active_ids
            for row in rows
        ):
            continue

        first = partition_matches[0]
        competition = _competition(first)

        if competition.type in EXCLUDED_COMPETITION_TYPES:
            continue


        if competition is None:
            continue

        if (LEAGUE_COMPETITION_TYPES
                and competition.type not in LEAGUE_COMPETITION_TYPES):
            continue

        previous_positions = {}
        if previous_end is not None:
            previous_positions = {
                row["team_id"]: row["position"]
                for row in _standings(partition_matches, up_to=previous_end)
            }

        for row in rows:
            previous = previous_positions.get(row["team_id"])
            # positive = moved up the table since the previous period end
            row["position_change"] = (
                previous - row["position"] if previous else None
            )
            row["is_selected"] = row["team_id"] in selected_ids

        played = [row["played"] for row in rows]
        warning = ""
        if max(played) - min(played) >= INCOMPLETE_SPREAD:
            warning = (
                f"Teams in this table have played between {min(played)} and "
                f"{max(played)} games. Some league matches may not be "
                f"recorded, so positions may be inaccurate."
            )

        visible_rows = [row for row in rows if row["team_id"] in active_ids]
        hidden_teams = len(rows) - len(visible_rows)

        group = (first.group or "").strip()
        season = _season_label(first)
        title = f"{competition.name} {season}".strip()
        if group:
            title = f"{title} - {group}"

        tables.append({
            "competition_id": competition.id,
            "competition_name": competition.name,
            "competition_type": competition.get_type_display(),
            "season": season,
            "group": group,
            "title": title,
            "matches_counted": len(partition_matches),
            "last_match_date": _format_date(
                max(m.date for m in partition_matches)),
            "selected_teams": [
                row["team_name"] for row in visible_rows if row["is_selected"]
            ],
            "warning": warning,
            "hidden_teams": hidden_teams,
            "rows": visible_rows,
        })

    tables.sort(key=lambda t: (t["competition_name"].lower(), t["group"]))
    return tables


# ------------------------------------------------------- database part
def build_league_tables(analysis):
    """One entry per analysis period, each with its league tables."""
    periods = list(analysis.periods.all().order_by("order"))
    output = []

    for index, period in enumerate(periods):
        selected_ids = set(get_period_teams(analysis, period))
        previous_end = periods[index - 1].end_date if index > 0 else None

        tables = []

        if selected_ids:
            # 1. Which leagues did the selected teams play in this period?
            period_matches = (
                Match.objects
                .filter(
                    date__range=(period.start_date, period.end_date),
                    result_status=FINISHED_STATUS,
                )
                .filter(
                    Q(home_team_id__in=selected_ids)
                    | Q(away_team_id__in=selected_ids)
                )
                .filter(
                    Q(competition_season__isnull=False)
                    | Q(competition__isnull=False)
                )
            )

            keys = {_league_key(m) for m in period_matches}
            keys.discard(None)

            season_ids = {k[1] for k in keys if k[0] == "cs"}
            competition_pairs = {(k[1], k[2]) for k in keys if k[0] == "c"}

            # 2. Every finished match of those leagues, from the start of the
            #    season up to the period end date (no lower date limit).
            league_filter = Q()
            if season_ids:
                league_filter |= Q(competition_season_id__in=season_ids)
            for competition_id, season in competition_pairs:
                league_filter |= Q(
                    competition_season__isnull=True,
                    competition_id=competition_id,
                    season=season,
                )

            if season_ids or competition_pairs:
                all_matches = list(
                    Match.objects
                    .filter(
                        league_filter,
                        result_status=FINISHED_STATUS,
                        date__lte=period.end_date,
                    )
                    .select_related(
                        "home_team", "away_team",
                        "competition", "competition_season__competition",
                    )
                    .order_by("date")
                )

                tables = build_period_tables(
                    all_matches, selected_ids, previous_end,
                    period_start=period.start_date,
                    period_end=period.end_date,
                )

        output.append({
            "period_id": period.id,
            "period_name": period.name,
            "as_of_date": _format_date(period.end_date),
            "tables": tables,
        })

    return output
