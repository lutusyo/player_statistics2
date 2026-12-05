from collections import OrderedDict, defaultdict
from django.db.models import Count, Sum, Q

from version1.lineup_app.models import MatchLineup
from version1.tagging_app.models import AttemptToGoal, OutcomeChoices
from version2.tagging_app_v2.models import PassEvent_v2

ZERO = {'games': 0, 'mins': 0, 'starts': 0, 'goals': 0, 'assists': 0, 'yellow': 0, 'red': 0}


def _key(season, comp):
    return (str(season or 'Unknown'), comp or 'Other')


def season_tables(player):
    rows = defaultdict(lambda: dict(ZERO))
    by = ('match__season', 'match__competition__name')

    # Games, minutes, starts
    lineups = (MatchLineup.objects
               .filter(player=player, match__isnull=False, is_unused_sub=False)
               .filter(Q(is_starting=True) | Q(time_in__isnull=False))
               .values(*by)
               .annotate(games=Count('id'), mins=Sum('minutes_played'),
                         starts=Count('id', filter=Q(is_starting=True))))
    for r in lineups:
        row = rows[_key(*(r[k] for k in by))]
        row['games'], row['mins'], row['starts'] = r['games'], r['mins'] or 0, r['starts']

    # Goals and assists
    goal = Q(outcome=OutcomeChoices.ON_TARGET_GOAL, is_own_goal=False, is_opponent=False)
    for field, label in (('player', 'goals'), ('assist_by', 'assists')):
        q = (AttemptToGoal.objects.filter(**{field: player}).filter(goal)
             .values(*by).annotate(n=Count('id')))
        for r in q:
            rows[_key(*(r[k] for k in by))][label] = r['n']

    # Cards: the actor of a foul is the player who committed it and gets the card
    fouls = PassEvent_v2.objects.filter(actor__player=player, action_type__icontains='foul')
    for label, word in (('yellow', 'yellow'), ('red', 'red')):
        q = (fouls.filter(foul_outcome__icontains=word)
             .values(*by).annotate(n=Count('id')))
        for r in q:
            rows[_key(*(r[k] for k in by))][label] = r['n']

    seasons = OrderedDict()
    for (season, comp), row in sorted(rows.items(), key=lambda kv: (kv[0][0], kv[1]['games']), reverse=True):
        s = seasons.setdefault(season, {'season': season, 'rows': [], 'total': dict(ZERO)})
        s['rows'].append({'competition': comp, **row})
        for k in ZERO:
            s['total'][k] += row[k]
    return list(seasons.values())


def profile_context(player, pdf=False):
    m = player.current_measurement
    return {
        'player': player, 'pdf': pdf,
        'dob': player.real_dob or player.birthdate,
        'age': player.real_age or player.age_using_birthdate,
        'height': m.height if m else None, 'weight': m.weight if m else None,
        'gallery': player.profile_gallery,
        'seasons': season_tables(player),
        'show_events': True,
        'show_cards': True,
        'national': player.career_stages.filter(stage_type='national').order_by('-start_year')[:3],
        'strengths': player.latest_key_strengths,
        'video': player.featured_video_clip,
    }