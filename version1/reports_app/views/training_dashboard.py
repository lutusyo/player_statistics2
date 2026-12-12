
from datetime import timedelta
from django.db.models import Count, Sum, Q
from django.shortcuts import render
from django.utils import timezone

from version1.teams_app.models import Team
from ..models.previous_models import (
    TrainingMinutes,
    PlayerTrainingMinutes,
    TrainingParticipationType,
)


from collections import defaultdict

from django.contrib import messages
from django.shortcuts import render
from django.utils import timezone
from django.utils.dateparse import parse_date

from version1.teams_app.models import Team

from ..models.previous_models import (
    TrainingMinutes,
    PlayerTrainingMinutes,
    TrainingSessionType,
    TrainingParticipationType,
)

def training_minutes_dashboard(request):
    today = timezone.localdate()

    # Default period: current month
    start_date = request.GET.get(
        "start_date",
        today.replace(day=1).isoformat()
    )
    end_date = request.GET.get("end_date", today.isoformat())
    team_id = request.GET.get("team", "")

    teams = Team.objects.filter(team_type="OUR_TEAM").select_related("age_group").order_by(
        "age_group__code", "name")

    sessions = TrainingMinutes.objects.filter(
        date__gte=start_date,
        date__lte=end_date,
        team__team_type="OUR_TEAM",
    ).select_related("team", "team__age_group")

    if team_id:
        sessions = sessions.filter(team_id=team_id)

    # Overall session count
    total_sessions = sessions.count()

    # Player-minutes, calculated from individual player records
    player_records = PlayerTrainingMinutes.objects.filter(
        training_session__in=sessions
    )

    total_player_minutes = (
        player_records.aggregate(total=Sum("minutes"))["total"] or 0
    )

    total_player_records = player_records.count()

    average_player_minutes = (
        round(total_player_minutes / total_player_records, 1)
        if total_player_records else 0
    )

    # Participation breakdown
    participation_breakdown = {
        item["participation_type"]: item["total"]
        for item in player_records.values(
            "participation_type"
        ).annotate(total=Count("id"))
    }

    participation_labels = dict(
        TrainingParticipationType.choices
    )

    participation_summary = [
        {
            "value": key,
            "label": participation_labels.get(key, key),
            "count": participation_breakdown.get(key, 0),
        }
        for key, label in TrainingParticipationType.choices
    ]

    # Team-by-team comparison
    team_summary = []

    selected_teams = teams
    if team_id:
        selected_teams = selected_teams.filter(id=team_id)

    for team in selected_teams:
        team_sessions = sessions.filter(team=team)

        session_count = team_sessions.count()

        team_player_minutes = (
            PlayerTrainingMinutes.objects.filter(
                training_session__in=team_sessions
            ).aggregate(total=Sum("minutes"))["total"] or 0
        )

        team_record_count = PlayerTrainingMinutes.objects.filter(
            training_session__in=team_sessions
        ).count()

        team_summary.append({
            "team": team,
            "sessions": session_count,
            "player_minutes": team_player_minutes,
            "average_player_minutes_per_session": (
                round(team_player_minutes / session_count, 1)
                if session_count else 0
            ),
            "average_minutes_per_player_record": (
                round(team_player_minutes / team_record_count, 1)
                if team_record_count else 0
            ),
        })

    context = {
        "teams": teams,
        "selected_team_id": team_id,
        "start_date": start_date,
        "end_date": end_date,
        "total_sessions": total_sessions,
        "total_player_minutes": total_player_minutes,
        "total_player_records": total_player_records,
        "average_player_minutes": average_player_minutes,
        "team_summary": team_summary,
        "participation_summary": participation_summary,
    }

    return render(request, "training_minutes/training_minutes_dashboard.html", context,)










def training_minutes_dashboard_new(request):

    # ------------------------------------------------------
    # 1. DATE FILTER - DEFAULT TO TODAY
    # ------------------------------------------------------

    selected_date = timezone.localdate()

    date_value = request.GET.get("date")

    if date_value:
        parsed_date = parse_date(date_value)

        if parsed_date:
            selected_date = parsed_date
        else:
            messages.warning(request, "Invalid date selected.")

    # ------------------------------------------------------
    # 2. GET ACADEMY TEAMS
    # ------------------------------------------------------

    teams = list(
        Team.objects
        .filter(team_type="OUR_TEAM")
        .select_related("age_group")
        .order_by("age_group__code", "name")
    )

    # ------------------------------------------------------
    # 3. GET TEAM TRAINING SESSIONS FOR SELECTED DATE
    # ------------------------------------------------------

    sessions = TrainingMinutes.objects.filter(
        date=selected_date,
        session=TrainingSessionType.TEAM,
        team__team_type="OUR_TEAM",
    )

    # ------------------------------------------------------
    # 4. GET ALL PLAYER TRAINING RECORDS
    # ------------------------------------------------------

    records = (
        PlayerTrainingMinutes.objects
        .filter(training_session__in=sessions)
        .select_related(
            "player",
            "player__team",
            "training_session",
            "training_session__team",
            "trained_with_team",
        )
    )

    # ------------------------------------------------------
    # 5. PREPARE TEAM STATISTICS
    # ------------------------------------------------------

    stats = defaultdict(lambda: {
        "regular_players": set(),
        "regular_minutes": 0,

        "injured_players": set(),
        "absent_players": set(),

        "national_players": set(),
        "national_minutes": 0,

        "individual_players": set(),
        "individual_minutes": 0,

        "transition_out_players": set(),
        "transition_out_minutes": 0,

        "transition_in_players": set(),
        "transition_in_minutes": 0,
    })

    # Academy-wide unique player collections
    academy_active_players = set()
    academy_injured_players = set()
    academy_absent_players = set()
    academy_national_players = set()
    academy_individual_players = set()
    academy_transition_players = set()

    academy_regular_minutes = 0
    academy_national_minutes = 0
    academy_individual_minutes = 0
    academy_transition_minutes = 0

    # ------------------------------------------------------
    # 6. PROCESS PLAYER RECORDS
    # ------------------------------------------------------

    for record in records:

        player_id = record.player_id

        session_team_id = record.training_session.team_id
        destination_team_id = record.trained_with_team_id

        participation = record.participation_type
        minutes = record.minutes

        team_stats = stats[session_team_id]

        # REGULAR TEAM TRAINING
        if participation == TrainingParticipationType.REGULAR:

            if minutes > 0:
                team_stats["regular_players"].add(player_id)
                team_stats["regular_minutes"] += minutes

                academy_active_players.add(player_id)
                academy_regular_minutes += minutes

        # INJURED
        elif participation == TrainingParticipationType.INJURED:

            team_stats["injured_players"].add(player_id)
            academy_injured_players.add(player_id)

        # ABSENT
        elif participation == TrainingParticipationType.ABSENT:

            team_stats["absent_players"].add(player_id)
            academy_absent_players.add(player_id)

        # NATIONAL TEAM
        elif participation == TrainingParticipationType.NATIONAL_TEAM:

            if minutes > 0:
                team_stats["national_players"].add(player_id)
                team_stats["national_minutes"] += minutes

                academy_active_players.add(player_id)
                academy_national_players.add(player_id)
                academy_national_minutes += minutes

        # INDIVIDUAL PARTICIPATION WITHIN A TEAM SESSION
        elif participation == TrainingParticipationType.INDIVIDUAL:

            if minutes > 0:
                team_stats["individual_players"].add(player_id)
                team_stats["individual_minutes"] += minutes

                academy_active_players.add(player_id)
                academy_individual_players.add(player_id)
                academy_individual_minutes += minutes

        # TRANSITION OUT / TRANSITION IN

        elif participation == TrainingParticipationType.OTHER_TEAM:

            registered_team_id = record.player.team_id

            if minutes > 0 and destination_team_id:

                if destination_team_id != registered_team_id:

                    # Transition Out: player's registered team
                    stats[registered_team_id]["transition_out_players"].add(
                        player_id
                    )

                    stats[registered_team_id]["transition_out_minutes"] += minutes

                    # Transition In: team receiving the player
                    stats[destination_team_id]["transition_in_players"].add(
                        player_id
                    )

                    stats[destination_team_id]["transition_in_minutes"] += minutes

                    academy_active_players.add(player_id)
                    academy_transition_players.add(player_id)
                    academy_transition_minutes += minutes


    # ------------------------------------------------------
    # 7. BUILD TEAM TABLE
    # ------------------------------------------------------

    team_rows = []

    for team in teams:

        team_stats = stats[team.id]

        team_rows.append({

            "team": team,

            "regular_count": len(team_stats["regular_players"]),
            "regular_minutes": team_stats["regular_minutes"],

            "injured_count": len(team_stats["injured_players"]),
            "absent_count": len(team_stats["absent_players"]),

            "national_count": len(team_stats["national_players"]),
            "national_minutes": team_stats["national_minutes"],

            "individual_count": len(team_stats["individual_players"]),
            "individual_minutes": team_stats["individual_minutes"],

            "transition_in_count": len(
                team_stats["transition_in_players"]
            ),
            "transition_in_minutes": team_stats["transition_in_minutes"],

            "transition_out_count": len(
                team_stats["transition_out_players"]
            ),
            "transition_out_minutes": team_stats["transition_out_minutes"],

        })

    # ------------------------------------------------------
    # 8. ACADEMY TOTALS
    # ------------------------------------------------------

    academy_totals = {

        "active_players": len(academy_active_players),

        "regular_players": len(
            set().union(
                *(stats[t.id]["regular_players"] for t in teams)
            )
        ) if teams else 0,

        "regular_minutes": academy_regular_minutes,

        "injured_players": len(academy_injured_players),

        "absent_players": len(academy_absent_players),

        "national_players": len(academy_national_players),

        "national_minutes": academy_national_minutes,

        "individual_players": len(academy_individual_players),

        "individual_minutes": academy_individual_minutes,

        "transition_players": len(academy_transition_players),

        "transition_minutes": academy_transition_minutes,

    }

    # ------------------------------------------------------
    # 9. CONTEXT
    # ------------------------------------------------------

    context = {
        "selected_date": selected_date,
        "team_rows": team_rows,
        "academy_totals": academy_totals,
    }

    return render(
        request,
        "training_minutes/training_minutes_dashboard_new.html",
        context
    )

