# matches_app/models.py

from django.db import models
from version1.teams_app.models import AgeGroup, Team
from version1.players_app.models import Player
from django.utils import timezone
from datetime import datetime, timedelta

from apps.core.choices import CompetitionType, SeasonChoices, PitchType


class Country(models.Model):
    name = models.CharField(max_length=50, unique=True)

    def __str__(self):
        return self.name


class Region(models.Model):
    name = models.CharField(max_length=50)
    country = models.ForeignKey(
        Country, on_delete=models.CASCADE, related_name="regions", null=True, blank=True
    )

    class Meta:
        unique_together = ("name", "country")

    def __str__(self):
        if self.country:
            return f"{self.name} ({self.country.name})"
        return self.name


class Venue(models.Model):
    name = models.CharField(max_length=100, unique=True)
    region = models.ForeignKey(Region, on_delete=models.CASCADE, related_name='venues')

    def __str__(self):
        return f"{self.name} ({self.region.name})"


class Competition(models.Model):
    name = models.CharField(max_length=100, unique=True)
    type = models.CharField(max_length=50, choices=CompetitionType.choices)
    logo = models.ImageField(upload_to='competition_logos/', null=True, blank=True)

    def __str__(self):
        return self.name


class CompetitionSeason(models.Model):
    competition = models.ForeignKey(Competition, on_delete=models.CASCADE, related_name="seasons")
    season = models.CharField(max_length=20, choices=SeasonChoices.choices)

    # Competition branding for this season
    supervising_organization_logo = models.ImageField(upload_to="competition_organization/",null=True, blank=True)
    competition_season_logo = models.ImageField(upload_to="competition_organization/", null=True,blank=True)


    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["competition", "season"],
                name="unique_competition_season"
            )
        ]
        ordering = ["-season"]

    def __str__(self):
        return f"{self.competition.name} - {self.season}"


class CompetitionTeam(models.Model):
    competition_season = models.ForeignKey(CompetitionSeason,on_delete=models.CASCADE, related_name="participating_teams")
    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name="competition_entries")
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["competition_season", "team"],
                name="unique_team_in_competition_season"
            )
        ]
        ordering = ["team__name"]

    def __str__(self):
        return ( f"{self.team} - " f"{self.competition_season}")


class CompetitionRule(models.Model):
    competition_season = models.ForeignKey(CompetitionSeason, on_delete=models.CASCADE, related_name="rules",)
    title = models.CharField(max_length=150)
    description = models.TextField()
    order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["order", "id"]

    def __str__(self):
        return f"{self.competition_season} - {self.title}"

    

class Match(models.Model):

    competition_season = models.ForeignKey( CompetitionSeason, on_delete=models.SET_NULL, null=True, blank=True, related_name="matches")

    home_team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name='home_matches')
    away_team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name='away_matches')
    date = models.DateField()
    time = models.TimeField(null=True, blank=True)  # kickoff time
    venue = models.ForeignKey(Venue, on_delete=models.SET_NULL, null=True, blank=True)
    pitch_type = models.CharField(max_length=20,choices=PitchType.choices, default=PitchType.ARTIFICIAL, null=True, blank=True)
    season = models.CharField(max_length=20, choices=SeasonChoices.choices)
    competition = models.ForeignKey(Competition, on_delete=models.SET_NULL, null=True, blank=True)
    age_group = models.ForeignKey(AgeGroup, on_delete=models.SET_NULL, null=True, blank=True)


    # Match number
    match_no = models.PositiveIntegerField(null=True, blank=True, default=None, help_text="Match number in competition")
    # Optional group/phase (e.g., Group A, Quarterfinals)
    group = models.CharField( max_length=50, blank=True, null=True, default=None, help_text="Optional group/phase for competition")
    # Round/stage
    round = models.CharField(max_length=50, blank=True, null=True, default=None,help_text="Competition round or stage")
    
    opponent_yellow_cards = models.PositiveIntegerField(default=0)
    opponent_red_cards = models.PositiveIntegerField(default=0)
    rating_links_sent = models.BooleanField(default=False)

    home_score = models.PositiveIntegerField(default=0)
    away_score = models.PositiveIntegerField(default=0)
    result_status = models.CharField(max_length=20,
    choices=[
        ("SCHEDULED", "Scheduled"),
        ("LIVE", "Live"),
        ("FINISHED", "Finished"),
        ("POSTPONED", "Postponed"),
        ("CANCELLED", "Cancelled"),
        ("ABANDONED", "Abandoned"),
    ],default="SCHEDULED",)



    # Post-match technical review
    methodology_review = models.TextField(blank=True,  null=True, 
    help_text="Methodolgy Director's post Match observations, strength, weaknesses, and areas for improvement. ")
    
    full_match_video_url = models.URLField(max_length=500, null=True, blank=True, help_text="Link to the full match video")


    def __str__(self):
        return f"{self.home_team.name} vs {self.away_team.name} ({self.date})"

    @property
    def start_time(self):
        """Return kickoff as timezone-aware datetime."""
        if self.time:
            dt = datetime.combine(self.date, self.time)  # naive
            return timezone.make_aware(dt)  # make it aware using Django settings
        return None

    @property
    def end_time(self):
        """Return match end time (90 mins after start)."""
        if self.start_time:
            return self.start_time + timedelta(minutes=90)
        return None

    def elapsed_minutes(self):
        """Return how many minutes have passed since kickoff."""
        if not self.start_time:
            return 0
        now = timezone.now()
        if now > self.end_time:
            return 90
        return int((now - self.start_time).total_seconds() // 60)

    def status(self):
        """Return match status string."""
        if not self.start_time:
            return "not_started"
        now = timezone.now()
        if now >= self.end_time:
            return "ended"
        return "running"



