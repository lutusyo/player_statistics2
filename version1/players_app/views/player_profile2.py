from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render
from django.template.loader import render_to_string

from ..models import Player
from ..services import profile_context

TEMPLATE = 'players_app/player_profile.html'


def player_profile(request, pk):
    player = get_object_or_404(Player, pk=pk)
    return render(request, TEMPLATE, profile_context(player))


def player_profile_pdf(request, pk):
    from playwright.sync_api import sync_playwright          # imported here so the site starts without it

    player = get_object_or_404(Player, pk=pk)
    html = render_to_string(TEMPLATE, profile_context(player, pdf=True), request=request)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.set_content(html, wait_until='networkidle')
        pdf = page.pdf(format='A4', print_background=True, prefer_css_page_size=True)
        browser.close()

    resp = HttpResponse(pdf, content_type='application/pdf')
    resp['Content-Disposition'] = f'attachment; filename="{player.full_name.replace(" ", "-")}-Profile.pdf"'
    return resp