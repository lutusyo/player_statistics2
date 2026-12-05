#version1/players_app/models.py

from django.db import models
from django.urls import path
from version1.teams_app.models import AgeGroup, Team
from django import forms
from datetime import date

import re
from django.utils import timezone
from django.db.models import F, Max


import os
import uuid
from django.db import models, transaction


SEASON_CHOICES = [("2022/2023", "2022/2023"), ("2023/2024", "2023/2024"), ("2024/2025", "2024/2025"), ("2025/2026", "2025/2026"), ("2026/2027", "2026/2027"),] # Season choices

# Competition choices
COMPETITION_CHOICES = [('Local Friendly', 'Local Friendly'),('International Friendly', 'International Friendly'), ('NBC Youth League', 'NBC Youth League'),]
MEDICAL_TEST_CHOICES = [('DONE', 'DONE'), ('NOT DONE', 'NOT DONE'),] # Medical test Choices
PLAYER_STATUS_CHOICES = [('SIGNED', 'Signed'), ('TRIAL', 'Trial'), ('LOANED', 'Loaned'),]

# Specific position choices
SPECIFIC_POSITION_CHOICES = [
    # Goalkeepers
    ('GK', 'Goalkeeper'),

    # Defenders
    ('CB', 'Centre Back'),
    ('LB', 'Left Back'),
    ('RB', 'Right Back'),
    ('LWB', 'Left Wing Back'),
    ('RWB', 'Right Wing Back'),

    # Midfielders
    ('CDM', 'Defensive Midfielder'),
    ('CM', 'Central Midfielder'),
    ('CAM', 'Attacking Midfielder'),
    ('LM', 'Left Midfielder'),
    ('RM', 'Right Midfielder'),

    # Forwards / Wingers
    ('LW', 'Left Winger'),
    ('RW', 'Right Winger'),
    ('CF', 'Centre Forward'),
    ('ST', 'Striker'),
]

class Player(models.Model):
    name = models.CharField(max_length=50)
    second_name = models.CharField(max_length=50, default='Second_name')
    surname = models.CharField(max_length=50, default='surname')

    jina_maarufu = models.CharField(max_length=50, default='nickname', null=True, blank=True)
    team = models.ForeignKey(Team, on_delete=models.SET_NULL, null=True, blank=True, related_name='players')
    birthdate = models.DateField(null=True, blank=True)

    leve_of_education = models.CharField(max_length=20, default='FORM-4', null=True, blank=True)
    real_dob = models.DateField(null=True, blank=True)

    place_of_birth = models.CharField(max_length=100, default="Tanzania")
    nationality = models.CharField(max_length=50, default="Tanzania")
    passport_number = models.CharField(max_length=20, null=True, blank=True)
    medical_test = models.CharField(max_length=10, choices=MEDICAL_TEST_CHOICES, default='NOT DONE')
    joined_year = models.PositiveIntegerField(null=True, blank=True)
    position = models.CharField(max_length=50,
        choices=[
            ('Forward', 'Forward'), ('Winger', 'Winger'),
            ('Midfielder', 'Midfielder'), ('Defender', 'Defender'),
            ('Goalkeeper', 'Goalkeeper'),       
        ]
    )
    specific_position = models.CharField(max_length=10, choices=SPECIFIC_POSITION_CHOICES, null=True, blank=True,help_text="e.g., CB, RW, LW, CM, etc.")
    foot_preference = models.CharField(max_length=5, choices=[('Left', 'Left'), ('Right', 'Right')], default='Right')
    jersey_number = models.PositiveIntegerField(default=0)
    former_club = models.CharField(max_length=50, default="Null")
    photo = models.ImageField(upload_to='player_photos/', default='files_to_be_imported/default_image.png')
    age_group = models.ForeignKey(AgeGroup, on_delete=models.SET_NULL, null=True, blank=True)
    player_phone = models.CharField(max_length=20, null=True, blank=True)
    parent_phone =models.CharField(max_length=20, null=True, blank=True)

    status = models.CharField(max_length=10, choices=PLAYER_STATUS_CHOICES,default='SIGNED')
    
    is_active = models.BooleanField(default=True)
    

    def __str__(self):
        return f"{self.full_name}" # - {self.age_group} - {self.team}"

    @property
    def full_name(self):
        parts = [self.name, self.second_name, self.surname]
        return " ".join([p for p in parts if p and p.lower() not in ["second_name", "surname"]])

    @property
    def bmi(self):
        latest = self.measurements.order_by('-date_measured').first()
        if latest:
            h = float(latest.height)/100
            w = float(latest.weight)
            return round(w/(h*h),1)
        return None
    
    @property
    def current_measurement(self):
        return self.measurements.order_by('-date_measured').first()

    @property
    def last_three_measurements(self):
        return self.measurements.order_by('-date_measured')[:3]
    
    @property
    def age_using_birthdate(self):
        """ Age calculated using birthdate fields"""
        if not self.birthdate:
            return None
        today = date.today()
        return today.year - self.birthdate.year - ((today.month, today.day)<(self.birthdate.month, self.birthdate.day))
    
    @property
    def real_age(self):
        """ Age calculated using real_dob fields"""
        if not self.real_dob:
            return None
        today = date.today()
        return today.year - self.real_dob.year - ((today.month, today.day)<(self.real_dob.month, self.real_dob.day))


    @property
    def main_photo(self):
        return (self.photos.filter(is_main=True).first()
                or self.photos.filter(category='PORTRAIT').first())

    @property
    def main_photo_url(self):
        p = self.main_photo
        if p:
            return p.image.url
        return self.photo.url if self.photo else None

    @property
    def profile_gallery(self):
        """Used by the profile page / PDF."""
        qs = self.photos.filter(show_on_profile=True)
        main = self.main_photo
        if main:
            qs = qs.exclude(pk=main.pk)
        return {
            'main': main,
            'action': qs.filter(category='ACTION'),
            'national': qs.filter(category='NATIONAL'),
            'other': qs.exclude(category__in=['ACTION', 'NATIONAL']),
        }



        # ---- Key strengths: latest published review
    @property
    def latest_strength_review(self):
        return self.strength_reviews.filter(is_published=True).first()

    @property
    def latest_key_strengths(self):
        r = self.latest_strength_review
        return list(r.items.all()) if r else []

    # ---- Video clips
    def _clips(self):
        return (self.video_clips.filter(show_on_profile=True)
                .annotate(latest_match=Max('segments__date_played'))
                .order_by(F('latest_match').desc(nulls_last=True),
                          F('published_on').desc(nulls_last=True), '-id'))

    @property
    def latest_video_clip(self):
        """Video whose newest match is the most recent."""
        return self._clips().first()

    @property
    def featured_video_clip(self):
        return self.video_clips.filter(show_on_profile=True, is_featured=True).first() or self.latest_video_clip

    def video_clips_on(self, day):
        """Videos that contain a segment from a match played on this date."""
        return self._clips().filter(segments__date_played=day).distinct()

    def segments_on(self, day):
        return PlayerClipSegment.objects.filter(clip__player=self, clip__show_on_profile=True,
                                                date_played=day)





class PlayerMeasurement(models.Model):
    player =models.ForeignKey(Player, on_delete=models.CASCADE, related_name='measurements')
    height = models.DecimalField(max_digits=5, decimal_places=2, default=170)
    weight = models.DecimalField(max_digits=5, decimal_places=2, default=65)
    date_measured = models.DateField(auto_now_add=True)

    class Meta:
        ordering = ['-date_measured']

    def __str__(self):
        return f"{self.player.name} - {self.date_measured}"

# Career stage for each player
class PlayerCareerStage(models.Model):
    STAGE_CHOICES = [
        ('academy', 'Academy'),
        ('club', 'Club'),
        ('national', 'National Team'),
    ]

    player = models.ForeignKey( Player, on_delete=models.CASCADE, related_name='career_stages')

    stage_type = models.CharField(max_length=20, choices=STAGE_CHOICES)
    team_name = models.CharField(max_length=100)
    start_year = models.PositiveIntegerField()
    end_year = models.PositiveIntegerField(null=True, blank=True)

    position = models.CharField(max_length=50, blank=True)
    matches_played = models.PositiveIntegerField(default=0)
    minutes_played = models.PositiveIntegerField(default=0)
    goals_scored = models.PositiveIntegerField(default=0)
    assists = models.PositiveIntegerField(default=0)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ['start_year']

    def __str__(self):
        return f"{self.player.name} - {self.team_name} ({self.start_year}-{self.end_year or 'Present'})"








def player_photo_path(instance, filename):
    """player_photos/gallery/player_12/<random>.jpg  (no filename clashes)"""
    ext = os.path.splitext(filename)[1].lower()
    return f"player_photos/gallery/player_{instance.player_id}/{uuid.uuid4().hex}{ext}"


PHOTO_CATEGORY_CHOICES = [
    ('PORTRAIT', 'Portrait / profile'),
    ('ACTION',   'Match action'),
    ('NATIONAL', 'National team'),
    ('TRAINING', 'Training'),
    ('TEAM',     'Team / group'),
    ('EVENT',    'Event / signing / award'),
    ('OTHER',    'Other'),
]


class PlayerPhoto(models.Model):
    player = models.ForeignKey(Player, on_delete=models.CASCADE, related_name='photos')
    image = models.ImageField(
        upload_to=player_photo_path,
        width_field='image_width', height_field='image_height',
    )
    # filled automatically, useful to choose portrait/landscape layout in the page/PDF
    image_width = models.PositiveIntegerField(null=True, blank=True, editable=False)
    image_height = models.PositiveIntegerField(null=True, blank=True, editable=False)

    # What kind of photo is it, and how should it be used on the profile page
    category = models.CharField(max_length=10, choices=PHOTO_CATEGORY_CHOICES, default='ACTION')
    is_main = models.BooleanField(default=False, help_text="Main profile photo (only one per player).")
    show_on_profile = models.BooleanField(default=True)
    display_order = models.PositiveIntegerField(default=0, help_text="Lower number shows first.")

    # When / who / where
    caption = models.CharField(max_length=200, null=True, blank=True)
    date_taken = models.DateField(null=True, blank=True)
    season = models.CharField(max_length=9, choices=SEASON_CHOICES, null=True, blank=True)
    team_represented = models.CharField(
        max_length=100, null=True, blank=True,
        help_text="e.g. Azam FC, Tanzania U20, Tanzania U23, Tanzania Futsal",
    )
    opponent = models.CharField(max_length=100, null=True, blank=True)
    competition = models.CharField(
        max_length=100, null=True, blank=True,
        help_text="e.g. NBC Youth League, Local Friendly, CECAFA U-20 Championship",
    )
    match_result = models.CharField(max_length=20, null=True, blank=True, help_text="e.g. 2-1")
    venue = models.CharField(max_length=150, null=True, blank=True)
    city = models.CharField(max_length=100, null=True, blank=True)
    country = models.CharField(max_length=100, null=True, blank=True, default="Tanzania")

    photographer = models.CharField(max_length=100, null=True, blank=True)
    notes = models.TextField(null=True, blank=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['display_order', '-date_taken', '-uploaded_at']
        indexes = [models.Index(fields=['player', 'category'])]
        constraints = [
            models.UniqueConstraint(
                fields=['player'], condition=models.Q(is_main=True),
                name='one_main_photo_per_player',
            )
        ]

    def __str__(self):
        return f"{self.player.name} - {self.category} - {self.date_taken or 'no date'}"

    def save(self, *args, **kwargs):
        with transaction.atomic():
            if self.is_main and self.player_id:      # keep only one main photo
                PlayerPhoto.objects.filter(player_id=self.player_id, is_main=True)\
                    .exclude(pk=self.pk).update(is_main=False)
            super().save(*args, **kwargs)

    @property
    def is_portrait(self):
        if self.image_width and self.image_height:
            return self.image_height >= self.image_width
        return None

    @property
    def display_caption(self):
        """Caption if you typed one, otherwise built from the fields that exist."""
        if self.caption:
            return self.caption
        bits = []
        if self.team_represented and self.opponent:
            bits.append(f"{self.team_represented} vs {self.opponent}")
        elif self.opponent:
            bits.append(f"vs {self.opponent}")
        elif self.team_represented:
            bits.append(self.team_represented)
        bits += [v for v in (self.competition, self.venue) if v]
        if self.date_taken:
            bits.append(self.date_taken.strftime("%b %d, %Y"))
        return ", ".join(bits)



# ---------------------------------------------------------------- KEY STRENGTHS
class PlayerStrengthReview(models.Model):
    """One assessment = one dated list of key strengths. The page shows the latest one."""
    player = models.ForeignKey(Player, on_delete=models.CASCADE, related_name='strength_reviews')
    date_assessed = models.DateField(default=timezone.localdate)
    season = models.CharField(max_length=9, choices=SEASON_CHOICES, null=True, blank=True)
    assessed_by = models.CharField(max_length=100, null=True, blank=True)
    notes = models.TextField(null=True, blank=True)
    is_published = models.BooleanField(default=True, help_text="Untick to hide from the profile page.")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-date_assessed', '-id']

    def __str__(self):
        return f"{self.player.name} strengths ({self.date_assessed})"


class PlayerKeyStrength(models.Model):
    review = models.ForeignKey(PlayerStrengthReview, on_delete=models.CASCADE, related_name='items')
    text = models.CharField(max_length=255)
    display_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['display_order', 'id']

    def __str__(self):
        return self.text


# ---------------------------------------------------------------- VIDEO CLIPS
CLIP_TYPE_CHOICES = [
    ('HIGHLIGHT', 'Highlights'),
    ('FULL_MATCH', 'Full match (player focus)'),
    ('GOAL', 'Goal'),
    ('ASSIST', 'Assist'),
    ('SKILLS', 'Skills / training'),
    ('OTHER', 'Other'),
]
PLATFORM_CHOICES = [
    ('YOUTUBE', 'YouTube'), ('DRIVE', 'Google Drive'), ('INSTAGRAM', 'Instagram'),
    ('TIKTOK', 'TikTok'), ('FACEBOOK', 'Facebook'), ('OTHER', 'Other'),
]


class PlayerVideoClip(models.Model):
    """One video link (YouTube, Drive...). It may contain many segments from different matches."""
    player = models.ForeignKey(Player, on_delete=models.CASCADE, related_name='video_clips')
    url = models.URLField(max_length=500)
    title = models.CharField(max_length=150, null=True, blank=True)
    clip_type = models.CharField(max_length=12, choices=CLIP_TYPE_CHOICES, default='HIGHLIGHT')
    platform = models.CharField(max_length=10, choices=PLATFORM_CHOICES, default='OTHER', editable=False)
    published_on = models.DateField(null=True, blank=True, help_text="When this video was made or uploaded.")
    description = models.TextField(null=True, blank=True)
    is_featured = models.BooleanField(default=False, help_text="Use in the profile 'Watch video' button.")
    show_on_profile = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = [F('published_on').desc(nulls_last=True), '-id']

    def __str__(self):
        return f"{self.player.name} - {self.title or self.clip_type}"

    def save(self, *args, **kwargs):
        u = (self.url or '').lower()
        self.platform = ('YOUTUBE' if 'youtube.com' in u or 'youtu.be' in u else
                         'DRIVE' if 'drive.google' in u else
                         'INSTAGRAM' if 'instagram.com' in u else
                         'TIKTOK' if 'tiktok.com' in u else
                         'FACEBOOK' if 'facebook.com' in u or 'fb.watch' in u else 'OTHER')
        super().save(*args, **kwargs)

    @property
    def youtube_id(self):
        m = re.search(r'(?:youtu\.be/|v=|embed/|shorts/)([\w-]{11})', self.url or '')
        return m.group(1) if m else None

    @property
    def thumbnail_url(self):
        return f"https://img.youtube.com/vi/{self.youtube_id}/hqdefault.jpg" if self.youtube_id else None

    # ---- summary of what is inside the video (built from the segments)
    @property
    def date_range(self):
        d = list(self.segments.exclude(date_played__isnull=True)
                 .order_by('date_played').values_list('date_played', flat=True))
        return (d[0], d[-1]) if d else (None, None)

    @property
    def opponents(self):
        return list(dict.fromkeys(self.segments.exclude(opponent__isnull=True)
                                  .exclude(opponent='').values_list('opponent', flat=True)))

    @property
    def competitions(self):
        return list(dict.fromkeys(self.segments.exclude(competition__isnull=True)
                                  .exclude(competition='').values_list('competition', flat=True)))


class PlayerClipSegment(models.Model):
    """A short piece inside a video: one match, one opponent, one competition."""
    clip = models.ForeignKey(PlayerVideoClip, on_delete=models.CASCADE, related_name='segments')
    match = models.ForeignKey('matches_app.Match', on_delete=models.SET_NULL,
                              null=True, blank=True, related_name='player_segments')
    date_played = models.DateField(null=True, blank=True)
    opponent = models.CharField(max_length=100, null=True, blank=True)
    competition = models.CharField(max_length=100, null=True, blank=True)
    result = models.CharField(max_length=20, null=True, blank=True, help_text="e.g. 2-1")
    start_seconds = models.PositiveIntegerField(null=True, blank=True, help_text="Where it starts in the video, in seconds.")
    end_seconds = models.PositiveIntegerField(null=True, blank=True)
    description = models.CharField(max_length=200, null=True, blank=True, help_text="e.g. Goal, assist, dribble")
    display_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['display_order', 'date_played', 'id']

    def __str__(self):
        return f"{self.clip} | {self.opponent or 'unknown'} ({self.date_played or 'no date'})"

    def save(self, *args, **kwargs):
        if self.match_id and not self.date_played:
            self.date_played = getattr(self.match, 'date', None)     # <- your Match date field name
        super().save(*args, **kwargs)

    @property
    def start_label(self):
        if self.start_seconds is None:
            return None
        m, s = divmod(self.start_seconds, 60)
        return f"{m}:{s:02d}"

    @property
    def link(self):
        """Link that jumps straight to this segment (YouTube), otherwise the plain link."""
        yt = self.clip.youtube_id
        if yt and self.start_seconds is not None:
            return f"https://youtu.be/{yt}?t={self.start_seconds}"
        return self.clip.url

    @property
    def full_match_url(self):
        return getattr(self.match, 'full_match_video_url', None) if self.match_id else None