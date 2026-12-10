
from django.contrib import admin

from .models import (
    PlayerConversation,
    ConversationPoint,
    ConversationPointVideo,
)


class ConversationPointInline(admin.TabularInline):
    model = ConversationPoint
    extra = 1


class ConversationPointVideoInline(admin.TabularInline):
    model = ConversationPointVideo
    extra = 1


@admin.register(PlayerConversation)
class PlayerConversationAdmin(admin.ModelAdmin):
    list_display = (
        "player",
        "team",
        "season",
        "conversation_date",
        "coach",
        "status",
    )
    list_filter = ("season", "team", "status", "conversation_date")
    search_fields = (
        "player__name",
        "player__second_name",
        "player__surname",
        "cycle_name",
    )
    date_hierarchy = "conversation_date"
    inlines = [ConversationPointInline]


@admin.register(ConversationPoint)
class ConversationPointAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "conversation",
        "point_type",
        "category",
        "progress_status",
    )
    list_filter = ("point_type", "category", "progress_status")
    search_fields = ("title", "description")
    inlines = [ConversationPointVideoInline]


@admin.register(ConversationPointVideo)
class ConversationPointVideoAdmin(admin.ModelAdmin):
    list_display = ("title", "point", "youtube_url", "created_at")
    search_fields = ("title", "youtube_url", "point__title")
