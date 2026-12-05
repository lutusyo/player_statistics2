from django.urls import path
from version1.players_app.views  import (
     players_list, player_details, player_matches_details,
      export_team_players_to_excel, player_clips
     )
from version1.players_app.views  import player_profile2

app_name = 'players_app'

urlpatterns = [

    path('players/', players_list.player_list, name='team_statistics'),
    path('players/<int:player_id>/', player_details.player_detail, name='player_detail'),

    # player-match-details, allow 'total' for aggregation
    path('player/<int:player_id>/match/<str:match_id>/', player_matches_details.player_match_detail, name='player_match_detail'),
    
    # Export team players to excel
    path("export_players/<int:team_id>/", export_team_players_to_excel.export_team_players_to_excel_view, name="export_team_players"),

    # Clips
    path("players/<int:player_id>/match/<int:match_id>/clips/", player_clips.player_match_clips, name='player_match_clips'),
    path('players/<int:player_id>/clips/<str:category>/', player_clips.player_category_clips, name='player_category_clips'),

    #New Player profile
    path('players/<int:pk>/profile/', player_profile2.player_profile, name='player_profile'),
    path('players/<int:pk>/profile/pdf/', player_profile2.player_profile_pdf, name='player_profile_pdf'),
    
]
