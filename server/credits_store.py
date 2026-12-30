"""
The people shown on /credits, edited in the admin panel (Credits section).

They live in data/credits.json. Until the first edit that file doesn't exist and DEFAULT_PEOPLE is shown.
Descriptions support a little Markdown: **bold**, `code` and [text](https://link).
"""
from __future__ import annotations

import copy
import json
import os
import threading
from contextlib import contextmanager

CREDITS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "credits.json")

# "featured" is the big card at the top; it can be edited, but not deleted or moved
DEFAULT_PEOPLE: list[dict] = [
    {
        "id": "hotment", "name": "Hotment", "role": "Primary Developer", "github": "Hotment", "color": "blue", "featured": True,
        "links": [{"label": "Discord Server", "url": "/discord"}],
        "items": [
            {"title": "Full Architecture & Infrastructure", "text": "Designed and implemented the complete RBWR Utility web platform, backend server APIs, and database sync."},
            {"title": "Physics & Power Solvers", "text": "Authored mathematical models for thermal calculation, APRM setpoint determination, and steam flow equations."},
            {"title": "RBWR APRM Calculator Desktop App", "text": "Developed the cross-platform borderless desktop overlay client with real-time HUD and API sync."},
            {"title": "Web Suite & Tools", "text": "Built the Web Calculator, Operator Tablet, Points & Rank Calculator, and Points History Graph & Private Viewer."},
        ],
    },
    {
        "id": "felixq", "name": "felixq", "role": "Key Contributor", "github": "felixqx1", "color": "amber", "featured": False,
        "links": [],
        "items": [
            {"title": "Server Checker Engine", "text": "Created the open-source [RBWR-Server-checker](https://github.com/felixqx1/RBWR-Server-checker) repository, designing the real-time reactor polling and graphing system."},
            {"title": "Desktop Linux Support", "text": "Assisted in testing, debugging, and providing compatibility improvements for the RBWR APRM Calculator desktop app on Linux distributions."},
        ],
    },
    {
        "id": "uranium-q2", "name": "Uranium-q2", "role": "Key Contributor", "github": "Uranium-q2", "color": "purple", "featured": False,
        "links": [],
        "items": [
            {"title": "Discord Bot Admin Suite", "text": "Added Discord bot sections to the web admin panel ([PR #3](https://github.com/Hotment/RBWR-Utility/pull/3)), bridging live bot interaction with web management."},
            {"title": "Community Moderation & AutoMod", "text": "Built moderation features (warnings, timeouts, kicks, and bans) alongside AutoMod message filters and incident tracking."},
            {"title": "Embed Builder & Direct Messages", "text": "Authored the visual Discord Embed Builder with live preview and template storage, plus the live direct messaging console."},
            {"title": "Bot Automation & Error Monitor", "text": "Implemented custom prefix commands, Autorole assignment on join, Welcome & Goodbye messaging, and a web based bot error monitor."},
        ],
    },
    {
        "id": "filipomc", "name": "FilipoMC", "role": "Key Contributor", "github": "FilipoMC", "color": "emerald", "featured": False,
        "links": [],
        "items": [
            {"title": "Nix Flake Packaging", "text": "Packaged the RBWR APRM Calculator desktop app as a Nix flake ([PR #16](https://github.com/Hotment/RBWR-Utility/pull/16)), including Linux desktop integration and runtime dependencies."},
            {"title": "Nix Build Automation", "text": "Automated NuGet dependency lockfile generation through GitHub Actions and disabled self-updating on Nix builds."},
        ],
    },
]

_lock = threading.RLock()


def _read() -> list[dict]:
    if not os.path.exists(CREDITS_FILE):
        return copy.deepcopy(DEFAULT_PEOPLE)
    with open(CREDITS_FILE, "r", encoding="utf-8") as f:
        return json.load(f)["people"]


def load_people() -> list[dict]:
    """For display: an unreadable file shows the defaults instead of breaking the page."""
    with _lock:
        try:
            return _read()
        except (OSError, ValueError, KeyError, TypeError):
            return copy.deepcopy(DEFAULT_PEOPLE)


@contextmanager
def edit_people():
    """Read-modify-write. Raises if the file is unreadable, so an edit never replaces it with the defaults."""
    with _lock:
        people = _read()
        yield people
        os.makedirs(os.path.dirname(CREDITS_FILE), exist_ok=True)
        tmp_path = CREDITS_FILE + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump({"people": people}, f, indent=2, ensure_ascii=False)
        os.replace(tmp_path, CREDITS_FILE)
