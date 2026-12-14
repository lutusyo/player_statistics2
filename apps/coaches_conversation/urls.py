from django.urls import path
from . import views

app_name = "coaches_conversation"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),

    path("periods/", views.conversation_periods, name="conversation_periods"),
    path("periods/create/", views.create_conversation_period, name="create_conversation_period"),

    path("team/<int:team_id>/", views.team_players, name="team_players"),
    path( "team/<int:team_id>/player/<int:player_id>/new/", views.create_conversation, name="create_conversation",),
    
    path("conversation/<int:conversation_id>/", views.conversation_detail, name="conversation_detail"),
    path("conversation/<int:conversation_id>/add-point/", views.add_conversation_point, name="add_conversation_point"),

    path("player/<int:player_id>/", views.player_profile, name="player_profile"),
    path("player/<int:player_id>/compare/", views.compare_conversations, name="compare_conversations"),

    path("methodology-dashboard/", views.methodology_dashboard, name="methodology_dashboard"),
    path("player/<int:player_id>/development-report/", views.player_development_report, name="player_development_report"),
    path("player/<int:player_id>/development-report/pdf/", views.player_development_report_pdf, name="player_development_report_pdf"),

    path("conversation/<int:pk>/complete/", views.complete_conversation, name="complete_conversation"),
    path("methodology-dashboard/team-report/pdf/", views.team_conversations_report_pdf, name="team_conversations_report_pdf"),

    # Temporary PDF Download
    path("team-report/<int:report_id>/download/", views.download_team_conversation_pdf,name="download_team_conversation_pdf",),

    path("team-report/<int:report_id>/preview/", views.preview_team_conversation_pdf, name="preview_team_conversation_pdf",),
    path("team-report/<int:report_id>/view-file/", views.view_team_conversation_pdf_file, name="view_team_conversation_pdf_file",),

]
