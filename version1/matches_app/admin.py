from django.contrib import admin
from django.utils.html import format_html
from version1.matches_app.models import Country, Region, Venue, Match, Competition, CompetitionSeason, CompetitionTeam, CompetitionRule


class RegionInline(admin.TabularInline): # Inline for Regions in Country
    model = Region
    extra = 1

@admin.register(Country)                # Country Admin
class CountryAdmin(admin.ModelAdmin):
    list_display = ("name",)
    search_fields = ("name",)
    inlines = [RegionInline]

@admin.register(Region)                 # Region Admin
class RegionAdmin(admin.ModelAdmin):
    list_display = ("name", "country")
    list_filter = ("country",)
    search_fields = ("name", "country__name")

@admin.register(Venue)                  # Venue Admin
class VenueAdmin(admin.ModelAdmin):
    list_display = ("name", "region", "get_country")
    list_filter = ("region__country", "region")
    search_fields = ("name", "region__name", "region__country__name")

    def get_country(self, obj):
        return obj.region.country.name if obj.region and obj.region.country else "-"
    get_country.short_description = "Country"

@admin.register(Competition)                # Competition Admin (NEW)
class CompetitionAdmin(admin.ModelAdmin):
    list_display = ("name", "type", "logo_preview")
    list_filter = ("type",)
    search_fields = ("name", "type")

    def logo_preview(self, obj):
        if obj.logo:
            return format_html('<img src="{}" width="30" />', obj.logo.url)
        return "-"
    logo_preview.short_description = "Logo"



@admin.register(CompetitionSeason)
class CompetitionSeasonAdmin(admin.ModelAdmin):
    list_display = ("competition", "season", "is_active",)
    list_filter = ("competition","season","is_active",)


@admin.register(CompetitionTeam)
class CompetitionTeamAdmin(admin.ModelAdmin):
    list_display = ("competition_season", "team", "is_active",)
    list_filter = ("competition_season","is_active",)
    search_fields = ("team__name","team__short_name",)

@admin.register(CompetitionRule)
class CompetitionRuleAdmin(admin.ModelAdmin):
    list_display = ("title", "competition_season", "order", "is_active",)
    list_filter = ("competition_season", "is_active",)
    search_fields = ("title", "description",)
    ordering = ("competition_season", "order",)


@admin.register(Match)                  # Match Admin
class MatchAdmin(admin.ModelAdmin):
    list_display = (
        "home_team", "away_team", "date",
        "competition_logo", "competition_season", "venue",
        "get_region", "age_group", "full_match_video_url")
    

    list_filter = (
        "competition__type", "season", "age_group", "group",
        "venue__region__country", "venue__region", )

    search_fields = ("home_team__name", "away_team__name", "venue__name")

    def get_region(self, obj):           # Show region
        return obj.venue.region.name if obj.venue and obj.venue.region else "-"
    get_region.short_description = "Region"

    def get_country(self, obj):         # Show country
        return (
            obj.venue.region.country.name
            if obj.venue and obj.venue.region and obj.venue.region.country
            else "-"
        )
    get_country.short_description = "Country"

    # Show competition name
    def competition_name(self, obj):
        return obj.competition.name if obj.competition else "-"
    competition_name.short_description = "Competition"

    # Show competition logo
    def competition_logo(self, obj):
        if obj.competition and obj.competition.logo:
            return format_html('<img src="{}" width="30" />', obj.competition.logo.url)
        return "-"
    competition_logo.short_description = "Logo"





    
