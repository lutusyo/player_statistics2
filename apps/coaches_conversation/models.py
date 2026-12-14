
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from version1.players_app.models import Player
from version1.teams_app.models import Team

from django.core.validators import FileExtensionValidator


class ConversationPeriod(models.Model):

    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        CLOSED = "CLOSED", "Closed"

    name = models.CharField(max_length=150, help_text="Example: First Conversation - 2026",)
    season = models.CharField(max_length=20)
    start_date = models.DateField()
    end_date = models.DateField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN,)
    created_by = models.ForeignKey( settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_conversation_periods",)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-start_date", "-created_at"]
        verbose_name = "Conversation Period"
        verbose_name_plural = "Conversation Periods"

    def clean(self):
        super().clean()

        if self.start_date and self.end_date:
            if self.end_date < self.start_date:
                raise ValidationError(
                    "The end date cannot be earlier than the start date."
                )

    def __str__(self):
        return f"{self.name} ({self.start_date} - {self.end_date})"



class PlayerConversation(models.Model):

    period = models.ForeignKey(ConversationPeriod, on_delete=models.PROTECT, null=True, blank=True, related_name="player_conversations",)

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        COMPLETED = "COMPLETED", "Completed"

    player = models.ForeignKey(Player, on_delete=models.CASCADE, related_name="coaches_conversations",)
    team = models.ForeignKey(Team,on_delete=models.PROTECT, related_name="player_conversations",)
    coach = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="recorded_player_conversations",
    )

    season = models.CharField(max_length=20)
    cycle_name = models.CharField(
        max_length=100,
        blank=True,
        help_text="Example: First Conversation, Second Conversation",
    )

    conversation_date = models.DateField(default=timezone.localdate)
    summary = models.TextField( blank=True, help_text="General summary of the conversation.",)
    status = models.CharField( max_length=20, choices=Status.choices, default=Status.DRAFT,)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-conversation_date", "-created_at"]
        verbose_name = "Player Conversation"
        verbose_name_plural = "Player Conversations"

    def __str__(self):
        return f"{self.player} - {self.conversation_date}"







class ConversationPoint(models.Model):

    class PointType(models.TextChoices):
        STRENGTH = "STRENGTH", "Strength"
        DEVELOPMENT = "DEVELOPMENT", "Development Area"

    class Category(models.TextChoices):
        TECHNICAL = "TECHNICAL", "Technical"
        TACTICAL = "TACTICAL", "Tactical"
        PHYSICAL = "PHYSICAL", "Physical"
        MENTAL = "MENTAL", "Mental"
        SOCIAL = "SOCIAL", "Social"
        OTHER = "OTHER", "Other"

    class ProgressStatus(models.TextChoices):
        NOT_REVIEWED = "NOT_REVIEWED", "Not Reviewed"
        IMPROVED = "IMPROVED", "Improved"
        NO_CHANGE = "NO_CHANGE", "No Change"
        DECLINED = "DECLINED", "Declined"
        ACHIEVED = "ACHIEVED", "Achieved"
        ONGOING = "ONGOING", "Ongoing"

    conversation = models.ForeignKey(PlayerConversation, on_delete=models.CASCADE, related_name="points",)
    point_type = models.CharField(max_length=20, choices=PointType.choices,)
    category = models.CharField(max_length=20, choices=Category.choices, default=Category.OTHER,)
    title = models.CharField(max_length=200)
    description = models.TextField(help_text="Describe the strength or development area.",)
    action_plan = models.TextField(blank=True,help_text="What should the player work on?",)
    target_date = models.DateField(null=True, blank=True)
    previous_point = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="follow_up_points",
        help_text="Link this point to an earlier conversation point.",
    )

    progress_status = models.CharField(
        max_length=20,
        choices=ProgressStatus.choices,
        default=ProgressStatus.NOT_REVIEWED,
    )

    coach_notes = models.TextField(blank=True)

    order = models.PositiveIntegerField(default=0)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["order", "id"]
        verbose_name = "Conversation Point"
        verbose_name_plural = "Conversation Points"


    def clean(self):

        super().clean()

        # A conversation must exist before checking previous points.
        if not self.conversation_id:
            return

        if self.previous_point_id:

            previous = self.previous_point

            if previous.conversation.player_id != self.conversation.player_id:
                raise ValidationError(
                    "The previous point must belong to the same player."
                )

            if previous.pk == self.pk:
                raise ValidationError(
                    "A conversation point cannot refer to itself."
                )

            if (
                previous.conversation.conversation_date
                >= self.conversation.conversation_date
            ):
                raise ValidationError(
                    "The previous point must belong to an earlier conversation."
                )


    def __str__(self):
        return f"{self.get_point_type_display()}: {self.title}"


class ConversationPointVideo(models.Model):

    point = models.ForeignKey(ConversationPoint,on_delete=models.CASCADE,related_name="videos",)
    title = models.CharField(max_length=200)
    youtube_url = models.URLField(max_length=500,help_text="Paste the YouTube video or clip link.",)
    description = models.TextField(blank=True)
    start_seconds = models.PositiveIntegerField( null=True, blank=True, help_text="Optional starting time in seconds.",)
    end_seconds = models.PositiveIntegerField(null=True, blank=True, help_text="Optional ending time in seconds.",)

    added_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="conversation_point_videos",
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        verbose_name = "Conversation Point Video"
        verbose_name_plural = "Conversation Point Videos"

    def clean(self):
        if (
            self.start_seconds is not None
            and self.end_seconds is not None
            and self.end_seconds <= self.start_seconds
        ):
            raise ValidationError(
                "The ending time must be greater than the starting time."
            )

    def __str__(self):
        return f"{self.title} - {self.point.title}"






class TeamConversationReportUpload(models.Model):

    class ReportType(models.TextChoices):
        TEAM = "TEAM", "Team Report"
        GOALKEEPING = "GOALKEEPING", "Goalkeeping Report"

    report_type = models.CharField(
        max_length=20,
        choices=ReportType.choices,
        default=ReportType.TEAM,
    )

    team = models.ForeignKey(
        Team,
        on_delete=models.PROTECT,
        related_name="conversation_report_uploads",
        null=True,
        blank=True,
    )

    period = models.ForeignKey(
        ConversationPeriod,
        on_delete=models.PROTECT,
        related_name="team_report_uploads",
    )

    pdf_file = models.FileField(
        upload_to="coaches_conversation/team_reports/",
        validators=[FileExtensionValidator(["pdf"])],
    )

    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="uploaded_team_conversation_reports",
    )

    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-uploaded_at"]
        verbose_name = "Team Conversation PDF"
        verbose_name_plural = "Team Conversation PDFs"

        constraints = [
            models.UniqueConstraint(
                fields=["team", "period"],
                condition=models.Q(report_type="TEAM"),
                name="unique_team_conversation_pdf_per_period",
            ),
            models.UniqueConstraint(
                fields=["period"],
                condition=models.Q(report_type="GOALKEEPING"),
                name="unique_goalkeeping_pdf_per_period",
            ),
        ]

    def clean(self):
        super().clean()

        if self.report_type == self.ReportType.TEAM and not self.team:
            raise ValidationError("Please select a team for a team report.")

        if self.report_type == self.ReportType.GOALKEEPING:
            self.team = None

    def __str__(self):
        if self.report_type == self.ReportType.GOALKEEPING:
            return f"Goalkeeping Report - {self.period.name}"

        return f"{self.team} - {self.period.name}"
    
