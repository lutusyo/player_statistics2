
from io import BytesIO
from copy import copy
import re

from django.http import HttpResponse
from django.core.files.storage import default_storage

from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, PieChart, Reference
from openpyxl.chart.label import DataLabelList
from openpyxl.chart.series import DataPoint
from openpyxl.drawing.image import Image as ExcelImage
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.utils.cell import range_boundaries, coordinate_to_tuple

from PIL import Image as PILImage

from .export_helpers import (
    BLUE_HEX,
    DRAW_HEX,
    LOSE_HEX,
    LOW_SAMPLE_HEX,
    NAVY_HEX,
    ROW_LABEL_HEX,
    SEVERITY_HEX,
    STATUS_HEX,
    TOTAL_ROW_HEX,
    WIN_HEX,
    chart_specs,
    deep_analysis,
    deep_teams,
    games_summary_periods,
    games_summary_table,
    LEAGUE_NOTE,
    league_periods,
    league_position_change,
    LEAGUE_OURS_HEX,
    LEAGUE_SELECTED_HEX,
    get_squad_photo_bytes,
    get_team_label,
    min_sample,
    period_caption,
)


HEADER_FILL = PatternFill("solid", fgColor=NAVY_HEX)
SUBHEADER_FILL = PatternFill("solid", fgColor="D9EAF7")
WHITE_FONT = Font(color="FFFFFF", bold=True)
TITLE_FONT = Font(size=16, bold=True, color=NAVY_HEX)
BOLD_FONT = Font(bold=True)
MUTED_FONT = Font(italic=True, color="666666")

THIN_BORDER = Border(
    bottom=Side(style="thin", color="D9E1F2")
)

GRID_BORDER = Border(
    left=Side(style="thin", color="9AA5B1"),
    right=Side(style="thin", color="9AA5B1"),
    top=Side(style="thin", color="9AA5B1"),
    bottom=Side(style="thin", color="9AA5B1"),
)

RESULT_HEX = {
    "success": "C6EFCE",
    "danger": "FFC7CE",
    "warning": "FFEB9C",
}


# -------------------------------------------------------------
# LOGO
# -------------------------------------------------------------

def get_team_logo_bytes(report):
    logo_path = report.get("team_logo_path")

    if not logo_path or not default_storage.exists(logo_path):
        return None

    with default_storage.open(logo_path, "rb") as logo_file:
        raw_bytes = logo_file.read()

    with PILImage.open(BytesIO(raw_bytes)) as image:
        output = BytesIO()
        image.convert("RGBA").save(output, format="PNG")

    return output.getvalue()


def shift_chart_references(chart, rows_to_add=3):
    """Adjust chart data references after inserting worksheet rows."""

    for series in chart.series:
        for attribute in ("val", "cat", "xVal", "yVal", "bubbleSize"):
            data = getattr(series, attribute, None)

            if data is None:
                continue

            for reference_type in ("numRef", "strRef"):
                reference = getattr(data, reference_type, None)

                if reference and reference.f:
                    reference.f = re.sub(
                        r"(\$?[A-Z]{1,3}\$?)(\d+)",
                        lambda match: (
                            match.group(1)
                            + str(int(match.group(2)) + rows_to_add)
                        ),
                        reference.f,
                    )


def add_logo_and_repeat_rows(wb, logo_bytes):
    """
    Add the Azam FC logo to every worksheet.

    The first three rows are reserved for the logo.
    Rows 1–4 repeat on every printed page.
    """

    if not logo_bytes:
        return

    for ws in wb.worksheets:

        # Preserve merged cells.
        merged_ranges = list(ws.merged_cells.ranges)

        for merged_range in merged_ranges:
            ws.unmerge_cells(str(merged_range))

        # Preserve row dimensions.
        old_dimensions = {
            index: copy(dimension)
            for index, dimension in ws.row_dimensions.items()
        }

        for index in list(ws.row_dimensions):
            del ws.row_dimensions[index]

        # Move existing images down three rows.
        for image in ws._images:
            anchor = image.anchor

            if isinstance(anchor, str):
                row, col = coordinate_to_tuple(anchor)
                image.anchor = (
                    f"{get_column_letter(col)}{row + 3}"
                )

            elif hasattr(anchor, "_from"):
                anchor._from.row += 3

                if hasattr(anchor, "to"):
                    anchor.to.row += 3

        # Move existing charts down three rows.
        for chart in ws._charts:
            anchor = chart.anchor

            if hasattr(anchor, "_from"):
                anchor._from.row += 3

                if hasattr(anchor, "to"):
                    anchor.to.row += 3

            shift_chart_references(chart, 3)

        # Insert the reserved logo rows.
        ws.insert_rows(1, 3)

        # Restore row dimensions at their new positions.
        for old_index, dimension in old_dimensions.items():
            new_index = old_index + 3
            dimension.index = new_index
            ws.row_dimensions[new_index] = dimension

        # Restore merged cells three rows lower.
        for merged_range in merged_ranges:
            min_col, min_row, max_col, max_row = range_boundaries(
                str(merged_range)
            )

            ws.merge_cells(
                start_row=min_row + 3,
                start_column=min_col,
                end_row=max_row + 3,
                end_column=max_col,
            )

        # Move freeze panes down.
        if ws.freeze_panes:
            freeze_coordinate = (
                ws.freeze_panes.coordinate
                if hasattr(ws.freeze_panes, "coordinate")
                else ws.freeze_panes
            )

            freeze_row, freeze_col = coordinate_to_tuple(
                freeze_coordinate
            )

            ws.freeze_panes = (
                f"{get_column_letter(freeze_col)}{freeze_row + 3}"
            )

        # Move autofilter range down.
        if ws.auto_filter.ref:
            ws.auto_filter.ref = re.sub(
                r"(\$?[A-Z]{1,3}\$?)(\d+)",
                lambda match: (
                    match.group(1)
                    + str(int(match.group(2)) + 3)
                ),
                ws.auto_filter.ref,
            )

        # Add the Azam FC logo.
        logo = ExcelImage(BytesIO(logo_bytes))

        with PILImage.open(BytesIO(logo_bytes)) as image:
            ratio = min(
                110 / image.width,
                48 / image.height,
            )

            logo.width = int(image.width * ratio)
            logo.height = int(image.height * ratio)

        ws.add_image(logo, "A1")

        # Reserve space for the logo.
        ws.row_dimensions[1].height = 18
        ws.row_dimensions[2].height = 18
        ws.row_dimensions[3].height = 18

        # Repeat logo area and first content row on printed pages.
        ws.print_title_rows = "1:4"

        ws.page_margins.top = 0.85


# -------------------------------------------------------------
# GENERIC SHEETS
# -------------------------------------------------------------

def fill(hex_value):
    return PatternFill("solid", fgColor=hex_value)


def style_sheet(ws):
    ws.freeze_panes = "A2"
    ws.sheet_view.showGridLines = False

    for cell in ws[1]:
        cell.fill = HEADER_FILL
        cell.font = WHITE_FONT
        cell.alignment = Alignment(
            horizontal="center",
            vertical="center",
            wrap_text=True,
        )

    ws.row_dimensions[1].height = 30

    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.border = THIN_BORDER
            cell.alignment = Alignment(vertical="center")

    for column_cells in ws.columns:
        column_letter = get_column_letter(
            column_cells[0].column
        )

        max_length = max(
            (
                len(str(cell.value or ""))
                for cell in column_cells
            ),
            default=0,
        )

        ws.column_dimensions[column_letter].width = min(
            max(max_length + 3, 14),
            35,
        )

    if ws.max_row > 1:
        ws.auto_filter.ref = ws.dimensions


def apply_row_fills(ws, hex_list, start_row=2):
    """Colour whole rows."""

    for offset, hex_value in enumerate(hex_list):
        if not hex_value:
            continue

        for cell in ws[start_row + offset]:
            cell.fill = fill(hex_value)


def add_table_sheet(wb, title, headers, rows, row_fills=None):
    ws = wb.create_sheet(title)
    ws.append(headers)

    for row in rows:
        ws.append(row)

    style_sheet(ws)

    if row_fills:
        apply_row_fills(ws, row_fills)

    return ws


# -------------------------------------------------------------
# SUMMARY
# -------------------------------------------------------------

def add_summary_sheet(wb, run, report):
    summary = wb.active
    summary.title = "Summary"
    summary.sheet_view.showGridLines = False

    analysis = report.get("analysis", {})
    periods = report.get("periods", [])
    teams = report.get("teams", [])

    # Report title.
    summary.merge_cells("C1:F1")

    summary["C1"] = "FOOTBALL PERFORMANCE ANALYSIS"
    summary["C1"].font = TITLE_FONT
    summary["C1"].alignment = Alignment(
        vertical="center",
        horizontal="left",
    )

    summary.row_dimensions[1].height = 55

    # Summary information.
    summary_data = [
        ("Analysis", analysis.get("name", run.analysis.name)),
        ("Analysis Type", analysis.get("analysis_type", "")),
        (
            "Generated",
            run.generated_at.strftime("%d %B %Y, %H:%M")
            if run.generated_at else "",
        ),
        (
            "Generated By",
            str(run.generated_by) if run.generated_by else "",
        ),
        ("Number of Teams", len(teams)),
        ("Number of Periods", len(periods)),
    ]

    for row, (label, value) in enumerate(summary_data, start=4):
        summary.cell(row, 1, label)
        summary.cell(row, 2, value)

        summary.cell(row, 1).font = BOLD_FONT
        summary.cell(row, 1).fill = SUBHEADER_FILL

    summary.column_dimensions["A"].width = 24
    summary.column_dimensions["B"].width = 40

    # Squad photo.
    photo_bytes = get_squad_photo_bytes(report)

    if photo_bytes:
        squad_image = ExcelImage(BytesIO(photo_bytes))

        with PILImage.open(BytesIO(photo_bytes)) as image:
            ratio = min(
                450 / image.width,
                270 / image.height,
            )

            squad_image.width = int(image.width * ratio)
            squad_image.height = int(image.height * ratio)

        summary.add_image(squad_image, "F3")


# -------------------------------------------------------------
# GAMES SUMMARY
# -------------------------------------------------------------

def add_games_summary_sheet(wb, report):
    ws = wb.create_sheet("Games Summary")
    ws.sheet_view.showGridLines = False

    ws["A1"] = "GAMES SUMMARY"
    ws["A1"].font = TITLE_FONT
    ws.row_dimensions[1].height = 28

    periods = games_summary_periods(report)

    if not periods:
        ws["A3"] = (
            "No games summary in this report. "
            "Generate the analysis again to include it."
        )
        ws["A3"].font = MUTED_FONT
        ws.column_dimensions["A"].width = 24
        return

    max_columns = 1
    row = 3

    for period in periods:
        headers, rows = games_summary_table(period)
        column_count = len(headers)
        max_columns = max(max_columns, column_count)

        ws.cell(row, 1, period.get("period_name")).font = Font(
            bold=True,
            size=12,
            color=NAVY_HEX,
        )

        ws.cell(row + 1, 1, period_caption(period)).font = MUTED_FONT

        header_row = row + 2

        for col, header in enumerate(headers, start=1):
            cell = ws.cell(header_row, col, header)
            cell.fill = fill(BLUE_HEX)
            cell.font = WHITE_FONT
            cell.alignment = Alignment(
                horizontal="center",
                vertical="center",
            )
            cell.border = GRID_BORDER

        for offset, values in enumerate(rows, start=1):
            for col, value in enumerate(values, start=1):
                cell = ws.cell(header_row + offset, col, value)

                cell.alignment = Alignment(
                    horizontal="center",
                    vertical="center",
                )

                cell.border = GRID_BORDER
                cell.font = Font(size=12)

                if col == 1:
                    cell.font = Font(
                        bold=True,
                        color=ROW_LABEL_HEX.get(
                            values[0],
                            "212529",
                        ),
                    )

                if col == column_count:
                    cell.font = Font(bold=True, size=12)

            ws.row_dimensions[header_row + offset].height = 22

        # Pie chart: WIN / DRAW / LOSE.
        win_row = header_row + 2
        lose_row = header_row + 4
        total_played = rows[0][-1] if rows else 0

        if total_played:
            pie = PieChart()
            pie.title = "Results (all teams)"

            pie.add_data(
                Reference(
                    ws,
                    min_col=column_count,
                    min_row=win_row,
                    max_row=lose_row,
                ),
                titles_from_data=False,
            )

            pie.set_categories(
                Reference(
                    ws,
                    min_col=1,
                    min_row=win_row,
                    max_row=lose_row,
                )
            )

            for index, hex_value in enumerate(
                (WIN_HEX, DRAW_HEX, LOSE_HEX)
            ):
                point = DataPoint(idx=index)
                point.graphicalProperties.solidFill = hex_value
                pie.series[0].dPt.append(point)

            pie.dataLabels = DataLabelList()
            pie.dataLabels.showPercent = True
            pie.dataLabels.showVal = False
            pie.dataLabels.showCatName = False
            pie.dataLabels.showSerName = False
            pie.dataLabels.showLegendKey = False

            pie.width = 10
            pie.height = 7.5

            ws.add_chart(
                pie,
                f"{get_column_letter(column_count + 2)}{row}",
            )

        row += 17

    ws.column_dimensions["A"].width = 16

    for col in range(2, max_columns + 1):
        ws.column_dimensions[
            get_column_letter(col)
        ].width = 14


# -------------------------------------------------------------
# LEAGUE TABLES
# -------------------------------------------------------------

def add_league_sheet(wb, report):
    headers = [
        "Period", "As At", "Competition", "Type", "Season", "Group",
        "Position", "Change vs Previous Period", "Team", "P", "W", "D",
        "L", "GF", "GA", "GD", "Pts", "Selected Team", "Table Note",
    ]

    rows, fills = [], []

    for period in league_periods(report):
        for table in period.get("tables") or []:
            for row in table.get("rows") or []:
                rows.append([
                    period.get("period_name"),
                    period.get("as_of_date"),
                    table.get("competition_name"),
                    table.get("competition_type"),
                    table.get("season"),
                    table.get("group") or "-",
                    row.get("position"),
                    league_position_change(
                        row.get("position_change")
                    ),
                    row.get("team_name"),
                    row.get("played"),
                    row.get("won"),
                    row.get("drawn"),
                    row.get("lost"),
                    row.get("goals_for"),
                    row.get("goals_against"),
                    row.get("goal_difference"),
                    row.get("points"),
                    "Yes" if row.get("is_selected") else "",
                    table.get("warning") or "",
                ])

                fills.append(
                    LEAGUE_SELECTED_HEX
                    if row.get("is_selected")
                    else LEAGUE_OURS_HEX
                    if row.get("is_ours")
                    else None
                )

    ws = add_table_sheet(
        wb,
        "League Tables",
        headers,
        rows,
        fills,
    )

    if not rows:
        ws["A2"] = (
            "No league standings in this report, or no league "
            "matches found for the selected teams."
        )
        ws["A2"].font = MUTED_FONT

    else:
        note_row = ws.max_row + 2
        ws.cell(note_row, 1, LEAGUE_NOTE).font = MUTED_FONT

    return ws


# -------------------------------------------------------------
# PROGRESS ANALYSIS
# -------------------------------------------------------------

def add_progress_sheets(wb, report):
    teams = deep_teams(report)
    limit = min_sample(report)

    # Per-game table.
    headers = [
        "Team", "Period", "Matches", "Points per Game",
        "Goals For per Game", "Goals Against per Game",
        "Goal Difference per Game", "Win %", "Points % Won",
        "Points % Expected", "Clean Sheets %", "Failed to Score %",
        "Shot Conversion %", "Shooting Accuracy %", "Pass Accuracy %",
        "Rank in Period", "Confidence",
    ]

    rows, fills = [], []

    def row_for(team_label, label, period, confidence):
        teams_in_period = period.get("teams_in_period") or 0

        rank = (
            f"{period.get('rank_in_period')}/{teams_in_period}"
            if teams_in_period > 1
            else "-"
        )

        return [
            team_label,
            label,
            period.get("played"),
            period.get("points_per_game"),
            period.get("goals_for_per_game"),
            period.get("goals_against_per_game"),
            period.get("goal_difference_per_game"),
            period.get("win_percentage"),
            period.get("points_percentage"),
            period.get("expected_points_percentage"),
            period.get("clean_sheet_percentage"),
            period.get("failed_to_score_percentage"),
            period.get("conversion_rate"),
            period.get("shooting_accuracy"),
            period.get("pass_accuracy"),
            rank,
            confidence,
        ]

    for team in teams:
        team_label = get_team_label(team)

        for period in team.get("periods", []):
            low = period.get("low_sample")

            rows.append(
                row_for(
                    team_label,
                    period.get("period_name"),
                    period,
                    (
                        f"Low sample (fewer than {limit} matches)"
                        if low else "OK"
                    ),
                )
            )

            fills.append(
                LOW_SAMPLE_HEX if low else None
            )

        if team.get("cumulative"):
            rows.append(
                row_for(
                    team_label,
                    "Season to date",
                    team["cumulative"],
                    "",
                )
            )

            fills.append(TOTAL_ROW_HEX)

    ws = add_table_sheet(
        wb,
        "Progress Analysis",
        headers,
        rows,
        fills,
    )

    if not rows:
        ws["A2"] = (
            "No progress analysis in this report. "
            "Generate the analysis again to include it."
        )
        ws["A2"].font = MUTED_FONT

    # Change vs previous period.
    trend_headers = [
        "Team", "Comparison", "Reliability", "Metric",
        "Previous", "Current", "Change", "Status",
    ]

    trend_rows, trend_fills = [], []

    for team in teams:
        team_label = get_team_label(team)

        for comparison in team.get("comparisons", []):
            reliable = comparison.get("reliable", True)

            title = (
                f"{comparison.get('period_name')} vs "
                f"{comparison.get('previous_period_name')}"
            )

            for metric in comparison.get("metrics", []):
                trend_rows.append([
                    team_label,
                    title,
                    "OK" if reliable else "Low confidence",
                    metric.get("label"),
                    metric.get("previous"),
                    metric.get("current"),
                    metric.get("change"),
                    str(metric.get("status", "")).title(),
                ])

                trend_fills.append(
                    STATUS_HEX.get(metric.get("status"))
                    if reliable
                    else STATUS_HEX["STABLE"]
                )

    add_table_sheet(
        wb,
        "Change vs Previous",
        trend_headers,
        trend_rows,
        trend_fills,
    )

    # Findings.
    finding_rows, finding_fills = [], []

    for team in teams:
        team_label = get_team_label(team)

        for finding in team.get("findings", []):
            finding_rows.append([
                team_label,
                finding.get("category"),
                str(finding.get("severity", "")).title(),
                finding.get("message"),
            ])

            finding_fills.append(
                SEVERITY_HEX.get(finding.get("severity"))
            )

    ws = add_table_sheet(
        wb,
        "Findings",
        ["Team", "Type", "Severity", "Finding"],
        finding_rows,
        finding_fills,
    )

    ws.column_dimensions["D"].width = 110

    for row in ws.iter_rows(min_row=2):
        row[3].alignment = Alignment(
            wrap_text=True,
            vertical="center",
        )

    # Most improved / biggest decline.
    league = deep_analysis(report).get("league") or {}

    mover_rows, mover_fills = [], []

    for group, key, hex_value in (
        (
            "Most improved",
            "most_improved",
            STATUS_HEX["IMPROVING"],
        ),
        (
            "Biggest decline",
            "biggest_decline",
            STATUS_HEX["DECLINING"],
        ),
    ):
        for mover in league.get(key, []):
            mover_rows.append([
                group,
                mover.get("team_name"),
                mover.get("period_name"),
                mover.get("previous"),
                mover.get("current"),
                mover.get("change"),
            ])

            mover_fills.append(hex_value)

    add_table_sheet(
        wb,
        "Most Improved & Decline",
        [
            "Group",
            "Team",
            "Period",
            "Previous Points per Game",
            "Current Points per Game",
            "Change",
        ],
        mover_rows,
        mover_fills,
    )


# -------------------------------------------------------------
# TREND CHARTS
# -------------------------------------------------------------

def add_trend_chart_sheet(wb, report):
    ws = wb.create_sheet("Trend Charts")
    ws.sheet_view.showGridLines = False

    ws["A1"] = "PERFORMANCE TRENDS (PER GAME)"
    ws["A1"].font = TITLE_FONT

    ws["A2"] = (
        "Per-game values keep periods with different numbers of "
        f"matches comparable. * = fewer than {min_sample(report)} "
        "matches (low confidence)."
    )

    ws["A2"].font = MUTED_FONT
    ws.column_dimensions["A"].width = 30

    for col in range(2, 12):
        ws.column_dimensions[
            get_column_letter(col)
        ].width = 18

    row = 4
    drawn_any = False

    for chart in report.get("team_charts", []):
        specs, _ = chart_specs(chart)

        if not specs:
            continue

        drawn_any = True

        ws.cell(row, 1, get_team_label(chart)).font = Font(
            bold=True,
            size=12,
            color=NAVY_HEX,
        )

        row += 1

        # Data block used by charts.
        header_row = row
        ws.cell(header_row, 1, "Period")

        col = 2
        col_map = {}

        for spec in specs:
            first = col

            for name, _, _ in spec["series"]:
                ws.cell(header_row, col, name)
                col += 1

            col_map[spec["key"]] = (first, col - 1)

        for column in range(1, col):
            cell = ws.cell(header_row, column)
            cell.fill = HEADER_FILL
            cell.font = WHITE_FONT
            cell.alignment = Alignment(
                horizontal="center",
                vertical="center",
                wrap_text=True,
            )

        ws.row_dimensions[header_row].height = 32

        labels = specs[0]["labels"]

        for index, label in enumerate(labels):
            ws.cell(header_row + 1 + index, 1, label)

            current_col = 2

            for spec in specs:
                for _, values, _ in spec["series"]:
                    value = (
                        values[index]
                        if index < len(values)
                        else None
                    )

                    ws.cell(
                        header_row + 1 + index,
                        current_col,
                        value,
                    )

                    current_col += 1

        last_row = header_row + len(labels)
        row = last_row + 2

        # Charts: two per row.
        for index, spec in enumerate(specs):
            first_col, last_col = col_map[spec["key"]]
            is_bar = spec["kind"] == "bar"

            chart_obj = (
                BarChart()
                if is_bar
                else LineChart()
            )

            chart_obj.title = spec["title"]

            chart_obj.add_data(
                Reference(
                    ws,
                    min_col=first_col,
                    max_col=last_col,
                    min_row=header_row,
                    max_row=last_row,
                ),
                titles_from_data=True,
            )

            chart_obj.set_categories(
                Reference(
                    ws,
                    min_col=1,
                    min_row=header_row + 1,
                    max_row=last_row,
                )
            )

            chart_obj.x_axis.delete = False
            chart_obj.y_axis.delete = False
            chart_obj.y_axis.scaling.min = 0

            if spec.get("y_max"):
                chart_obj.y_axis.scaling.max = spec["y_max"]

            chart_obj.dataLabels = DataLabelList()
            chart_obj.dataLabels.showVal = True
            chart_obj.dataLabels.showSerName = False
            chart_obj.dataLabels.showCatName = False
            chart_obj.dataLabels.showLegendKey = False

            for series, (_, _, hex_value) in zip(
                chart_obj.series,
                spec["series"],
            ):
                if is_bar:
                    series.graphicalProperties.solidFill = hex_value

                else:
                    series.graphicalProperties.line.solidFill = hex_value
                    series.graphicalProperties.line.width = 28000
                    series.marker.symbol = "circle"
                    series.marker.size = 7
                    series.marker.graphicalProperties.solidFill = hex_value
                    series.smooth = False

            if is_bar:
                chart_obj.type = "col"
                chart_obj.grouping = "clustered"

            else:
                chart_obj.legend = None
                chart_obj.dispBlanksAs = "gap"

            chart_obj.width = 13
            chart_obj.height = 7.5

            anchor_col = (
                "A" if index % 2 == 0 else "F"
            )

            anchor_row = row + (index // 2) * 16

            ws.add_chart(
                chart_obj,
                f"{anchor_col}{anchor_row}",
            )

        row += ((len(specs) + 1) // 2) * 16 + 2

    if not drawn_any:
        ws["A4"] = "No chart data available."
        ws["A4"].font = MUTED_FONT


# -------------------------------------------------------------
# MAIN EXCEL EXPORT
# -------------------------------------------------------------

def export_analysis_excel(run):
    report = run.results_snapshot or {}

    results = report.get("results", [])
    insights = report.get("insights", [])
    player_analysis = report.get("player_analysis", [])
    technical_analysis = report.get("technical_analysis", [])

    wb = Workbook()

    # 1. SUMMARY
    add_summary_sheet(wb, run, report)

    # 2. GAMES SUMMARY
    add_games_summary_sheet(wb, report)

    # 3. LEAGUE TABLES
    add_league_sheet(wb, report)

    # 4. TEAM PERFORMANCE
    performance_headers = [
        "Period", "Start Date", "End Date", "Age Group", "Team",
        "Played", "Won", "Drawn", "Lost", "Goals For", "Goals Against",
        "Goal Difference", "Points", "Win %", "Players Used",
        "Appearances", "Starting Appearances", "Substitute Appearances",
        "Unused Substitutes", "Total Player Minutes",
        "Average Minutes per Appearance", "Shots", "Shots on Target",
        "Shooting Accuracy %", "Passes Attempted", "Passes Completed",
        "Passing Accuracy %",
    ]

    performance_rows = [
        [
            item.get("period_name"),
            item.get("start_date"),
            item.get("end_date"),
            item.get("age_group"),
            get_team_label(item),
            item.get("played", 0),
            item.get("won", 0),
            item.get("drawn", 0),
            item.get("lost", 0),
            item.get("goals_for", 0),
            item.get("goals_against", 0),
            item.get("goal_difference", 0),
            item.get("points", 0),
            item.get("win_percentage", 0),
            item.get("players_used", 0),
            item.get("player_appearances", 0),
            item.get("starting_appearances", 0),
            item.get("substitute_appearances", 0),
            item.get("unused_substitutes", 0),
            item.get("total_player_minutes", 0),
            item.get("average_minutes_per_appearance", 0),
            item.get("shots", 0),
            item.get("shots_on_target", 0),
            item.get("shooting_accuracy", 0),
            item.get("passes_attempted", 0),
            item.get("passes_completed", 0),
            item.get("pass_accuracy", 0),
        ]
        for item in results
    ]

    add_table_sheet(
        wb,
        "Team Performance",
        performance_headers,
        performance_rows,
    )

    # 5. MATCH RESULTS
    match_rows, match_fills = [], []

    for item in results:
        for match in item.get("match_results", []):
            match_rows.append([
                item.get("period_name"),
                match.get("date", ""),
                item.get("age_group", ""),
                get_team_label(item),
                match.get("home_team", ""),
                (
                    f'{match.get("home_score", 0)} - '
                    f'{match.get("away_score", 0)}'
                ),
                match.get("result", ""),
                match.get("away_team", ""),
            ])

            match_fills.append(
                RESULT_HEX.get(match.get("result_color"))
            )

    add_table_sheet(
        wb,
        "Match Results",
        [
            "Period", "Date", "Age Group", "Team",
            "Home Team", "Score", "Result", "Away Team",
        ],
        match_rows,
        match_fills,
    )

    # 6. PROGRESS ANALYSIS
    add_progress_sheets(wb, report)

    # 7. TREND CHARTS
    add_trend_chart_sheet(wb, report)

    # 8. PLAYER MINUTES
    player_rows = [
        [
            item.get("period_name"),
            item.get("age_group"),
            get_team_label(item),
            player.get("player_name"),
            player.get("appearances", 0),
            player.get("minutes", 0),
        ]
        for item in results
        for player in item.get("player_details", [])
    ]

    add_table_sheet(
        wb,
        "Player Minutes",
        [
            "Period", "Age Group", "Team", "Player",
            "Appearances", "Total Minutes",
        ],
        player_rows,
    )

    # 9. PLAYER PERFORMANCE
    player_performance_rows = [
        [
            period.get("period_name"),
            team.get("team_name"),
            player.get("player_name"),
            player.get("appearances", 0),
            player.get("starts", 0),
            player.get("substitute_appearances", 0),
            player.get("minutes", 0),
            player.get("average_minutes_per_appearance", 0),
            player.get("goals", 0),
            player.get("assists", 0),
            player.get("pre_assists", 0),
            player.get("goal_contributions", 0),
            player.get("shots", 0),
            player.get("shots_on_target", 0),
            player.get("goals_per_appearance", 0),
        ]
        for period in player_analysis
        for team in period.get("teams", [])
        for player in team.get("players", [])
    ]

    add_table_sheet(
        wb,
        "Player Performance",
        [
            "Period", "Team", "Player", "Appearances", "Starts",
            "Substitute Appearances", "Total Minutes", "Average Minutes",
            "Goals", "Assists", "Pre-assists", "Goal Contributions",
            "Shots", "Shots on Target", "Goals per Appearance",
        ],
        player_performance_rows,
    )

    # 10. TECHNICAL ANALYSIS
    shooting_rows = []
    breakdown_rows = []
    goalkeeper_rows = []
    discipline_rows = []

    for period in technical_analysis:
        period_name = period.get("period_name")

        for team in period.get("teams", []):
            shooting = team.get("shooting", {})
            goalkeeping = team.get("goalkeeping", {})
            discipline = team.get("discipline", {})
            team_name = get_team_label(team)

            shooting_rows.append([
                period_name,
                team_name,
                team.get("matches_played", 0),
                shooting.get("shots", 0),
                shooting.get("shots_on_target", 0),
                shooting.get("goals", 0),
                shooting.get("saved", 0),
                shooting.get("blocked", 0),
                shooting.get("off_target", 0),
                shooting.get("player_errors", 0),
                shooting.get("shooting_accuracy", 0),
                shooting.get("conversion_rate", 0),
            ])

            for category, items in [
                ("Outcome", shooting.get("outcomes", [])),
                ("Delivery Type", shooting.get("delivery_types", [])),
                ("Body Part", shooting.get("body_parts", [])),
                ("Shot Location", shooting.get("locations", [])),
            ]:
                for entry in items:
                    breakdown_rows.append([
                        period_name,
                        team_name,
                        category,
                        entry.get("name"),
                        entry.get("count", 0),
                    ])

            for goalkeeper in goalkeeping.get("goalkeepers", []):
                goalkeeper_rows.append([
                    period_name,
                    team_name,
                    goalkeeper.get("player_name"),
                    goalkeeper.get("matches_played", 0),
                    goalkeeper.get("starts", 0),
                    goalkeeper.get("substitute_appearances", 0),
                    goalkeeper.get("minutes", 0),
                    goalkeeper.get("average_minutes", 0),
                    goalkeeper.get("clean_sheets", 0),
                    goalkeeper.get("clean_sheet_percentage", 0),
                    goalkeeper.get("team_goals_conceded", 0),
                    goalkeeper.get("missing_entry_time", 0),
                    goalkeeper.get("invalid_time_intervals", 0),
                ])

            discipline_rows.append([
                period_name,
                team_name,
                team.get("matches_played", 0),
                discipline.get("fouls_committed", 0),
                discipline.get("fouls_won", 0),
                discipline.get("no_card_fouls", 0),
                discipline.get("yellow_cards", 0),
                discipline.get("red_cards", 0),
                discipline.get("total_cards", 0),
            ])

    add_table_sheet(
        wb,
        "Shooting Analysis",
        [
            "Period", "Team", "Matches Played", "Shots",
            "Shots on Target", "Goals", "Saved", "Blocked",
            "Off Target", "Player Errors", "Shooting Accuracy %",
            "Conversion Rate %",
        ],
        shooting_rows,
    )

    add_table_sheet(
        wb,
        "Shot Breakdowns",
        [
            "Period", "Team", "Breakdown Type", "Category", "Count",
        ],
        breakdown_rows,
    )

    add_table_sheet(
        wb,
        "Goalkeeper Analysis",
        [
            "Period", "Team", "Goalkeeper", "Appearances", "Starts",
            "Substitute Appearances", "Minutes", "Average Minutes",
            "Clean Sheets", "Clean Sheet %",
            "Team Goals Conceded While Appeared",
            "Missing Entry Time", "Invalid Time Intervals",
        ],
        goalkeeper_rows,
    )

    add_table_sheet(
        wb,
        "Discipline Analysis",
        [
            "Period", "Team", "Matches Played", "Fouls Committed",
            "Fouls Won", "No Card Fouls", "Yellow Cards",
            "Red Cards", "Total Cards",
        ],
        discipline_rows,
    )

    # 11. PERFORMANCE INSIGHTS
    insight_rows = [
        [
            item.get("period_name"),
            get_team_label(item),
            insight.get("category"),
            insight.get("metric"),
            insight.get("status"),
            insight.get("message"),
        ]
        for item in insights
        for insight in item.get("insights", [])
    ]

    add_table_sheet(
        wb,
        "Performance Insights",
        [
            "Period", "Team", "Category", "Metric",
            "Status", "Observation",
        ],
        insight_rows,
    )

    # -------------------------------------------------
    # ADD LOGO TO ALL WORKSHEETS
    # -------------------------------------------------
    logo_bytes = get_team_logo_bytes(report)

    if logo_bytes:
        add_logo_and_repeat_rows(wb, logo_bytes)

    # -------------------------------------------------
    # PAGE SETUP
    # -------------------------------------------------
    for ws in wb.worksheets:
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0
        ws.page_setup.orientation = "landscape"

        ws.page_margins.left = 0.25
        ws.page_margins.right = 0.25

    # Save workbook.
    output = BytesIO()
    wb.save(output)
    output.seek(0)

    response = HttpResponse(
        output.getvalue(),
        content_type=(
            "application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet"
        ),
    )

    response["Content-Disposition"] = (
        f'attachment; filename="performance_analysis_{run.id}.xlsx"'
    )

    return response
