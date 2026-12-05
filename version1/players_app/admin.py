from django.contrib import admin
from django.utils.html import format_html

from version1.players_app.models import (
    Player, PlayerCareerStage, PlayerMeasurement, PlayerPhoto,
    PlayerStrengthReview, PlayerKeyStrength, PlayerVideoClip, PlayerClipSegment,
)


# ---------------------------------------------------------------- INLINES (must come first)
class PlayerCareerStageInline(admin.TabularInline):
    model = PlayerCareerStage
    extra = 1


class PlayerMeasurementInline(admin.TabularInline):
    model = PlayerMeasurement
    extra = 1
    readonly_fields = ('date_measured',)


class PlayerPhotoInline(admin.StackedInline):
    model = PlayerPhoto
    extra = 0
    fields = ('image', 'category', 'is_main', 'show_on_profile', 'display_order',
              ('date_taken', 'season'), ('team_represented', 'opponent'),
              ('competition', 'match_result'), ('venue', 'city', 'country'),
              'caption', 'photographer', 'notes')


class PlayerVideoClipInline(admin.TabularInline):      # inside the Player page
    model = PlayerVideoClip
    extra = 0
    fields = ('url', 'title', 'clip_type', 'published_on', 'is_featured', 'show_on_profile')
    show_change_link = True                             # click to add segments


class PlayerClipSegmentInline(admin.TabularInline):    # inside the video page
    model = PlayerClipSegment
    extra = 3
    fields = ('match', 'date_played', 'opponent', 'competition', 'result',
              'start_seconds', 'end_seconds', 'description', 'display_order')
    raw_id_fields = ('match',)


class PlayerKeyStrengthInline(admin.TabularInline):
    model = PlayerKeyStrength
    extra = 4
    fields = ('text', 'display_order')


# ---------------------------------------------------------------- MODEL ADMINS
@admin.register(Player)
class PlayerAdmin(admin.ModelAdmin):
    list_display = ("name", "second_name", "surname", "jersey_number", "team", "current_bmi", "status")
    list_filter = ("team", "position", "status")
    search_fields = ("name", "second_name", "surname")
    inlines = [PlayerCareerStageInline, PlayerMeasurementInline,
               PlayerPhotoInline, PlayerVideoClipInline]

    def current_bmi(self, obj):
        return obj.bmi
    current_bmi.short_description = "BMI"


@admin.register(PlayerVideoClip)
class PlayerVideoClipAdmin(admin.ModelAdmin):
    list_display = ('player', 'title', 'clip_type', 'published_on', 'platform', 'is_featured')
    list_filter = ('clip_type', 'platform', 'is_featured')
    search_fields = ('player__name', 'player__surname', 'title', 'segments__opponent')
    inlines = [PlayerClipSegmentInline]


@admin.register(PlayerStrengthReview)
class PlayerStrengthReviewAdmin(admin.ModelAdmin):
    list_display = ('player', 'date_assessed', 'season', 'assessed_by', 'is_published')
    list_filter = ('season', 'is_published')
    search_fields = ('player__name', 'player__surname')
    inlines = [PlayerKeyStrengthInline]


@admin.register(PlayerPhoto)
class PlayerPhotoAdmin(admin.ModelAdmin):
    list_display = ('thumb', 'player', 'category', 'opponent', 'competition', 'date_taken', 'is_main')
    list_filter = ('category', 'season', 'competition', 'is_main')
    search_fields = ('player__name', 'player__surname', 'opponent', 'competition', 'venue')

    def thumb(self, obj):
        return format_html('<img src="{}" style="height:48px;border-radius:4px">', obj.image.url)