
from collections import defaultdict

from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.utils.dateparse import parse_date

from version1.teams_app.models import Team

from ..models.previous_models import (
    TrainingMinutes,
    PlayerTrainingMinutes,
    TrainingSessionType,
    TrainingParticipationType,
)


def summarize_player_records(records, team_label=None):

    players = {}

    for record in records:

        player_id = record.player_id

        if player_id not in players:
            players[player_id] = {
                "player": record.player,
                "minutes": 0,
                "sessions": 0,
                "teams": set(),
            }

        players[player_id]["minutes"] += record.minutes
        players[player_id]["sessions"] += 1

        if team_label:
            label = team_label(record)
            if label:
                players[player_id]["teams"].add(label)

    result = list(players.values())

    for item in result:
        item["teams"] = ", ".join(sorted(item["teams"])) or "-"

    result.sort(
        key=lambda item: (
            item["player"].name or "",
            item["player"].second_name or "",
            item["player"].surname or "",
        )
    )

    return result


def training_team_dashboard(request, team_id):

    # ------------------------------------------------------
    # 1. SELECTED DATE
    # ------------------------------------------------------

    selected_date = timezone.localdate()

    date_value = request.GET.get("date")

    if date_value:
        parsed_date = parse_date(date_value)

        if parsed_date:
            selected_date = parsed_date

    # ------------------------------------------------------
    # 2. SELECTED TEAM
    # ------------------------------------------------------

    selected_team = get_object_or_404(
        Team.objects.select_related("age_group"),
        id=team_id,
        team_type="OUR_TEAM",
    )

    # ------------------------------------------------------
    # 3. TEAM TRAINING SESSIONS
    # ------------------------------------------------------

    sessions = TrainingMinutes.objects.filter(
        team=selected_team,
        date=selected_date,
        session=TrainingSessionType.TEAM,
    )

    # ------------------------------------------------------
    # 4. RECORDS FROM THIS TEAM'S SESSIONS
    # ------------------------------------------------------

    team_records = list(
        PlayerTrainingMinutes.objects
        .filter(training_session__in=sessions)
        .select_related(
            "player",
            "player__team",
            "trained_with_team",
            "training_session",
        )
    )

    # ------------------------------------------------------
    # 5. PARTICIPATION CATEGORIES
    # ------------------------------------------------------

    regular_records = [
        r for r in team_records
        if r.participation_type == TrainingParticipationType.REGULAR
        and r.minutes > 0
    ]

    injured_records = [
        r for r in team_records
        if r.participation_type == TrainingParticipationType.INJURED
    ]

    absent_records = [
        r for r in team_records
        if r.participation_type == TrainingParticipationType.ABSENT
    ]

    national_records = [
        r for r in team_records
        if r.participation_type == TrainingParticipationType.NATIONAL_TEAM
        and r.minutes > 0
    ]

    individual_records = [
        r for r in team_records
        if r.participation_type == TrainingParticipationType.INDIVIDUAL
        and r.minutes > 0
    ]

    # ------------------------------------------------------
    # 6. TRANSITION OUT
    # Players registered in this team, training elsewhere.
    # ------------------------------------------------------

    transition_out_records = [
        r for r in team_records
        if (
            r.participation_type == TrainingParticipationType.OTHER_TEAM
            and r.minutes > 0
            and r.player.team_id == selected_team.id
            and r.trained_with_team_id
            and r.trained_with_team_id != selected_team.id
        )
    ]

    # ------------------------------------------------------
    # 7. TRANSITION IN
    # Players registered elsewhere, training with this team.
    # ------------------------------------------------------

    transition_in_records = list(
        PlayerTrainingMinutes.objects
        .filter(
            training_session__date=selected_date,
            training_session__session=TrainingSessionType.TEAM,
            training_session__team__team_type="OUR_TEAM",
            participation_type=TrainingParticipationType.OTHER_TEAM,
            trained_with_team=selected_team,
            minutes__gt=0,
        )
        .exclude(player__team=selected_team)
        .select_related(
            "player",
            "player__team",
            "trained_with_team",
            "training_session",
        )
    )

    # ------------------------------------------------------
    # 8. BUILD PLAYER LISTS
    # ------------------------------------------------------

    regular_players = summarize_player_records(
        regular_records
    )

    injured_players = summarize_player_records(
        injured_records
    )

    absent_players = summarize_player_records(
        absent_records
    )

    national_players = summarize_player_records(
        national_records
    )

    individual_players = summarize_player_records(
        individual_records
    )

    transition_out_players = summarize_player_records(
        transition_out_records,
        team_label=lambda r: r.trained_with_team.name
        if r.trained_with_team else None,
    )

    transition_in_players = summarize_player_records(
        transition_in_records,
        team_label=lambda r: r.player.team.name
        if r.player.team else None,
    )

    # ------------------------------------------------------
    # 9. SUMMARY STATISTICS
    # ------------------------------------------------------

    participating_ids = set()

    for category in [
        regular_records,
        national_records,
        individual_records,
        transition_in_records,
        transition_out_records,
    ]:
        participating_ids.update(
            record.player_id for record in category
        )

    summary = {
        "regular_count": len(regular_players),
        "regular_minutes": sum(r.minutes for r in regular_records),

        "injured_count": len(injured_players),
        "absent_count": len(absent_players),

        "national_count": len(national_players),
        "national_minutes": sum(r.minutes for r in national_records),

        "individual_count": len(individual_players),
        "individual_minutes": sum(r.minutes for r in individual_records),

        "transition_in_count": len(transition_in_players),
        "transition_in_minutes": sum(
            r.minutes for r in transition_in_records
        ),

        "transition_out_count": len(transition_out_players),
        "transition_out_minutes": sum(
            r.minutes for r in transition_out_records
        ),

        "total_participating": len(participating_ids),
        "total_team_minutes": sum(
            r.minutes for r in team_records
        ),
    }

    context = {
        "selected_team": selected_team,
        "selected_date": selected_date,
        "summary": summary,

        "regular_players": regular_players,
        "injured_players": injured_players,
        "absent_players": absent_players,
        "national_players": national_players,
        "individual_players": individual_players,
        "transition_in_players": transition_in_players,
        "transition_out_players": transition_out_players,
    }

    return render(
        request,
        "training_minutes/training_team_dashboard.html",
        context,
    )
