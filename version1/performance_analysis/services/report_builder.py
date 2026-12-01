from .match_analysis import generate_team_match_analysis
from .period_comparison import build_period_comparisons
from .performance_insights import generate_all_performance_insights

from version1.performance_analysis.services.player_analysis import (get_player_stats,)
from version1.performance_analysis.services.match_analysis import (get_period_teams, get_finished_matches,)

from version1.teams_app.models import Team
from version1.performance_analysis.services.technical_analysis import build_technical_analysis
from version1.performance_analysis.models import AnalysisPeriodSquadPhoto

from version1.performance_analysis.services.insights_engine import build_deep_analysis
from version1.performance_analysis.services.games_summary import build_games_summary
from version1.performance_analysis.services.league_table import build_league_tables


def build_player_analysis(analysis):
    player_analysis = []

    for period in analysis.periods.order_by("order"):
        team_ids = get_period_teams(analysis, period)

        teams = Team.objects.filter(
            id__in=team_ids,
            team_type="OUR_TEAM",
        )

        period_teams = []

        for team in teams:
            matches = get_finished_matches(period, [team.id])
            match_ids = [match.id for match in matches]

            stats = get_player_stats(team, match_ids)
            period_teams.append(stats)

        player_analysis.append({
            "period_id": period.id,
            "period_name": period.name,
            "teams": period_teams,
        })

    return player_analysis


def build_analysis_report(analysis):
    # Generate statistics
    results = generate_team_match_analysis(analysis)
    player_analysis = build_player_analysis(analysis)
    technical_analysis = build_technical_analysis(analysis)
    deep_analysis = build_deep_analysis(
        analysis, results, player_analysis=player_analysis
    )
    games_summary = build_games_summary(results)
    league_tables = build_league_tables(analysis)

    # Compare periods
    comparisons = build_period_comparisons(analysis, results)

    # Generate football insights
    insights = generate_all_performance_insights(comparisons)

    periods = list(
        analysis.periods.all().order_by("order")
    )

    # Get the selected teams across all reporting periods
    selected_team_ids = set()

    for period in periods:
        selected_team_ids.update(
            get_period_teams(analysis, period)
        )

    # Get the Azam FC logo from one of the selected academy teams
    team_logo = (
        Team.objects
        .filter(
            id__in=selected_team_ids,
            team_type="OUR_TEAM",
            logo__isnull=False,
        )
        .exclude(logo="")
        .order_by("id")
        .first()
    )

    team_logo_path = (
        team_logo.logo.name
        if team_logo and team_logo.logo
        else ""
    )

    period_data = [
        {
            "id": period.id,
            "name": period.name,
            "start_date": period.start_date.isoformat(),
            "end_date": period.end_date.isoformat(),
        }
        for period in periods
    ]

    # Prepare selected squad photos for each reporting period
    squad_photos = []

    photo_selections = (
        AnalysisPeriodSquadPhoto.objects
        .filter(period__analysis=analysis)
        .select_related(
            "period",
            "team",
            "squad_photo",
        )
        .order_by("period__order", "team__name")
    )

    for selection in photo_selections:
        photo = selection.squad_photo

        squad_photos.append({
            "period_id": selection.period_id,
            "period_name": selection.period.name,
            "team_id": selection.team_id,
            "team_name": selection.team.name,
            "photo_id": photo.id,
            "photo_path": photo.photo.name if photo.photo else "",
            # The template reads photo_url, so provide it here.
            "photo_url": photo.photo.url if photo.photo else "",
            "photo_date": photo.photo_date.isoformat(),
            "label": photo.label,
            "notes": photo.notes,
        })

    # Get unique teams
    teams = {}

    for row in results:
        teams[row["team_id"]] = {
            "id": row["team_id"],
            "name": row["team_name"],
            "age_group": row["age_group"],
        }

    # Per-game metrics from the deep analysis, indexed for fast lookup:
    # {team_id: {period_id: enriched_period_row}}
    deep_by_team = {
        t["team_id"]: {p["period_id"]: p for p in t["periods"]}
        for t in deep_analysis["teams"]
    }

    per_game_metrics = [
        "points_per_game",
        "goals_for_per_game",
        "goals_against_per_game",
    ]

    # Prepare chart data for each team
    team_charts = []

    for team_id, team in teams.items():
        team_results = {
            row["period_id"]: row
            for row in results
            if row["team_id"] == team_id
        }
        team_deep = deep_by_team.get(team_id, {})

        chart = {
            "team_id": team_id,
            "team_name": team["name"],
            "age_group": team["age_group"],
            "labels": [],
            "points": [],
            "goals_for": [],
            "goals_against": [],
            "win_percentage": [],
            "shots": [],
            "shooting_accuracy": [],
            "pass_accuracy": [],
            # per-game series (charts should use these, not raw totals)
            "points_per_game": [],
            "goals_for_per_game": [],
            "goals_against_per_game": [],
            # True where a period has too few matches to trust
            "low_sample": [],
        }

        for period in periods:
            row = team_results.get(period.id)
            deep_row = team_deep.get(period.id)

            chart["labels"].append(period.name)

            for metric in [
                "points",
                "goals_for",
                "goals_against",
                "win_percentage",
                "shots",
                "shooting_accuracy",
                "pass_accuracy",
            ]:
                chart[metric].append(
                    row.get(metric, 0) if row else None
                )

            for metric in per_game_metrics:
                chart[metric].append(
                    deep_row[metric] if deep_row else None
                )

            chart["low_sample"].append(
                bool(deep_row and deep_row["low_sample"])
            )

        team_charts.append(chart)

    return {
        
        "team_logo_path": team_logo_path,

        "analysis": {
            "id": analysis.id,
            "name": analysis.name,
            "description": analysis.description,
            "analysis_type": analysis.analysis_type,
            "comparison_mode": analysis.comparison_mode,
        },
        "periods": period_data,
        "teams": list(teams.values()),
        "results": results,
        "comparisons": comparisons,
        "insights": insights,
        "team_charts": team_charts,
        "player_analysis": player_analysis,
        "technical_analysis": technical_analysis,
        "squad_photos": squad_photos,
        "deep_analysis": deep_analysis,
        "games_summary": games_summary,
        "league_tables": league_tables,
       
    }
