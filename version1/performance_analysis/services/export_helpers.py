"""
export_helpers.py

Shared data preparation for the PDF, Excel and PowerPoint exports.

All three exports read the same snapshot (run.results_snapshot) and use these
helpers, so numbers, labels, colours and ordering are identical everywhere
and always match the analysis page.

Keep this file in the SAME folder as pdf_export.py, excel_export.py and
pptx_export.py (they import it with `from .export_helpers import ...`).
"""

from django.core.files.storage import default_storage

# ----------------------------------------------------------------- colours
# Hex strings without '#'. Each exporter converts them to its own colour type.
NAVY_HEX = "17365D"
BLUE_HEX = "4FB9FF"          # games-summary header (same as the web page)
WIN_HEX = "28A745"
DRAW_HEX = "FFC107"
LOSE_HEX = "DC3545"
LINE_HEX = "2E86DE"

# Text colour of the GAMES / WIN / DRAW / LOSE row labels
ROW_LABEL_HEX = {
    "GAMES": "212529",
    "WIN": "1E7B34",
    "DRAW": "B38600",
    "LOSE": "DC3545",
}

# Light background colours (match the web page badges / alerts)
STATUS_HEX = {
    "IMPROVING": "C6EFCE",
    "DECLINING": "FFC7CE",
    "STABLE": "E7E6E6",
}
SEVERITY_HEX = {
    "positive": "C6EFCE",
    "critical": "FFC7CE",
    "warning": "FFEB9C",
    "info": "E7E6E6",
}
LOW_SAMPLE_HEX = "E7E6E6"
TOTAL_ROW_HEX = "D9EAF7"


# ----------------------------------------------------------------- generic
def get_squad_photo_bytes(report):
    for photo in report.get("squad_photos", []):
        photo_path = photo.get("photo_path")

        if photo_path and default_storage.exists(photo_path):
            with default_storage.open(photo_path, "rb") as image_file:
                return image_file.read()

    return None


def get_team_label(item):
    team_name = item.get("team_name") or item.get("name") or "-"
    age_group = item.get("age_group")
    return f"{team_name} ({age_group})" if age_group else team_name


def fmt(value, suffix=""):
    """None / '' -> '-', otherwise the value with an optional suffix."""
    if value is None or value == "":
        return "-"
    return f"{value}{suffix}"


def chunked(rows, size):
    return [rows[i:i + size] for i in range(0, len(rows), size)]


def deep_analysis(report):
    return report.get("deep_analysis") or {}


def deep_teams(report):
    return deep_analysis(report).get("teams") or []


def min_sample(report):
    return (deep_analysis(report).get("settings") or {}).get("min_sample", 5)


# ----------------------------------------------------------- games summary
def games_summary_periods(report):
    return report.get("games_summary") or []


def games_summary_table(period):
    """Headers + 4 rows (GAMES / WIN / DRAW / LOSE) with a TOTAL column."""
    teams = period.get("teams") or []
    totals = period.get("totals") or {}

    headers = [""] + [t.get("label", "-") for t in teams] + ["TOTAL"]

    def row(name, key):
        return [name] + [t.get(key, 0) for t in teams] + [totals.get(key, 0)]

    rows = [
        row("GAMES", "played"),
        row("WIN", "won"),
        row("DRAW", "drawn"),
        row("LOSE", "lost"),
    ]
    return headers, rows


def pie_slices(period):
    pie = period.get("pie") or {}
    labels = pie.get("labels") or ["Win", "Draw", "Lose"]
    values = pie.get("values") or [0, 0, 0]
    percentages = pie.get("percentages") or [0, 0, 0]
    hexes = [WIN_HEX, DRAW_HEX, LOSE_HEX]

    return [
        {"label": l, "value": v, "pct": p, "hex": h}
        for l, v, p, h in zip(labels, values, percentages, hexes)
    ]


def period_caption(period):
    return f"{period.get('start_date', '')} - {period.get('end_date', '')}"


# ------------------------------------------------------- progress analysis
PROGRESS_HEADERS = [
    "Period", "P", "Pts/G", "GF/G", "GA/G", "GD/G", "Win %",
    "Pts % won", "Pts % expected", "Clean sheets %", "Rank",
]


def _progress_row(p, label):
    teams_in_period = p.get("teams_in_period") or 0
    rank = (
        f"{p.get('rank_in_period')}/{teams_in_period}"
        if teams_in_period > 1 else "-"
    )
    return [
        label,
        fmt(p.get("played")),
        fmt(p.get("points_per_game")),
        fmt(p.get("goals_for_per_game")),
        fmt(p.get("goals_against_per_game")),
        fmt(p.get("goal_difference_per_game")),
        fmt(p.get("win_percentage"), "%"),
        fmt(p.get("points_percentage"), "%"),
        fmt(p.get("expected_points_percentage"), "%"),
        fmt(p.get("clean_sheet_percentage"), "%"),
        rank,
    ]


def progress_table(team):
    """
    Returns (headers, rows, flags). flags[i] is 'low' for a low-sample
    period, 'total' for the season-to-date row, otherwise ''.
    """
    rows, flags = [], []

    for p in team.get("periods") or []:
        low = p.get("low_sample")
        label = p.get("period_name", "-") + (" (low sample)" if low else "")
        rows.append(_progress_row(p, label))
        flags.append("low" if low else "")

    cumulative = team.get("cumulative")
    if cumulative:
        rows.append(_progress_row(cumulative, "Season to date"))
        flags.append("total")

    return PROGRESS_HEADERS, rows, flags


TREND_HEADERS = ["Comparison", "Metric", "Previous", "Current", "Change", "Status"]


def trend_table(team):
    """Returns (headers, rows, row_hex_colours)."""
    rows, hexes = [], []

    for comp in team.get("comparisons") or []:
        title = f"{comp.get('period_name')} vs {comp.get('previous_period_name')}"
        if not comp.get("reliable", True):
            title += " (low confidence)"

        for c in comp.get("metrics") or []:
            change = c.get("change")
            rows.append([
                title,
                c.get("label", "-"),
                fmt(c.get("previous")),
                fmt(c.get("current")),
                f"{change:+g}" if isinstance(change, (int, float)) else "-",
                str(c.get("status", "")).title(),
            ])
            # A comparison involving a low-sample period is not a reliable
            # trend, so it is shown in grey instead of red / green.
            hexes.append(
                STATUS_HEX.get(c.get("status"), "FFFFFF")
                if comp.get("reliable", True) else STATUS_HEX["STABLE"]
            )

    return TREND_HEADERS, rows, hexes


FINDINGS_HEADERS = ["Type", "Finding"]


def findings_table(team):
    """Returns (headers, rows, row_hex_colours)."""
    rows, hexes = [], []

    for f in team.get("findings") or []:
        rows.append([f.get("category", "-"), f.get("message", "")])
        hexes.append(SEVERITY_HEX.get(f.get("severity"), "FFFFFF"))

    return FINDINGS_HEADERS, rows, hexes


MOVERS_HEADERS = ["Group", "Team", "Period", "Previous Pts/G", "Current Pts/G", "Change"]


def league_movers_table(report):
    """Returns (headers, rows, row_hex_colours)."""
    league = deep_analysis(report).get("league") or {}
    rows, hexes = [], []

    for group, key, hex_colour in (
        ("Most improved", "most_improved", STATUS_HEX["IMPROVING"]),
        ("Biggest decline", "biggest_decline", STATUS_HEX["DECLINING"]),
    ):
        for m in league.get(key) or []:
            change = m.get("change")
            rows.append([
                group,
                m.get("team_name", "-"),
                m.get("period_name", "-"),
                fmt(m.get("previous")),
                fmt(m.get("current")),
                f"{change:+.2f}" if isinstance(change, (int, float)) else "-",
            ])
            hexes.append(hex_colour)

    return MOVERS_HEADERS, rows, hexes


# ------------------------------------------------------------- trend charts
def chart_specs(chart):
    """
    Chart definitions for one team (from report['team_charts']).

    Returns (specs, has_low_sample). Each spec:
        {key, title, kind: 'line'|'bar', labels, series: [(name, values, hex)],
         y_max}
    Charts with no data at all are skipped. Periods with too few matches are
    marked with a trailing '*' in the category label.
    """
    low = chart.get("low_sample") or []
    labels = [
        f"{label} *" if index < len(low) and low[index] else label
        for index, label in enumerate(chart.get("labels") or [])
    ]

    candidates = [
        {
            "key": "points_per_game",
            "title": "Points per Game",
            "kind": "line",
            "series": [("Points per game", chart.get("points_per_game") or [], LINE_HEX)],
            "y_max": 3,
        },
        {
            "key": "goals_per_game",
            "title": "Goals Scored vs Conceded per Game",
            "kind": "bar",
            "series": [
                ("Goals scored per game", chart.get("goals_for_per_game") or [], WIN_HEX),
                ("Goals conceded per game", chart.get("goals_against_per_game") or [], LOSE_HEX),
            ],
            "y_max": None,
        },
        {
            "key": "shooting_accuracy",
            "title": "Shooting Accuracy (%)",
            "kind": "line",
            "series": [("Shooting accuracy (%)", chart.get("shooting_accuracy") or [], LINE_HEX)],
            "y_max": None,
        },
        {
            "key": "pass_accuracy",
            "title": "Passing Accuracy (%)",
            "kind": "line",
            "series": [("Passing accuracy (%)", chart.get("pass_accuracy") or [], LINE_HEX)],
            "y_max": None,
        },
    ]

    specs = []
    for spec in candidates:
        has_data = any(
            value for _, values, _ in spec["series"] for value in values if value
        )
        if has_data:
            spec["labels"] = labels
            specs.append(spec)

    return specs, any(low)


# ------------------------------------------------------------ league tables
LEAGUE_HEADERS = ["Pos", "+/-", "Team", "P", "W", "D", "L", "GF", "GA", "GD", "Pts"]
LEAGUE_SELECTED_HEX = "FFE699"   # team(s) analysed in this report
LEAGUE_OURS_HEX = "FFF2CC"       # other academy teams in the same table

LEAGUE_NOTE = (
    "Standings are built from every finished match recorded for the "
    "competition from its start up to the period end date. Ranked by points, "
    "goal difference, then goals scored. +/- is the change in position since "
    "the end of the previous period. Highlighted rows are Azam teams "
    "(darker = team selected for this analysis)."
)


def league_periods(report):
    return report.get("league_tables") or []


def league_position_change(change):
    if change is None:
        return "-"
    if change == 0:
        return "="
    return f"+{change}" if change > 0 else str(change)


def league_table_rows(table):
    """Returns (headers, rows, row_hex_colours, bold_row_numbers)."""
    rows, hexes, bold = [], [], []

    for index, r in enumerate(table.get("rows") or [], start=1):
        rows.append([
            r.get("position"),
            league_position_change(r.get("position_change")),
            r.get("team_name"),
            r.get("played"), r.get("won"), r.get("drawn"), r.get("lost"),
            r.get("goals_for"), r.get("goals_against"),
            r.get("goal_difference"), r.get("points"),
        ])

        if r.get("is_selected"):
            hexes.append(LEAGUE_SELECTED_HEX)
            bold.append(index)
        elif r.get("is_ours"):
            hexes.append(LEAGUE_OURS_HEX)
        else:
            hexes.append(None)

    return LEAGUE_HEADERS, rows, hexes, bold


def league_table_caption(table):
    kind = f" ({table.get('competition_type')})" if table.get("competition_type") else ""
    return (
        f"{table.get('title', '-')}{kind}  |  "
        f"{table.get('matches_counted', 0)} matches counted, "
        f"last recorded {table.get('last_match_date', '-')}"
    )
