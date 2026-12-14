from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.dateparse import parse_date

from version1.players_app.models import Player
from version1.teams_app.models import Team

from .forms import (
    ConversationPeriodForm,
    ConversationPeriodSelectForm,
    ConversationPointForm,
    ConversationPointVideoFormSet,
)

from .models import (
    ConversationPeriod,
    PlayerConversation,
    ConversationPoint,
)

from django.http import HttpResponse

from html import escape as html_escape
from xml.sax.saxutils import escape as xml_escape

from django.http import HttpResponse
from django.utils.text import slugify

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    KeepTogether,
)

from django.shortcuts import get_object_or_404, redirect
from django.contrib import messages
from django.views.decorators.http import require_POST

from django.contrib.staticfiles import finders
from reportlab.platypus import Image
from reportlab.lib.utils import ImageReader

from django.contrib.staticfiles import finders
from reportlab.platypus import Image
from .models import ConversationPeriod

from django.http import FileResponse
from .models import TeamConversationReportUpload

from django.http import FileResponse
from django.utils.text import slugify
from .models import TeamConversationReportUpload

from django.db.models import Q

def our_teams():
    return (Team.objects.filter(team_type="OUR_TEAM")
            .select_related("age_group").order_by("age_group__name", "name"))


@login_required
def conversation_periods(request):
    periods = (
        ConversationPeriod.objects
        .select_related("created_by")
        .order_by("-start_date", "-created_at")
    )

    return render(
        request,
        "coaches_conversation/conversation_periods.html",
        {
            "periods": periods,
        },
    )


@login_required
def create_conversation_period(request):
    if request.method == "POST":
        form = ConversationPeriodForm(request.POST)

        if form.is_valid():
            period = form.save(commit=False)
            period.created_by = request.user
            period.full_clean()
            period.save()

            messages.success(
                request,
                "Conversation period created successfully.",
            )

            return redirect("coaches_conversation:conversation_periods")

    else:
        form = ConversationPeriodForm()

    return render(
        request,
        "coaches_conversation/create_conversation_period.html",
        {
            "form": form,
        },
    )


def percentage(part, total):
    return round(part / total * 100, 1) if total else 0


@login_required
def dashboard(request):
    recent = (PlayerConversation.objects.select_related("player", "team", "coach")
              .order_by("-conversation_date", "-created_at")[:10])
    return render(request, "coaches_conversation/dashboard.html",
                  {"teams": our_teams(), "recent_conversations": recent})


@login_required
def team_players(request, team_id):
    team = get_object_or_404(Team, pk=team_id, team_type="OUR_TEAM")
    players = (Player.objects.filter(team=team, is_active=True)
               .order_by("name", "second_name", "surname"))
    return render(request, "coaches_conversation/team_players.html",
                  {"team": team, "players": players})


@login_required
def create_conversation(request, team_id, player_id):
    team = get_object_or_404(
        Team,
        pk=team_id,
        team_type="OUR_TEAM",
    )

    player = get_object_or_404(
        Player,
        pk=player_id,
        team=team,
        is_active=True,
    )

    if request.method == "POST":
        form = ConversationPeriodSelectForm(request.POST)

        if form.is_valid():
            period = form.cleaned_data["period"]

            conversation, created = PlayerConversation.objects.get_or_create(
                player=player,
                period=period,
                defaults={
                    "team": team,
                    "coach": request.user,
                    "season": period.season,
                    "cycle_name": period.name,
                    "conversation_date": period.start_date,
                },
            )

            if created:
                messages.success(
                    request,
                    f"Conversation started for {period.name}.",
                )
            else:
                messages.info(
                    request,
                    f"A conversation for {period.name} already exists for this player. "
                    "You can continue working on it.",
                )

            return redirect(
                "coaches_conversation:conversation_detail",
                conversation_id=conversation.pk,
            )

    else:
        form = ConversationPeriodSelectForm()

    return render(
        request,
        "coaches_conversation/select_conversation_period.html",
        {
            "form": form,
            "team": team,
            "player": player,
        },
    )


@login_required
def conversation_detail(request, conversation_id):
    conversation = get_object_or_404(
        PlayerConversation.objects.select_related("player", "team", "coach")
        .prefetch_related("points__videos"),
        pk=conversation_id,
    )
    return render(request, "coaches_conversation/conversation_detail.html",
                  {"conversation": conversation})


@login_required
def add_conversation_point(request, conversation_id):
    conversation = get_object_or_404(PlayerConversation, pk=conversation_id)
    instance = ConversationPoint(conversation=conversation)
    data = request.POST if request.method == "POST" else None
    point_form = ConversationPointForm(data, instance=instance, conversation=conversation)
    video_formset = ConversationPointVideoFormSet(data, instance=instance, prefix="videos")

    if request.method == "POST":
        point_valid, videos_valid = point_form.is_valid(), video_formset.is_valid()
        if point_valid and videos_valid:
            point = point_form.save(commit=False)
            point.conversation = conversation
            point.save()
            video_formset.instance = point
            video_formset.save()
            messages.success(request, "Conversation point and video evidence saved successfully.")
            return redirect("coaches_conversation:conversation_detail",
                            conversation_id=conversation.pk)
        print("POINT FORM ERRORS:", point_form.errors)
        print("VIDEO FORMSET ERRORS:", video_formset.errors)
        print("VIDEO FORMSET NON-FORM ERRORS:", video_formset.non_form_errors())

    return render(request, "coaches_conversation/add_conversation_point.html", {
        "conversation": conversation,
        "point_form": point_form,
        "video_formset": video_formset,
    })





@login_required
def player_profile(request, player_id):
    player = get_object_or_404(
        Player.objects.select_related("team"),
        pk=player_id,
    )

    conversations = (
        PlayerConversation.objects
        .filter(player=player)
        .select_related("team", "coach", "period")
        .prefetch_related(
            "points__videos",
            "points__previous_point",
        )
        .order_by("-conversation_date", "-created_at")
    )

    points = ConversationPoint.objects.filter(
        conversation__player=player
    )

    Type = ConversationPoint.PointType
    Progress = ConversationPoint.ProgressStatus

    period_form = ConversationPeriodSelectForm()

    return render(
        request,
        "coaches_conversation/player_profile.html",
        {
            "player": player,
            "conversations": conversations,
            "period_form": period_form,
            "total_conversations": conversations.count(),
            "total_strengths": points.filter(
                point_type=Type.STRENGTH
            ).count(),
            "total_development_areas": points.filter(
                point_type=Type.DEVELOPMENT
            ).count(),
            "improved_points": points.filter(
                progress_status=Progress.IMPROVED
            ).count(),
            "declined_points": points.filter(
                progress_status=Progress.DECLINED
            ).count(),
        },
    )





@login_required
def compare_conversations(request, player_id):
    player = get_object_or_404(Player, pk=player_id)
    conversations = (PlayerConversation.objects.filter(player=player)
                     .order_by("-conversation_date", "-created_at"))
    older_id, newer_id = request.GET.get("older"), request.GET.get("newer")
    older = newer = None
    linked_points, new_points, unreviewed_points = [], [], []

    if older_id and newer_id:
        older = get_object_or_404(conversations.prefetch_related("points"), pk=older_id)
        newer = get_object_or_404(
            conversations.prefetch_related("points__previous_point"), pk=newer_id)

        error = None
        if older.pk == newer.pk:
            error = "Please select two different conversations."
        elif newer.conversation_date < older.conversation_date:
            error = "The newer conversation must be later than the older conversation."
        if error:
            messages.error(request, error)
            return redirect("coaches_conversation:compare_conversations", player_id=player.pk)

        older_points = list(older.points.all())
        older_ids = {point.pk for point in older_points}
        followed_up_ids = set()

        for current in newer.points.all():
            previous = current.previous_point
            if previous and previous.pk in older_ids:
                linked_points.append({"previous": previous, "current": current})
                followed_up_ids.add(previous.pk)
            else:
                new_points.append(current)

        unreviewed_points = [p for p in older_points if p.pk not in followed_up_ids]

    return render(request, "coaches_conversation/compare_conversations.html", {
        "player": player,
        "conversations": conversations,
        "older_conversation": older,
        "newer_conversation": newer,
        "linked_points": linked_points,
        "new_points": new_points,
        "unreviewed_points": unreviewed_points,
        "has_comparison": bool(older and newer),
    })


@login_required
def methodology_dashboard(request):

    # 1. Filter options
    teams = our_teams()

    periods = ConversationPeriod.objects.order_by(
        "-start_date", "-created_at"
    )

    seasons = (
        PlayerConversation.objects
        .values_list("season", flat=True)
        .distinct()
        .order_by("-season")
    )

    selected_period = request.GET.get("period", "").strip()
    selected_season = request.GET.get("season", "").strip()
    selected_team = request.GET.get("team", "").strip()

    # 2. Get conversations and apply filters
    all_conversations = (
        PlayerConversation.objects
        .filter(team__team_type="OUR_TEAM")
        .select_related(
            "player", "team", "team__age_group", "coach", "period"
        )
    )

    if selected_period:
        if selected_period.isdigit():
            all_conversations = all_conversations.filter(
                period_id=int(selected_period)
            )
        else:
            selected_period = ""

    if selected_season:
        all_conversations = all_conversations.filter(
            season=selected_season
        )

    selected_team_id = None

    if selected_team:
        if selected_team.isdigit():
            selected_team_id = int(selected_team)
            all_conversations = all_conversations.filter(
                team_id=selected_team_id
            )
        else:
            selected_team = ""

    # Completion statistics use completed conversations only.
    conversations = all_conversations.filter(
        status=PlayerConversation.Status.COMPLETED
    )

    # 3. Active players and completion statistics
    active_players = Player.objects.filter(
        team__team_type="OUR_TEAM",
        is_active=True,
    )

    if selected_team_id:
        active_players = active_players.filter(
            team_id=selected_team_id
        )

    total_players = active_players.count()

    completed = conversations.values_list(
        "player_id", flat=True
    ).distinct().count()

    # 4. Point statistics
    Type = ConversationPoint.PointType
    Progress = ConversationPoint.ProgressStatus

    points = ConversationPoint.objects.filter(
        conversation__in=conversations
    )

    development = points.filter(
        point_type=Type.DEVELOPMENT
    )

    development_points = development

    def count_status(*statuses):
        return development.filter(
            progress_status__in=statuses
        ).count()


    def count_status(*statuses):
        return development.filter(progress_status__in=statuses).count()

    # 5. Team overview
    team_overview = []
    for team in teams:
        team_conversations = conversations.filter(team=team)
        total = Player.objects.filter(team=team, is_active=True).count()
        done = len(set(team_conversations.values_list("player_id", flat=True).distinct()))
        team_overview.append({
            "team": team,
            "total_players": total,
            "completed_players": done,
            "pending_players": max(total - done, 0),
            "completion_rate": percentage(done, total),
            "total_conversations": team_conversations.count(),
        })


    # -------------------------------------------------
    # 7. INDIVIDUAL PLAYER DEVELOPMENT ANALYSIS
    # -------------------------------------------------

    development_records = (
        development
        .select_related(
            "conversation__player",
            "conversation__team",
        )
        .prefetch_related("videos")
        .order_by(
            "-conversation__conversation_date",
            "-created_at",
        )
    )

    player_development = {}

    for point in development_records:

        player = point.conversation.player
        player_id = player.pk

        if player_id not in player_development:

            player_development[player_id] = {
                "player": player,
                "team": point.conversation.team,
                "improved": 0,
                "ongoing": 0,
                "no_change": 0,
                "declined": 0,
                "not_reviewed": 0,
                "evidence": [],
                "points": [],
            }

        record = player_development[player_id]

        # Count each development status.
        if point.progress_status in [
            ConversationPoint.ProgressStatus.IMPROVED,
            ConversationPoint.ProgressStatus.ACHIEVED,
        ]:
            record["improved"] += 1

        elif point.progress_status == ConversationPoint.ProgressStatus.ONGOING:
            record["ongoing"] += 1

        elif point.progress_status == ConversationPoint.ProgressStatus.NO_CHANGE:
            record["no_change"] += 1

        elif point.progress_status == ConversationPoint.ProgressStatus.DECLINED:
            record["declined"] += 1

        elif point.progress_status == ConversationPoint.ProgressStatus.NOT_REVIEWED:
            record["not_reviewed"] += 1

        record["points"].append({
            "title": point.title,
            "category": point.get_category_display(),
            "status": point.get_progress_status_display(),
            "conversation_date": point.conversation.conversation_date,
        })

        # Collect YouTube evidence attached to this point.
        for video in point.videos.all():

            record["evidence"].append({
                "title": video.title,
                "point_title": point.title,
                "url": video.youtube_url,
            })

    player_development_list = list(player_development.values())

    # Most improved players first.
    most_improved_players = sorted(
        player_development_list,
        key=lambda item: (
            item["improved"],
            -item["declined"],
        ),
        reverse=True,
    )

    most_improved_players = [
        item for item in most_improved_players
        if item["improved"] > 0
    ][:10]

    # Players with ongoing or unchanged development areas.
    continuing_players = sorted(
        player_development_list,
        key=lambda item: (
            item["ongoing"] + item["no_change"],
            item["declined"],
        ),
        reverse=True,
    )

    continuing_players = [
        item for item in continuing_players
        if item["ongoing"] + item["no_change"] > 0
    ][:10]

    # Players with declining development areas.
    declining_players = sorted(
        player_development_list,
        key=lambda item: (
            item["declined"],
            -item["improved"],
        ),
        reverse=True,
    )

    declining_players = [
        item for item in declining_players
        if item["declined"] > 0
    ][:10]


    # -------------------------------------------------
    # 8. LONGITUDINAL DEVELOPMENT ANALYSIS
    # -------------------------------------------------

    linked_development_points = (
        development_points
        .filter(
            previous_point__isnull=False,
            previous_point__point_type=ConversationPoint.PointType.DEVELOPMENT,
        )
        .select_related(
            "conversation__player",
            "conversation__team",
            "previous_point__conversation",
        )
        .order_by(
            "-conversation__conversation_date",
            "-created_at",
        )
    )

    player_trends = {}

    for point in linked_development_points:

        player = point.conversation.player
        player_id = player.pk

        if player_id not in player_trends:
            player_trends[player_id] = {
                "player": player,
                "team": point.conversation.team,
                "improved": 0,
                "ongoing": 0,
                "no_change": 0,
                "declined": 0,
                "not_reviewed": 0,
                "comparisons": [],
            }

        trend = player_trends[player_id]

        if point.progress_status in [
            ConversationPoint.ProgressStatus.IMPROVED,
            ConversationPoint.ProgressStatus.ACHIEVED,
        ]:
            trend["improved"] += 1

        elif point.progress_status == ConversationPoint.ProgressStatus.ONGOING:
            trend["ongoing"] += 1

        elif point.progress_status == ConversationPoint.ProgressStatus.NO_CHANGE:
            trend["no_change"] += 1

        elif point.progress_status == ConversationPoint.ProgressStatus.DECLINED:
            trend["declined"] += 1

        elif point.progress_status == ConversationPoint.ProgressStatus.NOT_REVIEWED:
            trend["not_reviewed"] += 1

        trend["comparisons"].append({
            "previous_title": point.previous_point.title,
            "current_title": point.title,
            "previous_date": point.previous_point.conversation.conversation_date,
            "current_date": point.conversation.conversation_date,
            "status": point.get_progress_status_display(),
            "category": point.get_category_display(),
        })

    player_trends_list = list(player_trends.values())

    # Rank players by the number of linked observations in each trend.
    most_consistently_improving = sorted(
        [
            item for item in player_trends_list
            if item["improved"] > 0
        ],
        key=lambda item: (
            item["improved"],
            -item["declined"],
        ),
        reverse=True,
    )[:10]

    most_declining_trends = sorted(
        [
            item for item in player_trends_list
            if item["declined"] > 0
        ],
        key=lambda item: (
            item["declined"],
            -item["improved"],
        ),
        reverse=True,
    )[:10]

    total_tracked_comparisons = linked_development_points.count()

    total_improved_comparisons = linked_development_points.filter(
        progress_status__in=[
            ConversationPoint.ProgressStatus.IMPROVED,
            ConversationPoint.ProgressStatus.ACHIEVED,
        ]
    ).count()

    total_unchanged_comparisons = linked_development_points.filter(
        progress_status=ConversationPoint.ProgressStatus.NO_CHANGE
    ).count()

    total_declined_comparisons = linked_development_points.filter(
        progress_status=ConversationPoint.ProgressStatus.DECLINED
    ).count()



    uploaded_team_reports = (
        TeamConversationReportUpload.objects
        .select_related("team", "period", "uploaded_by")
        .all()
    )

    if selected_period:
        uploaded_team_reports = uploaded_team_reports.filter(
            period_id=selected_period
        )

    if selected_team:
        uploaded_team_reports = uploaded_team_reports.filter(
            Q(team_id=selected_team) | Q(report_type="GOALKEEPING")
        )

    return render(request, "coaches_conversation/methodology_dashboard.html", {
        "teams": teams,
        "seasons": seasons,
        "selected_season": selected_season,
        "selected_team": selected_team,

        "periods": periods,
        "selected_period": selected_period,

        #"date_from": date_from,
        #"date_to": date_to,
        "total_players": total_players,
        "total_conversations": conversations.count(),
        "players_with_completed": completed,
        "players_without_completed": max(total_players - completed, 0),
        "completion_rate": percentage(completed, total_players),
        "total_strengths": points.filter(point_type=Type.STRENGTH).count(),
        "total_development_areas": development.count(),
        "improved_areas": count_status(Progress.IMPROVED, Progress.ACHIEVED),
        "ongoing_areas": count_status(Progress.ONGOING),
        "no_change_areas": count_status(Progress.NO_CHANGE),
        "declined_areas": count_status(Progress.DECLINED),
        "not_reviewed_areas": count_status(Progress.NOT_REVIEWED),
        "team_overview": team_overview,

        "most_improved_players": most_improved_players,
        "continuing_players": continuing_players,
        "declining_players": declining_players,
        "player_development_list": player_development_list,


        "player_trends_list": player_trends_list,
        "most_consistently_improving": most_consistently_improving,
        "most_declining_trends": most_declining_trends,
        "total_tracked_comparisons": total_tracked_comparisons,
        "total_improved_comparisons": total_improved_comparisons,
        "total_unchanged_comparisons": total_unchanged_comparisons,
        "total_declined_comparisons": total_declined_comparisons,


        "uploaded_team_reports": uploaded_team_reports,
        

    })



@login_required
def player_development_report(request, player_id):
    

    player = get_object_or_404(
        Player.objects.select_related("team"),
        pk=player_id,
    )

    # Available seasons for this player.
    seasons = (
        PlayerConversation.objects
        .filter(player=player)
        .values_list("season", flat=True)
        .distinct()
        .order_by("-season")
    )

    selected_season = request.GET.get("season", "")

    conversations = (
        PlayerConversation.objects
        .filter(player=player)
        .select_related(
            "team",
            "coach",
        )
        .prefetch_related(
            "points__videos",
            "points__previous_point__conversation",
        )
        .order_by(
            "conversation_date",
            "created_at",
        )
    )

    if selected_season:
        conversations = conversations.filter(
            season=selected_season
        )

    # Collect conversation and development statistics.
    conversation_list = list(conversations)

    all_points = ConversationPoint.objects.filter(
        conversation__in=conversations,
    )

    development_points = all_points.filter(
        point_type=ConversationPoint.PointType.DEVELOPMENT
    )

    report_context = {
        "player": player,
        "seasons": seasons,
        "selected_season": selected_season,
        "conversations": conversation_list,

        "total_conversations": len(conversation_list),

        "total_strengths": all_points.filter(
            point_type=ConversationPoint.PointType.STRENGTH
        ).count(),

        "total_development_areas": development_points.count(),

        "improved_areas": development_points.filter(
            progress_status__in=[
                ConversationPoint.ProgressStatus.IMPROVED,
                ConversationPoint.ProgressStatus.ACHIEVED,
            ]
        ).count(),

        "ongoing_areas": development_points.filter(
            progress_status=ConversationPoint.ProgressStatus.ONGOING
        ).count(),

        "no_change_areas": development_points.filter(
            progress_status=ConversationPoint.ProgressStatus.NO_CHANGE
        ).count(),

        "declined_areas": development_points.filter(
            progress_status=ConversationPoint.ProgressStatus.DECLINED
        ).count(),

        "not_reviewed_areas": development_points.filter(
            progress_status=ConversationPoint.ProgressStatus.NOT_REVIEWED
        ).count(),
    }

    return render(
        request,
        "coaches_conversation/player_development_report.html",
        report_context,
    )




@login_required
def player_development_report_pdf(request, player_id):
    player = get_object_or_404(
        Player.objects.select_related("team"),
        pk=player_id,
    )

    selected_season = request.GET.get("season", "").strip()

    conversations = (
        PlayerConversation.objects
        .filter(player=player)
        .select_related("team", "coach")
        .prefetch_related(
            "points__videos",
            "points__previous_point__conversation",
        )
        .order_by("conversation_date", "created_at")
    )

    if selected_season:
        conversations = conversations.filter(season=selected_season)

    conversation_list = list(conversations)

    all_points = ConversationPoint.objects.filter(
        conversation__in=conversations
    )

    strengths_count = all_points.filter(
        point_type=ConversationPoint.PointType.STRENGTH
    ).count()

    development_points = all_points.filter(
        point_type=ConversationPoint.PointType.DEVELOPMENT
    )

    development_count = development_points.count()

    improved_count = development_points.filter(
        progress_status__in=[
            ConversationPoint.ProgressStatus.IMPROVED,
            ConversationPoint.ProgressStatus.ACHIEVED,
        ]
    ).count()

    # Prepare the PDF response.
    filename = slugify(str(player)) or f"player-{player_id}"

    response = HttpResponse(content_type="application/pdf")
    response["Content-Disposition"] = (
        f'attachment; filename="{filename}-development-report.pdf"'
    )

    document = SimpleDocTemplate(
        response,
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=f"{player} - Player Development Report",
    )

    styles = getSampleStyleSheet()

    styles.add(ParagraphStyle(
        name="ReportTitle",
        parent=styles["Title"],
        fontSize=18,
        leading=22,
        alignment=TA_CENTER,
        spaceAfter=8,
    ))

    styles.add(ParagraphStyle(
        name="ConversationHeading",
        parent=styles["Heading2"],
        fontSize=13,
        leading=16,
        spaceBefore=12,
        spaceAfter=5,
    ))

    styles.add(ParagraphStyle(
        name="PointHeading",
        parent=styles["Heading3"],
        fontSize=10,
        leading=13,
        spaceBefore=7,
        spaceAfter=3,
    ))

    styles.add(ParagraphStyle(
        name="SmallText",
        parent=styles["BodyText"],
        fontSize=8,
        leading=11,
        spaceAfter=3,
    ))

    story = []

    def safe_text(value):
        return xml_escape(str(value or "—"))

    def add_paragraph(label, value):
        story.append(Paragraph(
            f"<b>{safe_text(label)}:</b> {safe_text(value)}",
            styles["SmallText"],
        ))

    # Report heading.
    story.append(Paragraph(
        "PLAYER DEVELOPMENT REPORT",
        styles["ReportTitle"],
    ))

    story.append(Paragraph(
        f"<b>Player:</b> {safe_text(player)}",
        styles["Normal"],
    ))

    story.append(Paragraph(
        f"<b>Current Team:</b> {safe_text(player.team)}",
        styles["Normal"],
    ))

    story.append(Paragraph(
        f"<b>Report Season:</b> {safe_text(selected_season or 'All Seasons')}",
        styles["Normal"],
    ))

    story.append(Spacer(1, 8 * mm))

    # Summary table.
    summary_data = [
        [
            Paragraph("<b>Conversations</b>", styles["SmallText"]),
            Paragraph("<b>Strengths</b>", styles["SmallText"]),
            Paragraph("<b>Development Areas</b>", styles["SmallText"]),
            Paragraph("<b>Improved / Achieved</b>", styles["SmallText"]),
        ],
        [
            str(len(conversation_list)),
            str(strengths_count),
            str(development_count),
            str(improved_count),
        ],
    ]

    summary_table = Table(
        summary_data,
        colWidths=[40 * mm, 35 * mm, 50 * mm, 45 * mm],
    )

    summary_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8EEF5")),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))

    story.append(summary_table)
    story.append(Spacer(1, 8 * mm))

    story.append(Paragraph(
        "CONVERSATION HISTORY",
        styles["Heading1"],
    ))

    if not conversation_list:
        story.append(Paragraph(
            "No conversations have been recorded for this player.",
            styles["BodyText"],
        ))

    for conversation in conversation_list:
        story.append(Paragraph(
            f"{safe_text(conversation.conversation_date)}"
            f" — {safe_text(conversation.cycle_name or 'Player Conversation')}",
            styles["ConversationHeading"],
        ))

        add_paragraph("Season", conversation.season)
        add_paragraph("Team at time of conversation", conversation.team)
        add_paragraph("Coach", conversation.coach)
        add_paragraph("Status", conversation.get_status_display())

        if conversation.summary:
            add_paragraph("Summary", conversation.summary)

        points = list(conversation.points.all())

        if not points:
            story.append(Paragraph(
                "No points were recorded in this conversation.",
                styles["SmallText"],
            ))

        for point in points:
            story.append(Paragraph(
                f"{safe_text(point.get_point_type_display())}: "
                f"{safe_text(point.title)}",
                styles["PointHeading"],
            ))

            add_paragraph("Category", point.get_category_display())
            add_paragraph("Description", point.description)

            if point.action_plan:
                add_paragraph("Action Plan", point.action_plan)

            if point.target_date:
                add_paragraph("Target Date", point.target_date)

            add_paragraph(
                "Progress",
                point.get_progress_status_display(),
            )

            if point.previous_point:
                previous = point.previous_point
                add_paragraph(
                    "Previous Point",
                    f"{previous.title} "
                    f"({previous.conversation.conversation_date})",
                )

            if point.coach_notes:
                add_paragraph("Coach Notes", point.coach_notes)

            videos = list(point.videos.all())

            if videos:
                story.append(Paragraph(
                    "<b>Video Evidence:</b>",
                    styles["SmallText"],
                ))

                for video in videos:
                    safe_url = html_escape(
                        video.youtube_url,
                        quote=True,
                    )
                    safe_title = safe_text(video.title)

                    story.append(Paragraph(
                        f'• <link href="{safe_url}" color="blue">'
                        f'{safe_title}</link>',
                        styles["SmallText"],
                    ))

                    if video.description:
                        add_paragraph("Video Description", video.description)

            story.append(Spacer(1, 3 * mm))

        story.append(Spacer(1, 4 * mm))

    document.build(story)

    return response





@login_required
def team_conversations_report_pdf(request):
    team_id = request.GET.get("team")
    period_id = request.GET.get("period")

    if not team_id:
        messages.error(request, "Please select a team.")
        return redirect("coaches_conversation:methodology_dashboard")

    if not period_id:
        messages.error(request, "Please select a conversation period.")
        return redirect("coaches_conversation:methodology_dashboard")

    team = get_object_or_404(
        Team.objects.select_related("age_group"),
        pk=team_id,
        team_type="OUR_TEAM",
    )

    period = get_object_or_404(
        ConversationPeriod,
        pk=period_id,
    )

    conversations = (
        PlayerConversation.objects
        .filter(team=team, period=period)
        .select_related(
            "player",
            "coach",
            "team",
            "period",
        )
        .prefetch_related(
            "points__videos",
            "points__previous_point__conversation",
        )
        .order_by(
            "player__name",
            "player__second_name",
            "player__surname",
            "conversation_date",
        )
    )

    conversation_list = list(conversations)

    if not conversation_list:
        messages.warning(
            request,
            "No conversations were found for this team and period."
        )
        return redirect("coaches_conversation:methodology_dashboard")

    if not conversation_list:
        messages.warning(
            request,
            "No conversations were found for this team and date range."
        )
        return redirect("coaches_conversation:methodology_dashboard")

    response = HttpResponse(content_type="application/pdf")
    filename = slugify(f"{team.name}-conversations-report") or "team-report"
    response["Content-Disposition"] = (
        f'attachment; filename="{filename}.pdf"'
    )

    document = SimpleDocTemplate(
        response,
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=15 * mm,
        bottomMargin=18 * mm,
        title=f"{team.name} - Coaches Conversations Report",
    )

    styles = getSampleStyleSheet()

    styles.add(ParagraphStyle(
        name="ClubTitle",
        parent=styles["Title"],
        fontSize=17,
        leading=21,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#17365D"),
        spaceAfter=5,
    ))

    styles.add(ParagraphStyle(
        name="ReportSubtitle",
        parent=styles["Normal"],
        fontSize=10,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#555555"),
        spaceAfter=12,
    ))

    styles.add(ParagraphStyle(
        name="PlayerHeading",
        parent=styles["Heading1"],
        fontSize=13,
        leading=16,
        textColor=colors.HexColor("#17365D"),
        spaceBefore=14,
        spaceAfter=6,
    ))

    styles.add(ParagraphStyle(
        name="ConversationHeading",
        parent=styles["Heading2"],
        fontSize=11,
        leading=14,
        textColor=colors.HexColor("#245A8D"),
        spaceBefore=8,
        spaceAfter=4,
    ))

    styles.add(ParagraphStyle(
        name="PointHeading",
        parent=styles["Heading3"],
        fontSize=9,
        leading=12,
        spaceBefore=6,
        spaceAfter=3,
    ))

    styles.add(ParagraphStyle(
        name="ReportBody",
        parent=styles["BodyText"],
        fontSize=8.5,
        leading=12,
        spaceAfter=4,
    ))

    styles.add(ParagraphStyle(
        name="ReportSmall",
        parent=styles["BodyText"],
        fontSize=7.5,
        leading=10,
        textColor=colors.HexColor("#555555"),
        spaceAfter=3,
    ))

    story = []

    def safe(value):
        return xml_escape(str(value or "—"))

    def add_detail(label, value):
        story.append(Paragraph(
            f"<b>{safe(label)}:</b> {safe(value)}",
            styles["ReportBody"],
        ))

    # Logo
    logo_path = finders.find(
        "coaches_conversation/images/azamfc-logo.png"
    )

    if logo_path:
        logo = Image(logo_path, width=35 * mm, height=20 * mm)
        logo.hAlign = "CENTER"
        story.append(logo)
        story.append(Spacer(1, 3 * mm))

    # Report heading
    story.append(Paragraph(
        "AZAM FC ACADEMY",
        styles["ClubTitle"],
    ))

    story.append(Paragraph(
        "COACHES CONVERSATIONS REPORT",
        styles["ReportSubtitle"],
    ))

    story.append(Paragraph(
        f"<b>Team:</b> {safe(team.name)}",
        styles["ReportBody"],
    ))

    if team.age_group:
        add_detail("Age Group", team.age_group)

    add_detail("Season", ", ".join(sorted({
        conversation.season for conversation in conversation_list
    })))


    add_detail("Conversation Period", period.name)

    add_detail(
        "Period Dates",
        f"{period.start_date.strftime('%d %b %Y')} "
        f"to {period.end_date.strftime('%d %b %Y')}",
    )

    add_detail("Total Conversations", len(conversation_list))

    completed_count = sum(
        1 for item in conversation_list
        if item.status == PlayerConversation.Status.COMPLETED
    )

    draft_count = len(conversation_list) - completed_count

    add_detail("Completed Conversations", completed_count)
    add_detail("Draft Conversations", draft_count)

    story.append(Spacer(1, 5 * mm))
    story.append(Paragraph(
        "PLAYER CONVERSATION RECORDS",
        styles["Heading1"],
    ))

    # Group conversations by player
    players = {}

    for conversation in conversation_list:
        players.setdefault(conversation.player_id, {
            "player": conversation.player,
            "conversations": [],
        })["conversations"].append(conversation)

    for player_data in players.values():
        player = player_data["player"]

        story.append(Paragraph(
            safe(
                f"{player.name} {player.second_name or ''} "
                f"{player.surname or ''}"
            ),
            styles["PlayerHeading"],
        ))

        story.append(Paragraph(
            f"<b>Current Team:</b> {safe(player.team)}",
            styles["ReportSmall"],
        ))

        for conversation in player_data["conversations"]:
            story.append(Paragraph(
                safe(
                    f"{conversation.cycle_name or 'Player Conversation'} "
                    f"- {conversation.conversation_date.strftime('%d %b %Y')}"
                ),
                styles["ConversationHeading"],
            ))

            add_detail("Season", conversation.season)
            add_detail("Coach", conversation.coach)
            add_detail("Status", conversation.get_status_display())

            if conversation.summary:
                add_detail("Summary", conversation.summary)

            points = list(conversation.points.all())

            if not points:
                story.append(Paragraph(
                    "No strengths or development areas recorded.",
                    styles["ReportSmall"],
                ))

            for point in points:
                story.append(Paragraph(
                    safe(
                        f"{point.get_point_type_display()}: {point.title}"
                    ),
                    styles["PointHeading"],
                ))

                add_detail("Category", point.get_category_display())
                add_detail("Description", point.description)

                if point.action_plan:
                    add_detail("Action Plan", point.action_plan)

                if point.target_date:
                    add_detail("Target Date", point.target_date)

                if point.point_type == ConversationPoint.PointType.DEVELOPMENT:
                    add_detail(
                        "Progress",
                        point.get_progress_status_display(),
                    )

                if point.previous_point:
                    previous = point.previous_point
                    add_detail(
                        "Previous Observation",
                        f"{previous.title} "
                        f"({previous.conversation.conversation_date})",
                    )

                if point.coach_notes:
                    add_detail("Coach Notes", point.coach_notes)

                videos = list(point.videos.all())

                if videos:
                    story.append(Paragraph(
                        "<b>YouTube Evidence:</b>",
                        styles["ReportSmall"],
                    ))

                    for video in videos:
                        safe_url = html_escape(
                            video.youtube_url,
                            quote=True,
                        )

                        story.append(Paragraph(
                            f'<link href="{safe_url}" color="blue">'
                            f'{safe(video.title)}</link>',
                            styles["ReportSmall"],
                        ))

                story.append(Spacer(1, 2 * mm))

        story.append(Spacer(1, 4 * mm))

    document.build(story)

    return response


@login_required
@require_POST
def complete_conversation(request, pk):
    conversation = get_object_or_404(PlayerConversation, pk=pk)

    conversation.status = PlayerConversation.Status.COMPLETED
    conversation.save(update_fields=["status", "updated_at"])

    messages.success(request, "Conversation marked as completed.")

    return redirect(
        "coaches_conversation:conversation_detail",
        conversation_id=conversation.pk
    )


@login_required
def download_team_conversation_pdf(request, report_id):

    report = get_object_or_404(
        TeamConversationReportUpload.objects.select_related(
            "team",
            "period",
        ),
        pk=report_id,
    )

    if report.report_type == "GOALKEEPING":
        filename = f"Goalkeeping-{report.period.name}-conversations.pdf"
    else:
        filename = (
            f"{report.team.name}-{report.period.name}-conversations.pdf"
        )

    filename = slugify(filename.replace(".pdf", "")) + ".pdf"

    return FileResponse(
        report.pdf_file.open("rb"),
        as_attachment=True,
        filename=filename,
        content_type="application/pdf",
    )


@login_required
def preview_team_conversation_pdf(request, report_id):
    report = get_object_or_404(
        TeamConversationReportUpload.objects.select_related(
            "team",
            "period",
        ),
        pk=report_id,
    )

    if report.report_type == "GOALKEEPING":
        report_title = f"Goalkeeping Report - {report.period.name}"
    else:
        report_title = (
            f"{report.team.name} - {report.team.age_group} "
            f"- {report.period.name}"
        )

    return render(
        request,
        "coaches_conversation/preview_team_conversation_pdf.html",
        {
            "report": report,
            "report_title": report_title,
        },
    )


@login_required
def view_team_conversation_pdf_file(request, report_id):
    report = get_object_or_404(
        TeamConversationReportUpload,
        pk=report_id,
    )

    response = FileResponse(
        report.pdf_file.open("rb"),
        content_type="application/pdf",
    )

    response["Content-Disposition"] = (
        f'inline; filename="{report.pdf_file.name.split("/")[-1]}"'
    )

    response["X-Frame-Options"] = "SAMEORIGIN"

    return response
