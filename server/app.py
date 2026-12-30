from typing import Any, Optional
from flask import Flask, request, jsonify, send_from_directory, redirect, Response, render_template, session, has_request_context
from pydantic import BaseModel, Field, ValidationError
import os
import sys
import json
import gzip
import traceback
import re
import math
from werkzeug.exceptions import HTTPException
from markupsafe import Markup, escape
orjson = None
try:
    import orjson
except ImportError:
    pass

try:
    from server.scoring import calculate_server_top_score
except ImportError:
    from scoring import calculate_server_top_score

try:
    from server.fuel import evaluate_server_fuel
except ImportError:
    from fuel import evaluate_server_fuel

def _json_dumps(obj):
    if orjson:
        try:
            return orjson.dumps(obj)
        except Exception:
            pass
    return json.dumps(obj).encode("utf-8")

def _json_loads(b):
    if not b:
        return {}
    if isinstance(b, (bytes, bytearray)):
        if not b.strip():
            return {}
        if orjson:
            try:
                return orjson.loads(b)
            except Exception:
                pass
        try:
            return json.loads(b.decode("utf-8"))
        except Exception:
            return {}
    if isinstance(b, str):
        if not b.strip():
            return {}
        if orjson:
            try:
                return orjson.loads(b)
            except Exception:
                pass
        try:
            return json.loads(b)
        except Exception:
            return {}
    return {}

from urllib.parse import quote, urlencode, urlparse
import secrets
import requests
import hashlib
import binascii
from dotenv import load_dotenv
import time
import threading
from datetime import datetime, timezone, timedelta
from functools import wraps
from flask_sock import Sock
from werkzeug.middleware.proxy_fix import ProxyFix

_workspace_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _workspace_root not in sys.path:
    sys.path.insert(0, _workspace_root)
_current_dir = os.path.abspath(os.path.dirname(__file__))
if _current_dir not in sys.path:
    sys.path.insert(0, _current_dir)

try:
    from bot.bot import (
        create_discord_ticket_channel,
        close_discord_ticket_channel,
        forward_ticket_reply_to_discord,
        forward_or_recreate_ticket_reply_to_discord,
        edit_ticket_reply_in_discord,
        delete_ticket_reply_in_discord,
        start_bot_thread,
        is_user_in_guild,
        notify_ticket_author_dm,
        send_test_notification_dm,
        update_discussion_thread_status,
        update_ticket_channel_message,
        notify_ticket_deleted,
        report_error_to_discord,
        report_crash_to_discord,
        apply_ticket_merge,
    )
except Exception:
    from bot import (
        create_discord_ticket_channel,  # pyright: ignore[reportAttributeAccessIssue]
        close_discord_ticket_channel,  # pyright: ignore[reportAttributeAccessIssue]
        forward_ticket_reply_to_discord,  # pyright: ignore[reportAttributeAccessIssue]
        forward_or_recreate_ticket_reply_to_discord,  # pyright: ignore[reportAttributeAccessIssue]
        edit_ticket_reply_in_discord,  # pyright: ignore[reportAttributeAccessIssue]
        delete_ticket_reply_in_discord,  # pyright: ignore[reportAttributeAccessIssue]
        start_bot_thread,  # pyright: ignore[reportAttributeAccessIssue]
        is_user_in_guild,  # pyright: ignore[reportAttributeAccessIssue]
        notify_ticket_author_dm,  # pyright: ignore[reportAttributeAccessIssue]
        send_test_notification_dm,  # pyright: ignore[reportAttributeAccessIssue]
        update_discussion_thread_status,  # pyright: ignore[reportAttributeAccessIssue]
        update_ticket_channel_message,  # pyright: ignore[reportAttributeAccessIssue]
        notify_ticket_deleted,  # pyright: ignore[reportAttributeAccessIssue]
        report_error_to_discord,  # pyright: ignore[reportAttributeAccessIssue]
        report_crash_to_discord,  # pyright: ignore[reportAttributeAccessIssue]
        apply_ticket_merge,  # pyright: ignore[reportAttributeAccessIssue]
    )
import ticket_merge  # noqa: E402
import ticket_utils  # noqa: E402

try:
    send_test_notification_dm  # pyright: ignore[reportUnusedExpression]
except NameError:
    def send_test_notification_dm(user_id, message = None) -> tuple[bool, str]:
        return False, "Bot notification module is not loaded."

try:
    report_error_to_discord  # pyright: ignore[reportUnusedExpression]
except NameError:
    def report_error_to_discord(*args, **kwargs) -> bool:
        return False

try:
    report_crash_to_discord  # pyright: ignore[reportUnusedExpression]
except NameError:
    def report_crash_to_discord(*args, **kwargs) -> bool:
        return False

try:
    close_discord_ticket_channel  # pyright: ignore[reportUnusedExpression]
except NameError:
    def close_discord_ticket_channel(*args, **kwargs) -> tuple[bool, str]:
        return False, "Bot module is not loaded."

try:
    forward_or_recreate_ticket_reply_to_discord  # pyright: ignore[reportUnusedExpression]
except NameError:
    def forward_or_recreate_ticket_reply_to_discord(*args, **kwargs) -> str|None:
        return None

import atexit
import socket
import subprocess

import credits_store

try:
    from server import audit
except ImportError:
    import audit

try:
    from server import core
    from server.core import (
        load_suggestions,
        save_suggestions,
        load_persistent_servers,
        save_persistent_servers,
        safe_dict_items,
        safe_dict_keys,
        safe_float,
        format_demand_value,
        format_total_demand,
        get_server_visibility,
        get_server_player_count,
        ensure_unit_fuel_level,
        get_sc_data,
        build_server_metadata,
        is_exact_job_or_server_id_match,
        lookup_archive_server_date,
        get_archived_server_snapshots,
        format_file_size,
        get_all_archive_days_info,
        convert_ISO_to_secs,
        format_uptime_duration,
        get_server_uptime_seconds,
        is_server_historical,
        get_unit_output_mw,
        calculate_server_points_rate,
        get_historical_cards_base,
        sort_historical_cards,
        build_server_cards,
        build_chart_payload,
        build_global_chart_payload,
        get_public_servers_payload,
        get_github_latest_release,
    )
except ImportError:
    import core
    from core import (
        load_suggestions,
        save_suggestions,
        load_persistent_servers,
        save_persistent_servers,
        safe_dict_items,
        safe_dict_keys,
        safe_float,
        format_demand_value,
        format_total_demand,
        get_server_visibility,
        get_server_player_count,
        ensure_unit_fuel_level,
        get_sc_data,
        build_server_metadata,
        is_exact_job_or_server_id_match,
        lookup_archive_server_date,
        get_archived_server_snapshots,
        format_file_size,
        get_all_archive_days_info,
        convert_ISO_to_secs,
        format_uptime_duration,
        get_server_uptime_seconds,
        is_server_historical,
        get_unit_output_mw,
        calculate_server_points_rate,
        get_historical_cards_base,
        sort_historical_cards,
        build_server_cards,
        build_chart_payload,
        build_global_chart_payload,
        get_public_servers_payload,
        get_github_latest_release,
    )

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
ARCHIVES_DIR = os.path.join(DATA_DIR, "archives")
ARCHIVES_META_FILE = os.path.join(DATA_DIR, "archives_meta.json")
ARCHIVES_INDEX_FILE = os.path.join(DATA_DIR, "archives_index.json")
SUGGESTIONS_FILE = os.path.join(BASE_DIR, "suggestions.json")
CONTACT_MESSAGES_FILE = os.path.join(BASE_DIR, "contact_messages.json")
BANNED_FILE = os.path.join(BASE_DIR, "banned_ips.json")
CRASHES_FILE = os.path.join(BASE_DIR, "crashes.json")
ADMINS_FILE = os.path.join(BASE_DIR, "admins.json")
AUDIT_LOGS_FILE = os.path.join(DATA_DIR, "audit_logs.json")

def _on_audit_log_entry(entry):
    broadcast_update("audit_logs")

audit.register_audit_listener(_on_audit_log_entry)
ENV_FILE = os.path.join(BASE_DIR, ".env")
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")

os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(ARCHIVES_DIR, exist_ok=True)
load_dotenv(ENV_FILE)
load_dotenv()

import sys
import logging
from logging.handlers import RotatingFileHandler
from logger import CustomConsoleFormatter, PlainTextFormatter

LOG_DIR = os.path.join(BASE_DIR, "logs")
os.makedirs(LOG_DIR, exist_ok=True)
LOG_FILE = os.path.join(LOG_DIR, "server.log")

log_format = '[%(asctime)s | %(levelname)s | %(name)s]: %(message)s'

stream_handler = logging.StreamHandler(sys.stdout)
stream_handler.setFormatter(CustomConsoleFormatter(log_format))

file_handler = RotatingFileHandler(
    LOG_FILE,
    maxBytes=5 * 1024 * 1024,  # 5 MB limit per log file
    backupCount=5,              # 5 backup log files
    encoding='utf-8'
)
file_handler.setFormatter(PlainTextFormatter(log_format))
file_handler.setLevel(logging.INFO)

app = Flask(
    __name__,
    template_folder="templates"
)
app.config["TEMPLATES_AUTO_RELOAD"] = True
app.logger.handlers = [stream_handler, file_handler]
app.logger.propagate = False
app.logger.setLevel(logging.INFO)

_muted_ip_log_filter = core.MutedBannedIPFilter()
stream_handler.addFilter(_muted_ip_log_filter)
file_handler.addFilter(_muted_ip_log_filter)

gunicorn_error_logger = logging.getLogger('gunicorn.error')
if gunicorn_error_logger.handlers:
    gunicorn_error_logger.addHandler(file_handler)

gunicorn_access_logger = logging.getLogger('gunicorn.access')
gunicorn_access_logger.addFilter(_muted_ip_log_filter)

werkzeug_logger = logging.getLogger('werkzeug')
werkzeug_logger.handlers = [stream_handler, file_handler]
werkzeug_logger.setLevel(logging.INFO)
werkzeug_logger.addFilter(_muted_ip_log_filter)

rbwr_core_logger = logging.getLogger('rbwr')
rbwr_core_logger.handlers = [stream_handler, file_handler]
rbwr_core_logger.propagate = False
rbwr_core_logger.setLevel(logging.INFO)
rbwr_core_logger.addFilter(_muted_ip_log_filter)

logger = app.logger.getChild("main")

SITE_BAN_TIMEOUT_SECONDS = float(os.environ.get("SITE_BAN_TIMEOUT_SECONDS", "65"))
SITE_BAN_MAX_HELD_CONNECTIONS = int(os.environ.get("SITE_BAN_MAX_HELD_CONNECTIONS", "32"))
_site_ban_tarpit_sem = threading.BoundedSemaphore(max(1, SITE_BAN_MAX_HELD_CONNECTIONS))


class SilentBanWSGIMiddleware:
    """
    Holds connections from site-banned IPs/prefixes silently without sending any HTTP response
    so the client times out, then drops the socket cleanly. Respects hide_logs per ban rule.
    """

    def __init__(self, wsgi_app):
        self.wsgi_app = wsgi_app

    @staticmethod
    def _extract_ip(environ) -> str:
        return core.extract_client_ip(
            environ.get("REMOTE_ADDR"),
            cf_connecting_ip=environ.get("HTTP_CF_CONNECTING_IP"),
            x_forwarded_for=environ.get("HTTP_X_FORWARDED_FOR"),
            x_real_ip=environ.get("HTTP_X_REAL_IP"),
        )

    @staticmethod
    def _close_raw_socket(environ) -> bool:
        sock = environ.get("gunicorn.socket") or environ.get("werkzeug.socket")
        if sock is None:
            raw = environ.get("wsgi.input")
            sock = getattr(getattr(raw, "raw", None), "_sock", None) or getattr(raw, "_sock", None)
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except Exception:
                pass
            try:
                sock.close()
                return True
            except Exception:
                pass
        return False

    def __call__(self, environ, start_response):
        client_ip = self._extract_ip(environ)
        matched = core.match_ip_ban(client_ip, scope="site")
        if matched is None:
            return self.wsgi_app(environ, start_response)

        rule_key, ban_info = matched
        hits = core.record_ip_ban_hit(rule_key)
        if not ban_info.get("hide_logs"):
            path = environ.get("PATH_INFO") or "/"
            method = environ.get("REQUEST_METHOD") or "GET"
            logger.info(
                f'{client_ip} - - "{method} {path}" SILENT_TIMEOUT (rule={rule_key}, hits={hits})'
            )

        acquired = _site_ban_tarpit_sem.acquire(blocking=False)
        if acquired:
            try:
                deadline = time.monotonic() + max(0.0, SITE_BAN_TIMEOUT_SECONDS)
                while time.monotonic() < deadline:
                    remaining = deadline - time.monotonic()
                    time.sleep(min(1.0, remaining))
                    if core.match_ip_ban(client_ip, scope="site") is None:
                        break
            finally:
                _site_ban_tarpit_sem.release()

        closed_raw = self._close_raw_socket(environ)

        start_response("408 Request Timeout", [("Connection", "close"), ("Content-Length", "0")])
        resp_obj = getattr(start_response, "__self__", None)
        if resp_obj is not None:
            if hasattr(resp_obj, "force_close"):
                try:
                    resp_obj.force_close()
                except Exception:
                    pass
            if hasattr(resp_obj, "headers_sent"):
                try:
                    resp_obj.headers_sent = True
                except Exception:
                    pass
            if not closed_raw:
                resp_sock = getattr(resp_obj, "sock", None)
                if resp_sock is not None:
                    try:
                        resp_sock.shutdown(socket.SHUT_RDWR)
                    except Exception:
                        pass
                    try:
                        resp_sock.close()
                        closed_raw = True
                    except Exception:
                        pass
        return [] if closed_raw else [b""]


app.wsgi_app = ProxyFix(app.wsgi_app, x_for=2, x_proto=1, x_host=1, x_prefix=1)
app.wsgi_app = SilentBanWSGIMiddleware(app.wsgi_app)

@app.template_filter("hex_to_int")
def hex_to_int_filter(val, default=3900150):
    if val is None:
        return default
    if isinstance(val, int):
        return val
    try:
        s = str(val).strip().lstrip("#")
        return int(s, 16)
    except Exception:
        return default

_RN_HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_RN_LIST = re.compile(r"^(\s*)[-*+]\s+(.*)$")
_RN_TABLE_SEP = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$")
_RN_HEADING_CLASSES = {
    1: "text-base sm:text-lg font-semibold text-gray-100 mt-1 mb-2",
    2: "text-sm sm:text-base font-semibold text-blue-300 mt-4 mb-1",
    3: "text-xs sm:text-sm font-semibold text-gray-200 mt-3 mb-1",
}
_RN_LINK_CLASS = "text-blue-400 hover:text-blue-300 underline decoration-blue-400/30 underline-offset-2 transition"

def _rn_link(href: str, label: str) -> str:
    return f'<a href="{href}" target="_blank" rel="noopener noreferrer" class="{_RN_LINK_CLASS}">{label}</a>'

def _rn_url_label(url: str) -> str:
    """Short text for a bare URL: GitHub PRs/issues become #7, compares v2.2.1...v2.3.0."""
    if m := re.match(r"https?://github\.com/[^/\s]+/[^/\s]+/(?:pull|issues)/(\d+)/?$", url):
        return f"#{m.group(1)}"
    if m := re.match(r"https?://github\.com/[^/\s]+/[^/\s]+/(?:compare|releases/tag)/(\S+?)/?$", url):
        return m.group(1)
    short = re.sub(r"^https?://(www\.)?", "", url).rstrip("/")
    return short if len(short) <= 48 else short[:45] + "…"

def _rn_emphasis(s: str) -> str:
    s = re.sub(r"\*\*(?=\S)(.+?)(?<=\S)\*\*", r'<strong class="text-gray-200">\1</strong>', s)
    s = re.sub(r"(?<![\w*])\*(?=[^\s*])(.+?)(?<=[^\s*])\*(?![\w*])", r"<em>\1</em>", s)
    return re.sub(r"(?<![\w_])_(?=[^\s_])(.+?)(?<=[^\s_])_(?![\w_])", r"<em>\1</em>", s)

def _rn_inline(escaped: str) -> str:
    # code and links are swapped for placeholders so bold/italic never reach into them
    slots = []
    def keep(html):
        slots.append(html)
        return f"\x00{len(slots) - 1}\x00"
    s = re.sub(r"`([^`]+)`", lambda m: keep(f'<code class="text-blue-300">{m.group(1)}</code>'), escaped)
    s = re.sub(r"\[([^\]]+)\]\((https?://(?:[^\s)<&]|&amp;)+)\)", lambda m: keep(_rn_link(m.group(2), _rn_emphasis(m.group(1)))), s)
    s = re.sub(r"(?<![\w/\"])(https?://(?:[^\s<&]|&amp;)+?)([.,;:!?)]*)(?=\s|$|&(?:quot|lt|gt|#34|#39);)",
               lambda m: keep(_rn_link(m.group(1), _rn_url_label(m.group(1)))) + m.group(2), s)
    s = re.sub(r"(?<![\w/@.])@([A-Za-z0-9][A-Za-z0-9-]{0,38})\b",
               lambda m: keep(_rn_link(f"https://github.com/{m.group(1)}", f"@{m.group(1)}")), s)
    s = _rn_emphasis(s)
    return re.sub(r"\x00(\d+)\x00", lambda m: slots[int(m.group(1))], s)

def _rn_cells(raw: str) -> list:
    raw = raw.strip()
    if raw.startswith("|"):
        raw = raw[1:]
    if raw.endswith("|"):
        raw = raw[:-1]
    return [_rn_inline(str(escape(c.strip()))) for c in raw.split("|")]

def _rn_table(rows: list) -> str:
    head = "".join(f'<th class="py-1.5 pr-4 font-semibold text-gray-300 border-b border-white/10 whitespace-nowrap">{c}</th>' for c in _rn_cells(rows[0]))
    body = "".join(
        "<tr>" + "".join(f'<td class="py-1.5 pr-4 border-b border-white/5 align-top">{c}</td>' for c in _rn_cells(r)) + "</tr>"
        for r in rows[2:])
    return (f'<div class="overflow-x-auto my-3"><table class="w-full text-left border-collapse">'
            f"<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>")

@app.template_filter("release_md")
def release_md_filter(text):
    """A small, safe subset of Markdown for the GitHub release notes: # headings, **bold**,
    *italic*, `code`, [links](url), bare URLs, @mentions, tables, --- rules and - lists.
    Everything is HTML-escaped first; only http(s) links are made clickable."""
    out = []
    blank = False
    lines = str(text or "").replace("\r\n", "\n").split("\n")
    i = 0
    while i < len(lines):
        raw = lines[i]
        i += 1
        line = str(escape(raw.rstrip()))
        if not line.strip():
            blank = bool(out)
            continue
        gap = " mt-2" if blank else ""
        blank = False
        if raw.lstrip().startswith("```"):
            code_lines = []
            while i < len(lines) and not lines[i].lstrip().startswith("```"):
                code_lines.append(str(escape(lines[i])))
                i += 1
            if i < len(lines) and lines[i].lstrip().startswith("```"):
                i += 1
            out.append('<pre class="bg-black/40 border border-white/10 rounded-lg p-3 my-2 overflow-x-auto text-xs text-blue-300"><code>'
                       + "\n".join(code_lines) + "</code></pre>")
        elif raw.lstrip().startswith("|") and i < len(lines) and _RN_TABLE_SEP.match(lines[i]):
            rows = [raw, lines[i]]
            i += 1
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                rows.append(lines[i])
                i += 1
            out.append(_rn_table(rows))
        elif re.fullmatch(r"\s*([-*_])(\s*\1){2,}\s*", raw):
            out.append('<hr class="border-white/10 my-3">')
        elif m := _RN_HEADING.match(line):
            level = min(len(m.group(1)), 3)
            out.append(f'<div class="{_RN_HEADING_CLASSES[level]}">{_rn_inline(m.group(2))}</div>')
        elif m := _RN_LIST.match(line):
            indent = "pl-4" if m.group(1) else ""
            out.append(f'<div class="flex gap-2 {indent}{gap}"><span class="text-gray-600">•</span><span>{_rn_inline(m.group(2))}</span></div>')
        else:
            out.append(f'<p class="mt-2">{_rn_inline(line)}</p>' if gap else f'<p>{_rn_inline(line)}</p>')
    return Markup("\n".join(out))

@app.template_filter("inline_md")
def inline_md_filter(text):
    """One line of the release_md Markdown: **bold**, *italic*, `code`, [links](url). HTML-escaped first."""
    return Markup(_rn_inline(str(escape(str(text or "").replace("\x00", "")))))

@app.template_filter("fmt_score")
def fmt_score_filter(val):
    if val is None:
        return "0"
    try:
        s = f"{float(val):.1f}"
        return s[:-2] if s.endswith(".0") else s
    except Exception:
        return str(val)

def is_turnstile_enabled() -> bool:
    return bool(
        os.environ.get("TURNSTILE_SITE_KEY", "").strip()
        and os.environ.get("TURNSTILE_SECRET_KEY", "").strip()
    )

def is_session_authenticated() -> bool:
    return bool(session.get("admin_logged_in") or session.get("discord_user"))

def get_client_ip() -> str:
    if not has_request_context():
        return "unknown"
    return core.extract_client_ip(
        request.remote_addr,
        cf_connecting_ip=request.headers.get("CF-Connecting-IP"),
        x_forwarded_for=request.headers.get("X-Forwarded-For"),
        x_real_ip=request.headers.get("X-Real-IP"),
    )

def extract_turnstile_token(req_json=None) -> str:
    if isinstance(req_json, dict):
        tok = req_json.get("cf-turnstile-response") or req_json.get("turnstile_token")
        if tok:
            return str(tok).strip()
    form_tok = request.form.get("cf-turnstile-response") or request.form.get("turnstile_token")
    if form_tok:
        return str(form_tok).strip()
    hdr_tok = request.headers.get("X-Turnstile-Token")
    return str(hdr_tok).strip() if hdr_tok else ""

def verify_turnstile_token(token: str, remote_ip: Optional[str] = None) -> tuple[bool, Optional[str]]:
    """Verify a Cloudflare Turnstile response token when Turnstile is configured."""
    if not is_turnstile_enabled():
        return True, None

    secret = os.environ.get("TURNSTILE_SECRET_KEY", "").strip()
    if not token:
        return False, "CAPTCHA verification required. Please complete the challenge."

    payload = {
        "secret": secret,
        "response": token,
    }
    if remote_ip and remote_ip != "unknown":
        payload["remoteip"] = remote_ip

    try:
        resp = requests.post(
            "https://challenges.cloudflare.com/turnstile/v0/siteverify",
            data=payload,
            timeout=5,
        )
        data = resp.json() if resp.ok else {}
        if data.get("success") is True:
            return True, None
        logger.warning(f"Turnstile verification failed: {data.get('error-codes')}")
        return False, "CAPTCHA verification failed. Please try again."
    except Exception as ex:
        logger.warning(f"Turnstile verification request error: {ex}")
        return False, "CAPTCHA verification service unavailable. Please try again."

@app.context_processor
def inject_turnstile_config():
    enabled = is_turnstile_enabled()
    site_key = os.environ.get("TURNSTILE_SITE_KEY", "").strip() if enabled else ""
    return {
        "turnstile_enabled": enabled,
        "turnstile_site_key": site_key,
        "is_authenticated_user": is_session_authenticated(),
        "nav_user": get_nav_user(),
    }

def get_nav_user() -> Optional[dict]:
    """Profile shown in the header account menu, or None when signed out."""
    d_user = session.get("discord_user") or {}
    is_admin = bool(session.get("admin_logged_in"))
    if not d_user and not is_admin:
        return None

    username = d_user.get("username") or session.get("username") or ""
    display_name = d_user.get("global_name") or username or "Account"
    avatar_url = d_user.get("avatar_url")
    d_id = str(d_user.get("id") or session.get("discord_id") or "")
    if not avatar_url and d_id:
        try:
            admin_rec = load_admins().get("admins", {}).get(d_id, {})
            avatar_url = admin_rec.get("avatar_url")
            display_name = admin_rec.get("display_name") or display_name
        except Exception:
            pass

    return {
        "display_name": display_name,
        "username": username,
        "avatar_url": avatar_url or "",
        "initial": (display_name[:1] or "?").upper(),
        "is_admin": is_admin,
    }

@app.template_filter("fmt_refreshed_date")
def fmt_refreshed_date_filter(val):
    if not val or val == "now":
        dt = datetime.now(timezone.utc)
    elif isinstance(val, (int, float)):
        dt = datetime.fromtimestamp(val, tz=timezone.utc)
    elif isinstance(val, datetime):
        dt = val if val.tzinfo else val.replace(tzinfo=timezone.utc)
    else:
        try:
            s = str(val).strip().replace("Z", "+00:00")
            dt = datetime.fromisoformat(s)
            if not dt.tzinfo:
                dt = dt.replace(tzinfo=timezone.utc)
        except Exception:
            dt = datetime.now(timezone.utc)
    dt_utc = dt.astimezone(timezone.utc)
    unix = int(dt_utc.timestamp())
    utc_str = dt_utc.strftime("%Y-%m-%d %H:%M:%S UTC")
    return f"{utc_str} (<t:{unix}:R>)"

def _global_threading_excepthook(args):
    try:
        exc_type = args.exc_type
        exc_val = args.exc_value
        exc_tb = args.exc_traceback
        thread_name = args.thread.name if args.thread else "UnknownThread"
        tb_str = "".join(traceback.format_exception(exc_type, exc_val, exc_tb)) if exc_val else ""
        logger.critical(f"[Thread Crash] Unhandled exception in thread {thread_name}: {exc_val}", exc_info=(exc_type, exc_val, exc_tb))
        report_error_to_discord(
            origin=f"Website Background Thread ({thread_name})",
            error=exc_val or "Thread crashed",
            traceback_str=tb_str,
            context_info={"Thread": thread_name},
        )
    except Exception:
        pass
    if _prev_threading_excepthook:
        try:
            _prev_threading_excepthook(args)
        except Exception:
            pass

_prev_threading_excepthook = getattr(threading, "excepthook", None)
if hasattr(threading, "excepthook"):
    threading.excepthook = _global_threading_excepthook

SERVER_START_TIME = time.time()

def format_uptime(seconds: float) -> str:
    secs = int(seconds)
    days, secs = divmod(secs, 86400)
    hours, secs = divmod(secs, 3600)
    mins, secs = divmod(secs, 60)
    parts = []
    if days > 0:
        parts.append(f"{days}d")
    if hours > 0 or days > 0:
        parts.append(f"{hours}h")
    if mins > 0 or hours > 0 or days > 0:
        parts.append(f"{mins}m")
    parts.append(f"{secs}s")
    return " ".join(parts)

sock = Sock(app)
active_connections = set()

def get_dashboard_payload_data(username=None):
    perms = get_user_permissions(username) if username else {"suggestions": False, "crashes": False, "contact": False, "bans": False, "servers": False}
    
    suggestions = []
    if perms.get("suggestions", False):
        sug_data = load_suggestions()
        raw_sugs = sug_data.get("suggestions", [])
        for s in sorted(raw_sugs, key=lambda x: x.get("timestamp", ""), reverse=True):
            suggestions.append({
                "id": s.get("id"),
                "type": s.get("type", "suggestion"),
                "title": s.get("title", ""),
                "name": s.get("name", "Anonymous"),
                "suggestion": s.get("suggestion", ""),
                "description": s.get("description") or s.get("suggestion", ""),
                "ip": s.get("ip", ""),
                "timestamp": s.get("timestamp", ""),
                "status": s.get("status", "pending"),
                "status_updated_at": s.get("status_updated_at") or "",
                "resolved_version": s.get("resolved_version") or "",
                "media_urls": list(s.get("media_urls") or []),
                "upvote_count": len({str(u) for u in (s.get("upvotes") or []) if u}),
                "admin_comment": s.get("admin_comment", ""),
                "comment_by": s.get("comment_by", ""),
                "comment_timestamp": s.get("comment_timestamp", ""),
                "target": s.get("target") or ("server_checker" if s.get("is_server_checker") else "overlay"),
                "is_server_checker": s.get("target") == "server_checker" or bool(s.get("is_server_checker")),
                "hidden": bool(s.get("hidden", False)),
                "archived": bool(s.get("archived", False)),
                "archived_at": s.get("archived_at") or "",
                "archived_by": s.get("archived_by") or "",
                "auto_archived": bool(s.get("auto_archived", False)),
                "auto_archive_reason": s.get("auto_archive_reason") or "",
                "discord_channel_id": s.get("discord_channel_id") or "",
                "channel_closed": bool(s.get("channel_closed", False)),
                "anonymous": bool(s.get("anonymous", False)),
                "discord_id": s.get("discord_id") or "",
                "discord_username": s.get("discord_username") or "",
                "discord_avatar": s.get("discord_avatar") or "",
                "messages": s.get("messages", []),
                "messages_count": len(s.get("messages", [])),
                "merged_into": s.get("merged_into"),
                "merged_by": s.get("merged_by") or "",
                "merged_from": s.get("merged_from", []),
            })

    banned_ips = {}
    if perms.get("bans", False):
        ban_data = load_banned_ips()
        banned_ips = ban_data.get("banned", {})

    crashes = []
    if perms.get("crashes", False):
        crash_data = load_crashes()
        crashes = sorted(crash_data.get("crashes", []), key=lambda c: c.get("timestamp", ""), reverse=True)

    contact_messages = []
    if perms.get("contact", False):
        contact_data = load_contact_messages()
        contact_messages = sorted(contact_data.get("messages", []), key=lambda m: m.get("timestamp", ""), reverse=True)

    persistent_servers = {}
    server_cards = []
    if perms.get("servers", False):
        persistent_data = load_persistent_servers()
        persistent_servers = persistent_data.get("persistent", {})
        servers_data = get_sc_data("servers.json") or {}
        server_cards = build_server_cards(servers_data)

    active_count = len(server_cards)
    total_count = len(server_cards)
    persistent_count = len(persistent_servers)
    historical_count = 0

    return {
        "suggestions": suggestions,
        "banned_ips": banned_ips,
        "crashes": crashes,
        "contact_messages": contact_messages,
        "servers": server_cards,
        "persistent_servers": persistent_servers,
        "server_counts": {
            "total": total_count,
            "active": active_count,
            "historical": historical_count,
            "persistent": persistent_count
        }
    }

def get_accounts_payload_data():
    admins_data = load_admins()
    admins_list = []
    for admin_key, info in admins_data.get("admins", {}).items():
        discord_id = info.get("discord_id") or (admin_key if admin_key.isdigit() else "")
        admins_list.append({
            "key": admin_key,
            "discord_id": discord_id,
            "username": info.get("username") or admin_key,
            "created_at": info.get("created_at"),
            "permissions": normalize_permissions(info.get("permissions")),
            "notifier": info.get("notifier") or {
                "enabled": False,
                "categories": ["overlay", "theme_creator", "point_graph", "server_checker", "general"]
            }
        })
    return {"admins": admins_list}

def get_audit_logs_payload_data():
    return audit.get_audit_summary()

def broadcast_update(data_type):
    for conn in list(active_connections):
        ws = conn[0] if isinstance(conn, tuple) else conn
        uname = conn[1] if isinstance(conn, tuple) else ""
        try:
            if data_type == "dashboard":
                payload = {
                    "type": "dashboard",
                    "data": get_dashboard_payload_data(uname)
                }
            elif data_type == "accounts":
                if uname and not is_root_user(uname):
                    continue
                payload = {
                    "type": "accounts",
                    "data": get_accounts_payload_data()
                }
            elif data_type == "audit_logs":
                if uname and not has_permission(uname, "audit_logs"):
                    continue
                payload = {
                    "type": "audit_logs",
                    "data": get_audit_logs_payload_data()
                }
            else:
                continue
            ws.send(json.dumps(payload))
        except Exception:
            active_connections.discard(conn)

active_ticket_connections = set()

def broadcast_ticket_update(
    ticket_id: int,
    new_message: dict,
    full_messages: list,
    ticket_discord_id: str | None = None,
    is_anonymous: bool = False,
    follower_ids: list[str] | set[str] | None = None,
    is_hidden: bool = False,
):
    """
    Broadcasts real-time ticket messages to connected web users on tickets.html.
    """
    allowed_followers = {str(fid) for fid in (follower_ids or []) if fid}
    for conn in list(active_ticket_connections):
        ws = conn[0] if isinstance(conn, tuple) else conn
        user_d_id = conn[1] if isinstance(conn, tuple) else ""
        is_admin_user = conn[2] if isinstance(conn, tuple) else False

        if is_hidden and not is_admin_user:
            continue

        is_author_user = bool(user_d_id and ticket_discord_id and str(user_d_id) == str(ticket_discord_id))
        is_follower_user = bool(user_d_id and str(user_d_id) in allowed_followers)
        can_view = is_admin_user or is_author_user or is_follower_user
        if not can_view:
            continue
            
        try:
            payload = {
                "type": "ticket_message",
                "ticket_id": ticket_id,
                "new_message": new_message,
                "messages": full_messages
            }
            ws.send(json.dumps(payload))
        except Exception:
            active_ticket_connections.discard(conn)

@sock.route('/ws/tickets')
def tickets_ws(ws):
    if not _is_valid_ws_origin(request):
        ws.close(1008)
        return
    discord_user = session.get("discord_user") or {}
    user_d_id = str(discord_user.get("id") or "")
    is_admin_user = bool(session.get("admin_logged_in"))
    
    conn_tuple = (ws, user_d_id, is_admin_user)
    active_ticket_connections.add(conn_tuple)
    
    try:
        ws.send(json.dumps({"type": "ready", "connected": True}))
        while True:
            msg = ws.receive()
            if msg is None:
                break
            try:
                data = json.loads(msg)
                if data.get("type") == "ping":
                    ws.send(json.dumps({"type": "pong"}))
            except Exception:
                pass
    except Exception:
        pass
    finally:
        active_ticket_connections.discard(conn_tuple)

@sock.route('/admin/ws')
def admin_ws(ws):
    if not _is_valid_ws_origin(request):
        ws.close(1008)
        return
    username = session.get("username") or ""
    if not session.get("admin_logged_in"):
        ws.close(1008)
        return
        
    conn_tuple = (ws, username)
    active_connections.add(conn_tuple)
    
    try:
        initial_payload = {
            "type": "all",
            "dashboard": get_dashboard_payload_data(username),
            "accounts": get_accounts_payload_data() if is_root_user(username) else None,
            "audit_logs": get_audit_logs_payload_data() if has_permission(username, "audit_logs") else None
        }
        ws.send(json.dumps(initial_payload))
    except Exception:
        active_connections.discard(conn_tuple)
        return
        
    try:
        while True:
            message = ws.receive()
            if message is None:
                break
            try:
                data = json.loads(message)
                if data.get("type") == "ping":
                    ws.send(json.dumps({"type": "pong"}))
            except Exception:
                pass
    except Exception:
        pass
    finally:
        active_connections.discard(conn_tuple)

_secret_key = os.environ.get("FLASK_SECRET_KEY")
if not _secret_key:
    _secret_key = secrets.token_hex(32)
    try:
        with open(ENV_FILE, "a", encoding="utf-8") as env_f:
            env_f.write(f"\nFLASK_SECRET_KEY={_secret_key}\n")
        os.environ["FLASK_SECRET_KEY"] = _secret_key
    except Exception:
        pass

_session_cookie_secure_env = os.environ.get("SESSION_COOKIE_SECURE", "").strip().lower()
_public_base_url_env = (os.environ.get("PUBLIC_BASE_URL") or "").strip().lower()
_session_cookie_secure = (
    _session_cookie_secure_env in ("1", "true", "yes")
    if _session_cookie_secure_env
    else _public_base_url_env.startswith("https://")
)

app.secret_key = _secret_key
app.permanent_session_lifetime = timedelta(days=30)
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=_session_cookie_secure,
)

@app.template_filter("compact_num")
def compact_num_filter(value, decimals: int = 1):
    try:
        v = float(value)
    except (TypeError, ValueError):
        return "N/A"
    if not math.isfinite(v):
        return "OFFSCALE"
    av = abs(v)
    if av >= 1e9:
        return f"{v:.2e}"
    if av >= 1e6:
        return f"{v / 1e6:.2f}M"
    return f"{v:.{int(decimals)}f}"

CURRENT_SESSION_VERSION = 2

@app.before_request
def enforce_session_version():
    has_auth_session = (
        session.get("admin_logged_in")
        or session.get("discord_user")
        or session.get("username")
        or session.get("discord_id")
    )
    if has_auth_session and session.get("session_v") != CURRENT_SESSION_VERSION:
        session.clear()

@app.after_request
def add_security_headers(response):
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    if request.is_secure or (
        core._is_trusted_proxy_ip(request.remote_addr or "")
        and (request.headers.get("X-Forwarded-Proto") or "").split(",")[0].strip().lower() == "https"
    ):
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    
    ip = request.remote_addr or "unknown"
    protocol = request.environ.get('SERVER_PROTOCOL', 'HTTP/1.1')
    logger.info(f'{ip} - - "{request.method} {request.path} {protocol}" {response.status_code}')
    
    return response

_generated_admin_user = secrets.token_hex(12)
_generated_admin_pass = secrets.token_hex(24)

if not os.environ.get("ADMIN_USERNAME") or not os.environ.get("ADMIN_PASSWORD"):
    import logging
    app.logger.warning(
        "Security Warning: ADMIN_USERNAME or ADMIN_PASSWORD is not set in the environment/dotenv. "
        "A random secure credential has been dynamically generated for this server session."
    )

DISCORD_API_BASE = "https://discord.com/api/v10"
DISCORD_OAUTH_AUTHORIZE_URL = "https://discord.com/api/oauth2/authorize"
DISCORD_OAUTH_TOKEN_URL = "https://discord.com/api/v10/oauth2/token"

def get_discord_redirect_uri(req):
    custom_uri = os.environ.get("DISCORD_REDIRECT_URI", "").strip()
    if custom_uri:
        return custom_uri
    host_url = get_host_url(req)
    return f"{host_url}/auth/discord/callback"

def get_discord_avatar_url(user_id, avatar_hash):
    if not avatar_hash:
        try:
            default_idx = (int(user_id) >> 22) % 6
        except Exception:
            default_idx = 0
        return f"https://cdn.discordapp.com/embed/avatars/{default_idx}.png"
    ext = "gif" if str(avatar_hash).startswith("a_") else "png"
    return f"https://cdn.discordapp.com/avatars/{user_id}/{avatar_hash}.{ext}"

def get_root_discord_ids() -> list[str]:
    root_env = os.environ.get("ROOT_DISCORD_ID", "").strip()
    if not root_env:
        return []
    return [x.strip() for x in root_env.replace(",", " ").split() if x.strip()]

def get_admin_credentials():
    username = os.environ.get("ADMIN_USERNAME")
    password = os.environ.get("ADMIN_PASSWORD")
    return username or _generated_admin_user, password or _generated_admin_pass

def safe_compare_digest(val_a: Any, val_b: Any) -> bool:
    if val_a is None or val_b is None:
        return False
    try:
        a_bytes = val_a.encode("utf-8") if isinstance(val_a, str) else bytes(val_a)
        b_bytes = val_b.encode("utf-8") if isinstance(val_b, str) else bytes(val_b)
        return secrets.compare_digest(a_bytes, b_bytes)
    except Exception:
        return False

def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    key = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, 100000)
    return f"{binascii.hexlify(salt).decode('utf-8')}:{binascii.hexlify(key).decode('utf-8')}"

def verify_password(stored_password_hash: str, password: str) -> bool:
    try:
        salt_hex, key_hex = stored_password_hash.split(':')
        salt = binascii.unhexlify(salt_hex)
        key = binascii.unhexlify(key_hex)
        new_key = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, 100000)
        return safe_compare_digest(key, new_key)
    except Exception:
        return False

def load_admins():
    if not os.path.exists(ADMINS_FILE):
        return {"admins": {}}
    with open(ADMINS_FILE, "r", encoding="utf-8") as f:
        try:
            return json.load(f)
        except Exception:
            return {"admins": {}}

def save_admins(data):
    with open(ADMINS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4)

def is_root_user(user_identifier: str) -> bool:
    if not user_identifier:
        return False
    ident_str = str(user_identifier).strip()
    
    root_ids = get_root_discord_ids()
    if root_ids and ident_str in root_ids:
        return True
        
    root_user, _ = get_admin_credentials()
    if root_user and safe_compare_digest(ident_str, root_user):
        return True

    if has_request_context():
        try:
            if session.get("admin_logged_in") and session.get("is_root"):
                sess_user = str(session.get("username") or "")
                sess_discord = str(session.get("discord_id") or "")
                if (sess_user and safe_compare_digest(sess_user, ident_str)) or (sess_discord and sess_discord == ident_str):
                    return True
        except Exception:
            pass

    return False

def get_current_audit_actor(username: str | None = None) -> dict:
    uname = username or get_authenticated_user() or (session.get("username") if has_request_context() else None) or "System"
    d_id = (session.get("discord_id") if has_request_context() else None) or ""
    d_user = (session.get("discord_user") if has_request_context() else {}) or {}
    
    avatar_url = d_user.get("avatar_url")
    display_name = d_user.get("global_name") or uname
    
    if not avatar_url and d_id:
        try:
            admins_data = load_admins()
            admin_rec = admins_data.get("admins", {}).get(d_id, {})
            avatar_url = admin_rec.get("avatar_url")
            display_name = admin_rec.get("display_name") or admin_rec.get("username") or display_name
        except Exception:
            pass

    is_root = is_root_user(uname) or (bool(d_id) and is_root_user(d_id))
    return {
        "username": uname,
        "discord_id": d_id,
        "display_name": display_name,
        "avatar_url": avatar_url,
        "is_root": is_root,
    }

def get_client_ip_address() -> str:
    return get_client_ip()

def log_audit_event(
    action: str,
    category: str,
    description: str,
    target: str | None = None,
    details: dict | None = None,
    username: str | None = None,
    ip: str | None = None,
) -> dict:
    actor = get_current_audit_actor(username)
    client_ip = ip or get_client_ip_address()
    ua = request.headers.get("User-Agent", "") if has_request_context() else ""
    return audit.record_audit_log(
        actor=actor,
        action=action,
        category=category,
        description=description,
        target=target,
        details=details,
        ip=client_ip,
        user_agent=ua,
    )

def is_website_admin_discord_id(discord_id: str | int) -> bool:
    """
    Verifies whether a Discord ID belongs to an administrator registered on the website.
    Checks against ROOT_DISCORD_ID and entries in admins.json (ignoring Discord server roles).
    """
    if not discord_id:
        return False
    d_id = str(discord_id).strip()
    if not d_id:
        return False

    root_ids = get_root_discord_ids()
    if root_ids and d_id in root_ids:
        return True
    if is_root_user(d_id):
        return True

    admins_data = load_admins()
    admins_dict = admins_data.get("admins", {})
    if d_id in admins_dict:
        return True
    for k, v in admins_dict.items():
        if isinstance(v, dict) and str(v.get("discord_id", "")).strip() == d_id:
            return True

    return False

# sections an admin can be given access to in Accounts. All sections default to on when an
# admin account is created or has no saved value for a section; a root admin unticks what
# they don't want that admin to have. Clearing audit logs is a separate, hardcoded
# root-only action and is never gated by the "audit_logs" permission (see api_clear_audit_logs).
LEGACY_PERMISSION_SECTIONS = ["suggestions", "crashes", "contact", "bans", "servers"]
BOT_PERMISSION_SECTIONS = ["dms", "moderation", "automod", "embeds", "autorole", "welcome", "faq", "commands", "community", "errors", "credits", "debug", "audit_logs"]
ALL_PERMISSION_SECTIONS = LEGACY_PERMISSION_SECTIONS + BOT_PERMISSION_SECTIONS


def default_permission(section: str) -> bool:
    return True

def normalize_permissions(perms: dict | None) -> dict:
    perms = perms or {}
    return {s: bool(perms.get(s, default_permission(s))) for s in ALL_PERMISSION_SECTIONS}

def get_user_permissions(user_identifier: str) -> dict:
    if not user_identifier:
        return {s: False for s in ALL_PERMISSION_SECTIONS}
    if is_root_user(user_identifier):
        return {s: True for s in ALL_PERMISSION_SECTIONS}
    
    admins_data = load_admins()
    admins_dict = admins_data.get("admins", {})
    admin_info = admins_dict.get(str(user_identifier))
    if not admin_info:
        for k, v in admins_dict.items():
            if v.get("username") == user_identifier or v.get("discord_id") == user_identifier:
                admin_info = v
                break
                
    if not admin_info:
        return {s: False for s in ALL_PERMISSION_SECTIONS}

    return normalize_permissions(admin_info.get("permissions"))

def has_permission(user_identifier: str, section: str) -> bool:
    if not user_identifier:
        return False
    if is_root_user(user_identifier):
        return True
    return bool(get_user_permissions(user_identifier).get(section, False))

def discord_admin_has_permission(discord_id: str | int, section: str) -> bool:
    d_id = str(discord_id or "").strip()
    if not d_id or not is_website_admin_discord_id(d_id):
        return False
    if d_id in get_root_discord_ids() or is_root_user(d_id):
        return True
    return has_permission(d_id, section)

def get_admin_notifier_config(user_identifier: str) -> dict:
    admins_data = load_admins()
    admin_info = admins_data.get("admins", {}).get(str(user_identifier))
    if not admin_info:
        for k, v in admins_data.get("admins", {}).items():
            if v.get("username") == user_identifier or v.get("discord_id") == user_identifier:
                admin_info = v
                break
    
    if admin_info and "notifier" in admin_info:
        return admin_info["notifier"]
    
    if is_root_user(user_identifier):
        root_cfg = admins_data.get("root_notifier", {})
        if root_cfg:
            return root_cfg
    
    return {
        "enabled": False,
        "categories": ["overlay", "theme_creator", "point_graph", "server_checker", "general"]
    }

def save_admin_notifier_config(user_identifier: str, notifier_config: dict):
    admins_data = load_admins()
    saved = False
    
    admin_info = admins_data.get("admins", {}).get(str(user_identifier))
    if admin_info:
        admin_info["notifier"] = notifier_config
        saved = True
    else:
        for k, v in admins_data.get("admins", {}).items():
            if v.get("username") == user_identifier or v.get("discord_id") == user_identifier:
                v["notifier"] = notifier_config
                saved = True
                break
    
    if is_root_user(user_identifier) or not saved:
        admins_data["root_notifier"] = notifier_config
        discord_id = str(user_identifier)
        username_val = "Root"
        if has_request_context():
            try:
                discord_id = session.get("discord_id") or discord_id
                username_val = session.get("username") or username_val
            except Exception:
                pass
        if discord_id.isdigit():
            if discord_id in admins_data.get("admins", {}):
                admins_data["admins"][discord_id]["notifier"] = notifier_config
            else:
                admins_data.setdefault("admins", {})[discord_id] = {
                    "discord_id": discord_id,
                    "username": username_val,
                    "created_at": datetime.now(timezone.utc).isoformat(),
                    "permissions": {"suggestions": True, "crashes": True, "contact": True, "bans": True, "servers": True},
                    "notifier": notifier_config
                }
    
    save_admins(admins_data)

def get_authenticated_user():
    if has_request_context():
        try:
            if session.get("admin_logged_in"):
                discord_id = session.get("discord_id")
                username = session.get("username")
                if discord_id and (discord_id in get_root_discord_ids() or is_root_user(discord_id)):
                    return username or discord_id
                if discord_id:
                    admins_data = load_admins()
                    if discord_id in admins_data.get("admins", {}):
                        return username or discord_id
                if username:
                    if is_root_user(username):
                        return username
                    admins_data = load_admins()
                    if username in admins_data.get("admins", {}):
                        return username
                    for k, v in admins_data.get("admins", {}).items():
                        if v.get("username") == username or v.get("discord_id") == username:
                            return username
        except Exception:
            pass

    auth = request.authorization if has_request_context() else None
    if auth and auth.username and auth.password:
        root_user, root_pass = get_admin_credentials()
        is_root_username = safe_compare_digest(auth.username, root_user)
        is_root_password = safe_compare_digest(auth.password, root_pass)
        if is_root_username and is_root_password:
            return auth.username
            
        admins_data = load_admins()
        admin_info = admins_data.get("admins", {}).get(auth.username)
        if admin_info:
            stored_hash = admin_info.get("password_hash")
            if stored_hash and verify_password(stored_hash, auth.password):
                return auth.username
            
    return None

def get_host_url(req):
    if core._is_trusted_proxy_ip(getattr(req, "remote_addr", "") or ""):
        scheme = (req.headers.get("X-Forwarded-Proto") or req.scheme or "http").split(",")[0].strip()
        host = (req.headers.get("X-Forwarded-Host") or req.headers.get("Host") or req.host or "").split(",")[0].strip()
    else:
        scheme = req.scheme or "http"
        host = (req.headers.get("Host") or req.host or "").strip()
    if scheme and host:
        return f"{scheme}://{host}".rstrip('/')
    return req.host_url.rstrip('/')

def _is_same_origin_request(req) -> bool:
    host_parsed = urlparse(get_host_url(req))
    expected = (host_parsed.scheme.lower(), host_parsed.netloc.lower())
    if not expected[0] or not expected[1]:
        return False
    origin = req.headers.get("Origin")
    if origin:
        p = urlparse(origin.strip())
        return (p.scheme.lower(), p.netloc.lower()) == expected
    referer = req.headers.get("Referer")
    if referer:
        p = urlparse(referer.strip())
        return (p.scheme.lower(), p.netloc.lower()) == expected
    return False

def _is_valid_ws_origin(req) -> bool:
    origin = (req.headers.get("Origin") or "").strip()
    if not origin:
        return False
    host_parsed = urlparse(get_host_url(req))
    orig_parsed = urlparse(origin)
    return (
        bool(host_parsed.netloc)
        and orig_parsed.scheme.lower() in ("http", "https")
        and orig_parsed.netloc.lower() == host_parsed.netloc.lower()
    )

def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        username = get_authenticated_user()
        if not username:
            if request.path.startswith("/admin/tickets/status") or \
               request.path.startswith("/admin/tickets/comment") or \
               request.path.startswith("/admin/tickets/delete") or \
               request.path.startswith("/admin/tickets/ban") or \
               request.path.startswith("/admin/tickets/unban"):
                return Response(
                    "Unauthorized access - Credentials required",
                    401,
                    {"WWW-Authenticate": 'Basic realm="Admin API Required"'}
                )
            return redirect(f"/admin/login?next={quote(request.path)}")
            
        if request.method in ["POST", "PUT", "PATCH", "DELETE"]:
            is_basic_auth = False
            auth = request.authorization
            if auth and auth.username and auth.password:
                correct_user, correct_pass = get_admin_credentials()
                is_correct_username = safe_compare_digest(auth.username, correct_user)
                is_correct_password = safe_compare_digest(auth.password, correct_pass)
                if is_correct_username and is_correct_password:
                    is_basic_auth = True

            if not is_basic_auth:
                if not _is_same_origin_request(request):
                    return jsonify({"detail": "CSRF verification failed - Same origin required"}), 403
                
        return f(username, *args, **kwargs)
    return decorated

def admin_panel_identity(username: str) -> dict:
    """Who is using the admin panel: shown in the panel and stored as the author of what they change."""
    discord_id = ""
    name = username
    picture = None
    if has_request_context():
        discord_id = str(session.get("discord_id") or "")
        discord_user = session.get("discord_user") or {}
        name = discord_user.get("global_name") or session.get("username") or username
        picture = discord_user.get("avatar_url")
    if discord_id and not picture:
        info = load_admins().get("admins", {}).get(discord_id) or {}
        picture = info.get("avatar_url")
        name = info.get("display_name") or name
    return {"id": discord_id or str(username), "discord_id": discord_id or None, "name": name, "picture": picture}

def get_next_ticket_id(data: dict) -> int:
    """
    Computes the next unique ticket ID ensuring IDs never overlap,
    even if tickets have been deleted.
    """
    used_ids = set()
    for s in data.get("suggestions", []):
        if isinstance(s.get("id"), int):
            used_ids.add(s["id"])

    for d in data.get("deleted_tickets", []):
        if isinstance(d, dict) and isinstance(d.get("id"), int):
            used_ids.add(d["id"])
        elif isinstance(d, int):
            used_ids.add(d)

    for d_id in data.get("deleted_ticket_ids", []):
        if isinstance(d_id, int):
            used_ids.add(d_id)

    last_id = data.get("last_ticket_id", 0)
    highest = max(used_ids) if used_ids else 0
    new_id = max(highest, last_id) + 1
    data["last_ticket_id"] = new_id
    return new_id

try:
    start_bot_thread(
        load_suggestions=load_suggestions,
        save_suggestions=save_suggestions,
        load_admins=load_admins,
        is_website_admin=lambda d_id: discord_admin_has_permission(d_id, "suggestions"),
        is_any_website_admin=is_website_admin_discord_id,
        broadcast_dashboard=lambda: broadcast_update("dashboard"),
        broadcast_ticket_update=broadcast_ticket_update,
        get_servers_data=lambda public_only=True: get_public_servers_payload(public_only=public_only),
    )
except Exception as e:
    logger.warning(f"[Discord Bot] Failed to initialize bot from bot.py: {e}")

try:
    import bot_features
    import admin_features

    bot_features.configure(
        is_admin=is_website_admin_discord_id,
        has_section=discord_admin_has_permission,
        is_owner=lambda d_id: bool(d_id) and str(d_id) in get_root_discord_ids(),
        site_url=os.environ.get("SERVER_BASE_URL", "").strip() or None,
    )
    admin_features.init_app(
        app,
        get_user=get_authenticated_user,
        has_permission=has_permission,
        is_root=is_root_user,
        identity=admin_panel_identity,
        host_url=lambda: get_host_url(request),
        load_admins=load_admins,
        report_error=report_error_to_discord,
        alerts_configured=lambda: bool(os.environ.get("DISCORD_BOT_TOKEN", "").strip()),
        log_audit=lambda u, act, cat, desc, target=None, details=None: log_audit_event(
            action=act, category=cat, description=desc, target=target, details=details, username=u
        ),
    )
except Exception as e:
    logger.error(f"[Admin Panel] Failed to load the Discord bot sections: {e}", exc_info=True)

def load_contact_messages():
    if not os.path.exists(CONTACT_MESSAGES_FILE):
        return {"messages": []}
    with open(CONTACT_MESSAGES_FILE, "r", encoding="utf-8") as f:
        try:
            return json.load(f)
        except Exception:
            return {"messages": []}

def save_contact_messages(data):
    with open(CONTACT_MESSAGES_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4)

def get_public_suggestions():
    return get_public_tickets()

def get_public_tickets():
    is_admin = False
    current_discord_id = None
    if has_request_context():
        try:
            is_admin = bool(session.get("admin_logged_in"))
            discord_user = session.get("discord_user") or {}
            current_discord_id = str(discord_user.get("id") or "")
        except Exception:
            pass
    return core.get_public_tickets(is_admin=is_admin, current_discord_id=current_discord_id)

_crashes_lock = threading.RLock()

def load_crashes():
    with _crashes_lock:
        if not os.path.exists(CRASHES_FILE):
            return {"crashes": [], "discord_bundles": {}}
        with open(CRASHES_FILE, "r", encoding="utf-8") as f:
            try:
                data = json.load(f)
                if not isinstance(data, dict):
                    return {"crashes": [], "discord_bundles": {}}
                data.setdefault("crashes", [])
                data.setdefault("discord_bundles", {})
                return data
            except Exception:
                return {"crashes": [], "discord_bundles": {}}

def save_crashes(data):
    with _crashes_lock:
        with open(CRASHES_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4)

def load_banned_ips():
    return core.load_banned_ips_data()

def save_banned_ips(data):
    core.save_banned_ips_data(data)

def is_ip_banned(ip: str) -> bool:
    return core.match_ip_ban(ip) is not None

class SuggestionPayload(BaseModel):
    name: str = Field(default="", max_length=50)
    suggestion: str = Field(default="", max_length=4000)
    description: str = Field(default="", max_length=4000)
    title: str = Field(default="", max_length=150)
    type: str = Field(default="suggestion", max_length=50)
    anonymous: bool = Field(default=False)
    target: str = Field(default="overlay", max_length=50)
    is_server_checker: bool = Field(default=False)

class TicketPayload(BaseModel):
    type: str = Field(default="suggestion", max_length=50)
    title: str = Field(default="", max_length=150)
    suggestion: str = Field(default="", max_length=4000)
    description: str = Field(default="", max_length=4000)
    name: str = Field(default="", max_length=50)
    anonymous: bool = Field(default=False)
    target: str = Field(default="overlay", max_length=50)
    is_server_checker: bool = Field(default=False)
    media_urls: list[str] = Field(default_factory=list)

class TicketMessagePayload(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    media_urls: list[str] = Field(default_factory=list)

class CrashPayload(BaseModel):
    version: str = Field(..., max_length=20)
    traceback: str = Field(..., max_length=20000)
    log_data: str = Field(default="", max_length=50000)
    os_info: str = Field(default="Unknown OS", max_length=100)
    build_origin: str = Field(default="", max_length=64)

class DeleteCrashPayload(BaseModel):
    id: int | None = None
    ids: list[int] | None = None

class CrashStatusPayload(BaseModel):
    id: int | None = None
    ids: list[int] | None = None
    status: str

class StatusUpdatePayload(BaseModel):
    id: int
    status: str
    resolved_version: str | None = Field(default=None, max_length=64)

class CommentPayload(BaseModel):
    id: int
    comment: str = Field(default="", max_length=2000)

class DeleteSuggestionPayload(BaseModel):
    id: int

class BanPayload(BaseModel):
    ip: str
    duration_minutes: int | None = None  # None for permanent
    reason: str

class UnbanPayload(BaseModel):
    ip: str

class ServerPersistPayload(BaseModel):
    job_id: str
    persistent: bool
    note: str = ""

@app.route("/", methods=["GET"])
def root():
    release = get_github_latest_release()
    return render_template(
        "index.html",
        latest_version=release.get("version", "2.0.5"),
        release_date=release.get("release_date", "2026-09-23"),
        release_notes=release.get("notes", "No release notes available.")
    )

@app.route("/favicon.png")
def favicon_png():
    return send_from_directory(
        os.path.join(app.root_path, "static"),
        "favicon.png",
        mimetype="image/png"
    )

@app.route("/favicon.ico")
def favicon():
    return send_from_directory(
        os.path.join(app.root_path, "static"),
        "favicon.ico",
        mimetype="image/vnd.microsoft.icon"
    )

@app.route("/robots.txt", methods=["GET"])
def robots_txt():
    body = (
        "User-agent: *\n"
        "Allow: /\n"
        "Disallow: /admin\n"
        "Disallow: /api/admin/\n"
        "Disallow: /auth/\n\n"
        "User-agent: Googlebot\n"
        "Allow: /\n\n"
        "Sitemap: https://rbwr.hotment.dev/sitemap.xml\n"
    )
    return Response(body, mimetype="text/plain; charset=utf-8")

def _get_file_lastmod_iso(*paths: str) -> str:
    latest_mtime = 0.0
    for p in paths:
        if not p or not os.path.exists(p):
            continue
        try:
            if os.path.isdir(p):
                for entry in os.scandir(p):
                    if entry.is_file():
                        mt = entry.stat().st_mtime
                        if mt > latest_mtime:
                            latest_mtime = mt
            else:
                mt = os.path.getmtime(p)
                if mt > latest_mtime:
                    latest_mtime = mt
        except Exception:
            pass
    if latest_mtime > 0:
        return datetime.fromtimestamp(latest_mtime, tz=timezone.utc).strftime("%Y-%m-%d")
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")

@app.route("/sitemap.xml", methods=["GET"])
def sitemap_xml():
    base_url = "https://rbwr.hotment.dev"

    pages = [
        {
            "loc": f"{base_url}/",
            "lastmod": _get_file_lastmod_iso(
                os.path.join(TEMPLATES_DIR, "index.html"),
                os.path.join(TEMPLATES_DIR, "base.html"),
            ),
        },
        {
            "loc": f"{base_url}/calculator",
            "lastmod": _get_file_lastmod_iso(os.path.join(TEMPLATES_DIR, "calculator.html")),
        },
        {
            "loc": f"{base_url}/points",
            "lastmod": _get_file_lastmod_iso(os.path.join(TEMPLATES_DIR, "points.html")),
        },
        {
            "loc": f"{base_url}/servers",
            "lastmod": _get_file_lastmod_iso(
                os.path.join(TEMPLATES_DIR, "servers.html"),
                os.path.join(DATA_DIR, "servers.json"),
            ),
        },
        {
            "loc": f"{base_url}/operator-tablet",
            "lastmod": _get_file_lastmod_iso(os.path.join(TEMPLATES_DIR, "operator_tablet.html")),
        },
        {
            "loc": f"{base_url}/points-graph",
            "lastmod": _get_file_lastmod_iso(os.path.join(TEMPLATES_DIR, "local_viewer.html")),
        },
        {
            "loc": f"{base_url}/archives",
            "lastmod": _get_file_lastmod_iso(
                os.path.join(TEMPLATES_DIR, "archives.html"),
                ARCHIVES_DIR,
            ),
        },
        {
            "loc": f"{base_url}/tickets",
            "lastmod": _get_file_lastmod_iso(
                os.path.join(TEMPLATES_DIR, "tickets.html"),
                SUGGESTIONS_FILE,
            ),
        },
        {
            "loc": f"{base_url}/contact",
            "lastmod": _get_file_lastmod_iso(os.path.join(TEMPLATES_DIR, "contact.html")),
        },
        {
            "loc": f"{base_url}/privacy",
            "lastmod": _get_file_lastmod_iso(os.path.join(TEMPLATES_DIR, "privacy.html")),
        },
        {
            "loc": f"{base_url}/terms",
            "lastmod": _get_file_lastmod_iso(os.path.join(TEMPLATES_DIR, "terms.html")),
        },
        {
            "loc": f"{base_url}/credits",
            "lastmod": _get_file_lastmod_iso(os.path.join(TEMPLATES_DIR, "credits.html"), credits_store.CREDITS_FILE),
        },
    ]

    xml_lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for p in pages:
        xml_lines.append("  <url>")
        xml_lines.append(f"    <loc>{p['loc']}</loc>")
        xml_lines.append(f"    <lastmod>{p['lastmod']}</lastmod>")
        xml_lines.append("  </url>")
    xml_lines.append("</urlset>")

    xml_content = "\n".join(xml_lines).replace("\u00a0", " ")
    return Response(xml_content, mimetype="application/xml; charset=utf-8")

@app.route("/calculator", methods=["GET"])
def calculator_page():
    return render_template("calculator.html")

@app.route("/points", methods=["GET"])
def points_page():
    return render_template("points.html")

@app.route("/points-graph", methods=["GET"])
def local_viewer_page():
    return render_template("local_viewer.html")

@app.route("/operator-tablet", methods=["GET"])
def operator_tablet_page():
    return render_template("operator_tablet.html")

@app.route("/privacy", methods=["GET"])
def privacy_page():
    privacy_file = os.path.join(TEMPLATES_DIR, "privacy.html")
    if os.path.exists(privacy_file):
        mtime = os.path.getmtime(privacy_file)
        last_updated = datetime.fromtimestamp(mtime, tz=timezone.utc).strftime("%B %d, %Y")
    else:
        last_updated = datetime.now(timezone.utc).strftime("%B %d, %Y")
    return render_template("privacy.html", last_updated=last_updated)

@app.route("/terms", methods=["GET"])
def terms_page():
    terms_file = os.path.join(TEMPLATES_DIR, "terms.html")
    if os.path.exists(terms_file):
        mtime = os.path.getmtime(terms_file)
        last_updated = datetime.fromtimestamp(mtime, tz=timezone.utc).strftime("%B %d, %Y")
    else:
        last_updated = datetime.now(timezone.utc).strftime("%B %d, %Y")
    return render_template("terms.html", last_updated=last_updated)

@app.route("/contact", methods=["GET"])
def contact_page():
    return render_template("contact.html")

@app.route("/credits", methods=["GET"])
def credits_page():
    return render_template("credits.html", people=credits_store.load_people())

def get_discord_invite_url() -> str:
    raw = (os.environ.get("DISCORD_INVITE_CODE") or "4eUQQcuv87").strip()
    code = re.sub(r"^(?:https?://)?(?:www\.)?(?:discord\.gg|discord\.com/invite)/", "", raw, flags=re.IGNORECASE).strip("/")
    code = code or "4eUQQcuv87"
    return f"https://discord.gg/{code}"

@app.route("/discord", methods=["GET"])
@app.route("/discord/", methods=["GET"])
def discord_invite_redirect():
    resp = redirect(get_discord_invite_url(), code=302)
    resp.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    resp.headers["Pragma"] = "no-cache"
    return resp

@app.errorhandler(404)
def page_not_found(e):
    if request.path.startswith("/api/") or request.headers.get("Accept") == "application/json":
        return jsonify({"detail": "Not found", "status": 404}), 404
    return render_template("404.html"), 404

@app.errorhandler(Exception)
def handle_unhandled_exception(e):
    if isinstance(e, HTTPException) and e.code and e.code < 500:
        return e

    req_method = getattr(request, "method", "UNKNOWN")
    req_path = getattr(request, "path", "UNKNOWN")
    req_url = getattr(request, "url", "UNKNOWN")

    client_ip = get_client_ip()

    user_info = "Anonymous"
    try:
        sess_discord = session.get("discord_user")
        sess_user = session.get("username") or session.get("user")
        if sess_discord and isinstance(sess_discord, dict):
            user_info = f"@{sess_discord.get('username', 'unknown')} (ID: {sess_discord.get('id', 'unknown')})"
        elif sess_user:
            user_info = f"Admin: {sess_user}"
    except Exception:
        pass

    context_info = {
        "Request": f"{req_method} {req_path}",
        "URL": req_url[:200],
        "Client IP": client_ip,
        "User": user_info,
        "User-Agent": request.headers.get("User-Agent", "Unknown")[:120] if hasattr(request, "headers") else "Unknown",
    }

    try:
        if hasattr(request, "args") and request.args:
            sanitized_args = {}
            for k, v in request.args.items():
                if any(s in k.lower() for s in ["pass", "token", "secret", "auth", "key", "cookie"]):
                    sanitized_args[k] = "[REDACTED]"
                else:
                    sanitized_args[k] = v[:100] if isinstance(v, str) else v
            context_info["Query Params"] = json.dumps(sanitized_args)[:300]
    except Exception:
        pass

    tb_str = traceback.format_exc()
    logger.error(f"[Website Exception] {req_method} {req_path} encountered unhandled exception: {e}", exc_info=True)

    try:
        report_error_to_discord(
            origin=f"Website ({req_method} {req_path})",
            error=e,
            traceback_str=tb_str,
            context_info=context_info,
        )
    except Exception as dispatch_err:
        logger.error(f"[Website Exception] Failed to send error alert to Discord: {dispatch_err}")

    if req_path.startswith("/api/") or (hasattr(request, "headers") and request.headers.get("Accept") == "application/json"):
        return jsonify({"detail": "Internal server error", "status": 500}), 500

    try:
        return render_template("500.html"), 500
    except Exception:
        return (
            "<!DOCTYPE html><html><head><title>500 Internal Server Error</title></head>"
            "<body style='font-family:sans-serif;background:#0f172a;color:#f8fafc;padding:40px;text-align:center;'>"
            "<h1>500 - Internal Server Error</h1><p>An unexpected error occurred. The incident has been recorded and reported.</p>"
            "<a href='/' style='color:#38bdf8;'>Return to Home</a></body></html>"
        ), 500

@app.route("/contact", methods=["POST"])
def submit_contact_message():
    ip = get_client_ip()

    if is_ip_banned(ip):
        return jsonify({"detail": "Access restricted. Your IP is banned."}), 403

    ip_hash = hashlib.sha256(ip.encode('utf-8')).hexdigest()
    ban_data = load_banned_ips()
    if ip_hash in ban_data.get("banned", {}):
        return jsonify({"detail": "Access restricted."}), 403

    payload = request.get_json() or {}
    if not isinstance(payload, dict):
        return jsonify({"detail": "Invalid request body."}), 400

    if not is_session_authenticated():
        captcha_ok, captcha_err = verify_turnstile_token(extract_turnstile_token(payload), ip)
        if not captcha_ok:
            return jsonify({"detail": captcha_err}), 400

    message_text = str(payload.get("message", "")).strip()
    if not message_text:
        return jsonify({"detail": "Message body cannot be empty."}), 400

    if len(message_text) > 2000:
        return jsonify({"detail": "Message text exceeds maximum length of 2000 characters."}), 400

    name = str(payload.get("name", "")).strip() or "Anonymous"
    contact_info = str(payload.get("contact_info", "")).strip() or "N/A"
    subject = str(payload.get("subject", "")).strip() or "General Inquiry"

    contact_data = load_contact_messages()
    messages = contact_data.get("messages", [])
    now_dt = datetime.now(timezone.utc)
    one_hour_ago = now_dt - timedelta(hours=1)
    
    recent_count = 0
    for m in messages:
        if m.get("ip_hash") == ip_hash:
            try:
                m_dt = datetime.fromisoformat(m.get("timestamp"))
                if m_dt > one_hour_ago:
                    recent_count += 1
            except Exception:
                pass
                
    if recent_count >= 5:
        return jsonify({"detail": "Rate limit exceeded. Please wait before sending another message."}), 429

    msg_id = secrets.token_hex(8)
    new_msg = {
        "id": msg_id,
        "timestamp": now_dt.isoformat(),
        "name": name[:60],
        "contact_info": contact_info[:100],
        "subject": subject[:50],
        "message": message_text,
        "ip_hash": ip_hash,
        "read": False
    }

    messages.append(new_msg)
    save_contact_messages({"messages": messages})
    broadcast_update("dashboard")

    return jsonify({"success": True, "id": msg_id})

# ==============================================================================
# RBWR Server Checker Background Worker (logic lives in server/core.py)
# ==============================================================================

def server_checker_worker():
    time.sleep(2)
    try:
        core.compress_finalized_archives()
    except Exception as e:
        logger.error(f"Error in initial archive compression: {e}")
    while True:
        pulled = False
        try:
            pulled = bool(core.pull_server_checker_data())
        except Exception as e:
            logger.error(f"Error in server_checker_worker: {e}")

        backoff_rem = core._get_upstream_backoff_remaining()
        if not pulled and backoff_rem > 0:
            sleep_seconds = max(1.0, backoff_rem)
        else:
            sleep_seconds = max(60.0, backoff_rem)
        time.sleep(sleep_seconds)

_sc_worker_thread = None
_sc_worker_started = False
_sc_worker_lock = threading.Lock()

def start_server_checker_worker():
    global _sc_worker_started, _sc_worker_thread
    with _sc_worker_lock:
        if _sc_worker_started:
            return

        if os.environ.get("DISABLE_SC_WORKER") == "1":
            return
        if "unittest" in sys.modules:
            return

        is_reloader_active = os.environ.get("WERKZEUG_RUN_MAIN") is not None
        if is_reloader_active and os.environ.get("WERKZEUG_RUN_MAIN") != "true":
            return

        _sc_worker_started = True
        _sc_worker_thread = threading.Thread(target=server_checker_worker, daemon=True, name="SCWorkerThread")
        _sc_worker_thread.start()
        logger.info("Started background server checker worker thread.")

@app.before_request
def ensure_server_checker_worker():
    if not _sc_worker_started:
        start_server_checker_worker()


def _run_ticket_auto_archive_once() -> list[dict]:
    archived = ticket_utils.run_auto_archive_sweep(
        load_fn=load_suggestions,
        save_fn=save_suggestions,
        close_channel_fn=close_discord_ticket_channel,
        broadcast_fn=lambda: broadcast_update("dashboard"),
        no_reply_days=7,
        with_reply_days=30,
    )
    if archived:
        ids = [item["id"] for item in archived]
        logger.info(f"[Auto-Archive] Archived {len(archived)} inactive ticket(s): {ids}")
        try:
            log_audit_event(
                "tickets.auto_archive",
                "tickets",
                f"Auto-archived {len(archived)} inactive completed ticket(s)",
                target="Tickets",
                details={"archived": archived[:100]},
                username="Auto-Archive",
            )
        except Exception:
            pass
    return archived


def ticket_auto_archive_worker():
    time.sleep(90)
    while True:
        try:
            _run_ticket_auto_archive_once()
        except Exception as e:
            logger.error(f"[Auto-Archive] Sweep error: {e}")
        time.sleep(1800)


_auto_archive_thread = None
_auto_archive_started = False
_auto_archive_lock = threading.Lock()


def start_ticket_auto_archive_worker():
    global _auto_archive_started, _auto_archive_thread
    with _auto_archive_lock:
        if _auto_archive_started:
            return
        if os.environ.get("DISABLE_AUTO_ARCHIVE_WORKER") == "1" or "unittest" in sys.modules:
            return
        is_reloader_active = os.environ.get("WERKZEUG_RUN_MAIN") is not None
        if is_reloader_active and os.environ.get("WERKZEUG_RUN_MAIN") != "true":
            return
        _auto_archive_started = True
        _auto_archive_thread = threading.Thread(
            target=ticket_auto_archive_worker,
            daemon=True,
            name="TicketAutoArchiveThread",
        )
        _auto_archive_thread.start()
        logger.info("Started background ticket auto-archive worker thread (7d no-reply / 30d with-reply).")


@app.before_request
def ensure_ticket_auto_archive_worker():
    if not _auto_archive_started:
        start_ticket_auto_archive_worker()

@app.route("/servers", methods=["GET"])
def servers_page():
    query = (request.args.get("q") or request.args.get("search") or request.args.get("jobId") or "").strip()
    servers_data = get_sc_data("servers.json")
    global_data = get_sc_data("global.json")
    global_payload = build_global_chart_payload(global_data)
    server_cards = build_server_cards(servers_data, search_query=query)
    
    return render_template(
        "servers.html",
        servers=server_cards,
        charts=global_payload.get("charts", [])
    )

@app.route("/servers/", methods=["GET"])
def servers_trailing_slash_redirect():
    qs = f"?{request.query_string.decode('utf-8')}" if request.query_string else ""
    return redirect(f"/servers{qs}")

@app.route("/servers/<job_id>", methods=["GET"])
def server_detail_page(job_id):
    servers_data = get_sc_data("servers.json")
    snapshots = servers_data.get(job_id) if servers_data else None
    is_archived = False

    if snapshots is None:
        if core._sc_latest_data:
            for s in core._sc_latest_data.get('data', {}).get('servers', []):
                if s.get('jobId') == job_id:
                    snapshots = {s.get('lastHeartbeat', datetime.now(timezone.utc).isoformat()): s.get('state', {})}
                    break
                    
    if snapshots is None:
        matched_jid, archived_snaps = get_archived_server_snapshots(job_id)
        if matched_jid and archived_snaps:
            job_id = matched_jid
            snapshots = archived_snaps
            is_archived = True

    if snapshots is None:
        return redirect("/servers")

    try:
        payload = build_chart_payload(job_id, snapshots)
    except Exception as e:
        logger.error(f"Error building chart payload for {job_id}: {e}")
        return redirect("/servers")

    server = None
    if core._sc_latest_data and not is_archived:
        for s in core._sc_latest_data.get('data', {}).get('servers', []):
            if s.get('jobId') == job_id:
                server = s
                break

    if server and isinstance(server.get('state'), dict):
        live_ts = server.get('lastHeartbeat') or datetime.now(timezone.utc).isoformat()
        live_sec_ago = convert_ISO_to_secs(live_ts)
        markers_list = payload.setdefault("incident_markers", [])
        for unit_num in (1, 2):
            live_u = server['state'].get(f"Unit{unit_num}")
            if not isinstance(live_u, dict):
                continue
            for kind, is_active, reason_key, label_suffix in (
                ("scram", bool(live_u.get("Reactor Scram State") or live_u.get("SCRAM")), "SCRAMreason", "SCRAM"),
                ("turbine_trip", bool(live_u.get("TurbineTrip") or live_u.get("Turbine Trip")), "TRIPreason", "TRIP"),
            ):
                if not is_active:
                    continue
                already_present = any(
                    m.get("unit") == unit_num and m.get("kind") == kind and abs(float(m.get("x", 0)) - live_sec_ago) <= 120
                    for m in markers_list
                )
                if not already_present:
                    raw_reason = str(live_u.get(reason_key) or "").strip()
                    if raw_reason.lower() in ("", "none", "no reason given", "n/a", "null"):
                        raw_reason = ""
                    markers_list.append({
                        "x": live_sec_ago,
                        "timestamp": live_ts,
                        "unit": unit_num,
                        "kind": kind,
                        "label": f"U{unit_num} {label_suffix}",
                        "reason": raw_reason,
                    })

    persistent_data = load_persistent_servers()
    is_persistent = job_id in persistent_data.get("persistent", {})

    valid_detail_ts = [k for k in safe_dict_keys(snapshots) if not k.startswith('_')] if isinstance(snapshots, dict) else []
    latest_ts = max(valid_detail_ts) if valid_detail_ts else None
    latest_state = snapshots.get(latest_ts, {}) if latest_ts else {}
    age_sec = convert_ISO_to_secs(latest_ts) if latest_ts else 0

    if isinstance(server, dict) and server.get("isPrivate") is not None:
        is_private = bool(server.get("isPrivate"))
    else:
        is_private = get_server_visibility(job_id, snapshots, latest_state, is_active=(age_sec <= core.SERVER_HEARTBEAT_ACTIVE_THRESHOLD_SECONDS and not is_archived))
    is_historical = is_server_historical(job_id, snapshots, latest_state, is_private=is_private, age_sec=age_sec) or is_archived

    meta = (snapshots.get("_meta") or core._sc_server_meta.get(job_id, {})) if isinstance(snapshots, dict) else (core._sc_server_meta.get(job_id, {}) or {})
    raw_owner = (
        meta.get("privateServerOwnerId")
        or (latest_state.get("privateServerOwnerId") if isinstance(latest_state, dict) else None)
        or (server.get("privateServerOwnerId") if isinstance(server, dict) else None)
    ) if is_private else None
    private_server_owner_id = raw_owner if raw_owner not in (None, "", "private", "None", "null") else None

    if is_private:
        player_count = None
        max_players = None
    else:
        player_count = get_server_player_count(job_id, snapshots, latest_state, is_private=False)
        max_players = 12 if player_count is not None else None
    is_admin = bool(get_authenticated_user())

    first_ts = min(valid_detail_ts) if valid_detail_ts else None
    uptime_sec = get_server_uptime_seconds(snapshots, is_historical, age_sec)
    uptime_str = format_uptime_duration(uptime_sec)
    server_top_score = calculate_server_top_score(snapshots)

    if not server:
        latest_st = latest_state if isinstance(latest_state, dict) else {}
        unit1_st = latest_st.get("Unit1", {})
        if not isinstance(unit1_st, dict):
            unit1_st = {}
        unit2_st = latest_st.get("Unit2", {})
        if not isinstance(unit2_st, dict):
            unit2_st = {}

        raw_u1_dem = unit1_st.get("DemandU1") if unit1_st.get("DemandU1") is not None else unit1_st.get("NextDemandU1")
        raw_u2_dem = unit2_st.get("DemandU2") if unit2_st.get("DemandU2") is not None else unit2_st.get("NextDemandU2")
        u1_dem = safe_float(raw_u1_dem, None)
        u2_dem = safe_float(raw_u2_dem, None)

        raw_next1 = unit1_st.get("NextDemandU1") if unit1_st.get("NextDemandU1") is not None else raw_u1_dem
        raw_next2 = unit2_st.get("NextDemandU2") if unit2_st.get("NextDemandU2") is not None else raw_u2_dem
        dmand_next1 = safe_float(raw_next1, None)
        dmand_next2 = safe_float(raw_next2, None)

        if dmand_next1 is not None and dmand_next2 is not None:
            next_demand = round(dmand_next1 + dmand_next2, 2)
        elif dmand_next1 is not None:
            next_demand = round(dmand_next1, 2)
        elif dmand_next2 is not None:
            next_demand = round(dmand_next2, 2)
        else:
            next_demand = None

        pts_info = calculate_server_points_rate(unit1_st, unit2_st, job_id=job_id, latest_state=latest_st)
        clean_snaps = {k: v for k, v in snapshots.items() if not str(k).startswith("_")} if isinstance(snapshots, dict) else {}
        fuel_eval_dict = evaluate_server_fuel(clean_snaps).to_dict() if clean_snaps else {}
        misc_st = latest_st.get("Misc") if isinstance(latest_st.get("Misc"), dict) else {}
        if not misc_st and latest_st.get("Total points/second") is not None:
            misc_st = {"Total points/second": latest_st.get("Total points/second")}

        summary = {
            "is_private": is_private,
            "privateServerOwnerId": private_server_owner_id,
            "is_persistent": is_persistent,
            "is_historical": is_historical,
            "is_archived": is_archived,
            "is_admin": is_admin,
            "player_count": player_count,
            "max_players": max_players,
            "first_timestamp": first_ts,
            "uptime_seconds": uptime_sec,
            "uptime_str": uptime_str,
            "top_score": server_top_score,
            "time_to_next_demand": max(0.0, safe_float(unit1_st.get("Demand Time Left", 0), 0.0)),
            "next_demand": next_demand if next_demand is not None else "N/A",
            "next_demand_formatted": format_total_demand(raw_next1, raw_next2),
            "dmandU1": u1_dem if u1_dem is not None else "N/A",
            "dmandU2": u2_dem if u2_dem is not None else "N/A",
            "dmand_next1": dmand_next1 if dmand_next1 is not None else "N/A",
            "dmand_next2": dmand_next2 if dmand_next2 is not None else "N/A",
            "dmandU1_formatted": format_demand_value(raw_u1_dem),
            "dmandU2_formatted": format_demand_value(raw_u2_dem),
            "dmand_next1_formatted": format_demand_value(raw_next1),
            "dmand_next2_formatted": format_demand_value(raw_next2),
            "u1_running": pts_info["u1_running"],
            "u2_running": pts_info["u2_running"],
            "u1_aprm": pts_info["u1_aprm"],
            "u2_aprm": pts_info["u2_aprm"],
            "u1_output_mw": round(get_unit_output_mw(unit1_st), 1),
            "u2_output_mw": round(get_unit_output_mw(unit2_st), 1),
            "points_rate": pts_info["points_rate"],
            "points_rate_str": pts_info["points_rate_str"],
            "u1_rate": pts_info["u1_rate"],
            "u2_rate": pts_info["u2_rate"],
            "demand_rate": pts_info["demand_rate"],
            "last_refreshed": latest_ts or datetime.now(timezone.utc).isoformat(),
            "latest_unit1": _sanitize_debug_json(unit1_st),
            "latest_unit2": _sanitize_debug_json(unit2_st),
            "latest_misc": _sanitize_debug_json(misc_st),
            "fuel_assessment": _sanitize_debug_json(fuel_eval_dict),
        }
        return render_template("server_detail.html", **payload, **summary)

    unit1_state = server.get('state', {}).get('Unit1', {})
    if not isinstance(unit1_state, dict):
        unit1_state = {}
    unit2_state = server.get('state', {}).get('Unit2', {})
    if not isinstance(unit2_state, dict):
        unit2_state = {}
    server_misc = (server.get('state', {}).get('Misc') or {}) if isinstance(server.get('state'), dict) else {}
    server_tot_pps = server_misc.get('Total points/second')
    pts_info = calculate_server_points_rate(unit1_state, unit2_state, job_id=job_id, total_pps=server_tot_pps, latest_state=server.get('state', {}))

    dmand_left_data = safe_float(unit1_state.get('Demand Time Left', 0), 0.0)
    raw_u1_live = unit1_state.get('DemandU1')
    raw_u2_live = unit2_state.get('DemandU2')
    u1_live_dem = safe_float(raw_u1_live, None)
    u2_live_dem = safe_float(raw_u2_live, None)

    raw_next1 = unit1_state.get('NextDemandU1') if unit1_state.get('NextDemandU1') is not None else raw_u1_live
    raw_next2 = unit2_state.get('NextDemandU2') if unit2_state.get('NextDemandU2') is not None else raw_u2_live
    dmand_next1 = safe_float(raw_next1, None)
    dmand_next2 = safe_float(raw_next2, None)

    if dmand_next1 is not None and dmand_next2 is not None:
        next_demand = round(dmand_next1 + dmand_next2, 2)
    elif dmand_next1 is not None:
        next_demand = round(dmand_next1, 2)
    elif dmand_next2 is not None:
        next_demand = round(dmand_next2, 2)
    else:
        next_demand = None

    try:
        hb_ts = server.get('lastHeartbeat', '')
        elapsed = time.time() - datetime.fromisoformat(hb_ts.replace("Z", "+00:00")).timestamp()
    except Exception:
        elapsed = 0

    dmand_left = max(0.0, dmand_left_data - elapsed)
    clean_snaps = {k: v for k, v in snapshots.items() if not str(k).startswith("_")} if isinstance(snapshots, dict) else {}
    fuel_eval_dict = evaluate_server_fuel(clean_snaps).to_dict() if clean_snaps else {}

    summary = {
        "is_private": is_private,
        "privateServerOwnerId": private_server_owner_id,
        "is_persistent": is_persistent,
        "is_historical": is_historical,
        "is_archived": is_archived,
        "is_admin": is_admin,
        "player_count": player_count,
        "max_players": max_players,
        "first_timestamp": first_ts,
        "uptime_seconds": uptime_sec,
        "uptime_str": uptime_str,
        "top_score": server_top_score,
        "time_to_next_demand": dmand_left,
        "next_demand": next_demand if next_demand is not None else "N/A",
        "next_demand_formatted": format_total_demand(raw_next1, raw_next2),
        "dmandU1": u1_live_dem if u1_live_dem is not None else "N/A",
        "dmandU2": u2_live_dem if u2_live_dem is not None else "N/A",
        "dmand_next1": dmand_next1 if dmand_next1 is not None else "N/A",
        "dmand_next2": dmand_next2 if dmand_next2 is not None else "N/A",
        "dmandU1_formatted": format_demand_value(raw_u1_live),
        "dmandU2_formatted": format_demand_value(raw_u2_live),
        "dmand_next1_formatted": format_demand_value(raw_next1),
        "dmand_next2_formatted": format_demand_value(raw_next2),
        "u1_running": pts_info["u1_running"],
        "u2_running": pts_info["u2_running"],
        "u1_aprm": pts_info["u1_aprm"],
        "u2_aprm": pts_info["u2_aprm"],
        "u1_output_mw": round(get_unit_output_mw(unit1_state), 1),
        "u2_output_mw": round(get_unit_output_mw(unit2_state), 1),
        "points_rate": pts_info["points_rate"],
        "points_rate_str": pts_info["points_rate_str"],
        "u1_rate": pts_info["u1_rate"],
        "u2_rate": pts_info["u2_rate"],
        "demand_rate": pts_info["demand_rate"],
        "last_refreshed": server.get('lastHeartbeat') or latest_ts or datetime.now(timezone.utc).isoformat(),
        "latest_unit1": _sanitize_debug_json(unit1_state),
        "latest_unit2": _sanitize_debug_json(unit2_state),
        "latest_misc": _sanitize_debug_json(server_misc),
        "fuel_assessment": _sanitize_debug_json(fuel_eval_dict),
    }

    return render_template("server_detail.html", **payload, **summary)

@app.route("/servers/cards/active", methods=["GET"])
def get_active_servers_cards():
    query = (request.args.get("q") or request.args.get("search") or request.args.get("jobId") or "").strip()
    servers_data = get_sc_data("servers.json") or {}
    global_data = get_sc_data("global.json") or {}
    global_payload = build_global_chart_payload(global_data)
    server_cards = build_server_cards(servers_data, search_query=query)

    cards_html = "".join(
        render_template("_server_card.html", server=c)
        for c in server_cards
    )

    return jsonify({
        "success": True,
        "total": len(server_cards),
        "cards_html": cards_html,
        "charts": global_payload.get("charts", [])
    })

@app.route("/servers/cards/lookup", methods=["GET"])
def lookup_server_card():
    query = (request.args.get("q") or request.args.get("search") or request.args.get("jobId") or "").strip()
    if not query:
        return jsonify({"success": True, "found": False, "message": "Query parameter 'q' is required."})

    servers_data = get_sc_data("servers.json") or {}
    matched_cards = build_server_cards(servers_data, search_query=query)
    target_card = None
    for card in matched_cards:
        if is_exact_job_or_server_id_match(query, card.get("job_id", "")):
            target_card = card
            break

    if not target_card:
        archived_jid, archived_snaps = get_archived_server_snapshots(query)
        if archived_jid and archived_snaps:
            archived_cards = build_server_cards({archived_jid: archived_snaps}, search_query=query, is_archived=True)
            if archived_cards:
                target_card = archived_cards[0]

    if not target_card:
        return jsonify({"success": True, "found": False})

    card_html = render_template("_server_card.html", server=target_card)
    return jsonify({
        "success": True,
        "found": True,
        "server": target_card,
        "card_html": card_html
    })

@app.route("/servers/cards/historical", methods=["GET"])
def get_historical_servers_cards():
    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 21, type=int)
    if per_page <= 0 or per_page > 100:
        per_page = 21
    if page <= 0:
        page = 1

    query = (request.args.get("q") or request.args.get("search") or request.args.get("jobId") or "").strip().lower()

    servers_data = get_sc_data("servers.json")
    if not servers_data:
        return jsonify({
            "success": True,
            "servers": [],
            "total": 0,
            "page": page,
            "per_page": per_page,
            "total_pages": 0,
            "cards_html": ""
        })

    persistent_data = load_persistent_servers()
    persistent_ids = set(persistent_data.get("persistent", {}).keys())

    base_cards = get_historical_cards_base(servers_data, persistent_ids)

    if query:
        clean_q = query.replace("-", "")
        historical_cards = []
        for c in base_cards:
            job_id = c.get("job_id", "")
            short_id = c.get("short_id", "")
            clean_jid = job_id.lower().replace("-", "")
            clean_sid = short_id.lower().replace("-", "")
            matches = (
                query in job_id.lower() or
                (short_id and query in short_id.lower()) or
                (clean_q and clean_q in clean_jid) or
                (clean_sid and clean_q in clean_sid) or
                is_exact_job_or_server_id_match(query, job_id)
            )
            if matches:
                historical_cards.append(c)
    else:
        historical_cards = list(base_cards)

    sort_option = request.args.get("sort", "top_servers").strip().lower()
    sort_historical_cards(historical_cards, sort_option)

    total = len(historical_cards)
    total_pages = (total + per_page - 1) // per_page if total > 0 else 1
    if page > total_pages:
        page = total_pages

    start_idx = (page - 1) * per_page
    end_idx = start_idx + per_page
    page_cards = historical_cards[start_idx:end_idx]

    cards_html = "".join(
        render_template("_server_card.html", server=c)
        for c in page_cards
    )

    return jsonify({
        "success": True,
        "servers": page_cards,
        "total": total,
        "page": page,
        "per_page": per_page,
        "total_pages": total_pages,
        "cards_html": cards_html
    })

@app.route("/archives", methods=["GET"])
def browse_archives_page():
    days_list, summary_stats = get_all_archive_days_info()
    return render_template("archives.html", days=days_list, stats=summary_stats)

@app.route("/archives/", methods=["GET"])
def archives_trailing_slash_redirect():
    qs = f"?{request.query_string.decode('utf-8')}" if request.query_string else ""
    return redirect(f"/archives{qs}")

@app.route("/archives/<date_str>", methods=["GET"])
def view_archive_day_page(date_str):
    date_str = date_str.strip()
    gz_path = os.path.join(ARCHIVES_DIR, f"servers_{date_str}.json.gz")
    json_path = os.path.join(ARCHIVES_DIR, f"servers_{date_str}.json")

    target_rel = None
    is_compressed = False
    filename = None

    if os.path.exists(gz_path):
        target_rel = os.path.join("archives", f"servers_{date_str}.json.gz")
        is_compressed = True
        filename = f"servers_{date_str}.json.gz"
    elif os.path.exists(json_path):
        target_rel = os.path.join("archives", f"servers_{date_str}.json")
        is_compressed = False
        filename = f"servers_{date_str}.json"
    else:
        return redirect("/archives")

    day_data = get_sc_data(target_rel)
    if not isinstance(day_data, dict):
        return redirect("/archives")

    full_path = os.path.join(ARCHIVES_DIR, filename)
    size_bytes = os.path.getsize(full_path) if os.path.exists(full_path) else 0

    try:
        dt = datetime.strptime(date_str, "%Y-%m-%d")
        date_formatted = dt.strftime("%B %d, %Y")
        day_of_week = dt.strftime("%A")
    except Exception:
        date_formatted = date_str
        day_of_week = ""

    server_cards = build_server_cards(day_data, is_archived=True, exact_search_only=False)
    total_snaps = sum(c.get("snapshot_count", 0) for c in server_cards)

    stats = {
        "date": date_str,
        "date_formatted": date_formatted,
        "day_of_week": day_of_week,
        "filename": filename,
        "is_compressed": is_compressed,
        "size_str": format_file_size(size_bytes),
        "total_servers": len(server_cards),
        "total_snapshots": total_snaps
    }

    return render_template(
        "archive_detail.html",
        date=date_str,
        date_formatted=date_formatted,
        day_of_week=day_of_week,
        servers=server_cards,
        stats=stats
    )

@app.route("/tickets", methods=["GET", "POST"])
def tickets_route():
    if request.method == "POST":
        return submit_ticket()
    
    if request.args.get("format") == "json" or request.headers.get("Accept") == "application/json":
        return jsonify({"tickets": get_public_tickets(), "suggestions": get_public_tickets()})
        
    return render_template(
        "tickets.html",
        tickets=get_public_tickets(),
        suggestions=get_public_tickets(),
        discord_user=session.get("discord_user"),
        discord_configured=bool(os.environ.get("DISCORD_CLIENT_ID", "").strip()),
        is_admin=bool(session.get("admin_logged_in"))
    )


@app.route("/tickets/media/resolve", methods=["GET"])
def resolve_ticket_media_url():
    raw_url = (request.args.get("url") or "").strip()
    if not ticket_utils.is_discord_attachment_url(raw_url):
        return jsonify({"detail": "Only Discord CDN attachment URLs can be resolved via this endpoint."}), 400
    refreshed = ticket_utils.refresh_discord_attachment_url(raw_url)
    resp = redirect(refreshed, code=302)
    resp.headers["Cache-Control"] = "private, max-age=300"
    return resp


@app.route("/tickets/<int:ticket_id>/upvote", methods=["POST"])
def toggle_ticket_upvote_api(ticket_id):
    ip = get_client_ip()
    if is_ip_banned(ip):
        return jsonify({"detail": "Your IP is banned from interacting with tickets."}), 403

    discord_user = session.get("discord_user") or {}
    user_discord_id = str(discord_user.get("id") or "").strip()
    if not user_discord_id:
        return jsonify({"detail": "Sign in with Discord to upvote tickets."}), 401

    is_admin = bool(session.get("admin_logged_in"))
    data = load_suggestions()
    target_ticket = next((s for s in data.get("suggestions", []) if s.get("id") == ticket_id), None)
    if not target_ticket or ((target_ticket.get("hidden") or target_ticket.get("archived")) and not is_admin):
        return jsonify({"detail": f"Ticket #{ticket_id} not found."}), 404

    if target_ticket.get("merged_into"):
        return jsonify({
            "detail": f"Ticket #{ticket_id} was merged into #{target_ticket['merged_into']}. Please upvote #{target_ticket['merged_into']} instead.",
            "merged_into": target_ticket["merged_into"],
        }), 400

    upvotes = [str(u) for u in (target_ticket.get("upvotes") or []) if u]
    if user_discord_id in upvotes:
        upvotes = [u for u in upvotes if u != user_discord_id]
        upvoted = False
    else:
        upvotes.append(user_discord_id)
        upvoted = True

    target_ticket["upvotes"] = upvotes
    save_suggestions(data)
    broadcast_update("dashboard")

    return jsonify({
        "success": True,
        "ticket_id": ticket_id,
        "upvoted": upvoted,
        "upvote_count": len(upvotes),
    })


@app.route("/tickets/<int:ticket_id>/transcript", methods=["GET"])
def export_ticket_transcript(ticket_id):
    data = load_suggestions()
    target_ticket = next((s for s in data.get("suggestions", []) if s.get("id") == ticket_id), None)
    if not target_ticket:
        return jsonify({"detail": f"Ticket #{ticket_id} not found."}), 404

    is_admin = bool(session.get("admin_logged_in"))
    if target_ticket.get("hidden") and not is_admin:
        return jsonify({"detail": f"Ticket #{ticket_id} not found."}), 404

    discord_user = session.get("discord_user") or {}
    user_discord_id = str(discord_user.get("id") or "")
    ticket_discord_id = str(target_ticket.get("discord_id") or "")
    follower_ids = {str(f.get("discord_id") or "") for f in (target_ticket.get("followers") or []) if isinstance(f, dict) and f.get("discord_id")}

    is_author = bool(user_discord_id and ticket_discord_id and user_discord_id == ticket_discord_id)
    is_follower = bool(user_discord_id and user_discord_id in follower_ids)
    if not is_admin and not is_author and not is_follower:
        return jsonify({"detail": "Transcript export is restricted to the ticket author, followers, and administrators."}), 403

    fmt = (request.args.get("format") or "txt").strip().lower()
    if fmt == "html":
        body = ticket_utils.generate_ticket_transcript_html(target_ticket)
        return Response(
            body,
            mimetype="text/html; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="ticket-{ticket_id}-transcript.html"'},
        )

    body = ticket_utils.generate_ticket_transcript_txt(target_ticket)
    return Response(
        body,
        mimetype="text/plain; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="ticket-{ticket_id}-transcript.txt"'},
    )

@app.route("/tickets/<int:ticket_id>/messages", methods=["GET"])
def get_ticket_messages_api(ticket_id):
    data = load_suggestions()
    suggestions = data.get("suggestions", [])
    target_ticket = None
    for s in suggestions:
        if s.get("id") == ticket_id:
            target_ticket = s
            break

    if not target_ticket:
        return jsonify({"detail": f"Ticket #{ticket_id} not found."}), 404

    is_admin = bool(session.get("admin_logged_in"))
    if target_ticket.get("hidden") and not is_admin:
        return jsonify({"detail": f"Ticket #{ticket_id} not found."}), 404

    discord_user = session.get("discord_user") or {}
    user_discord_id = str(discord_user.get("id") or "")
    ticket_discord_id = str(target_ticket.get("discord_id") or "")
    follower_ids = {str(f.get("discord_id") or "") for f in (target_ticket.get("followers") or []) if isinstance(f, dict) and f.get("discord_id")}

    is_author = bool(user_discord_id and ticket_discord_id and user_discord_id == ticket_discord_id)
    is_follower = bool(user_discord_id and user_discord_id in follower_ids)

    if not is_admin and not is_author and not is_follower:
        return jsonify({"detail": "Ticket discussions are private between the author and administrators."}), 403

    return jsonify({"ticket_id": ticket_id, "messages": target_ticket.get("messages", [])})


@app.route("/tickets/<int:ticket_id>/messages", methods=["POST"])
def add_ticket_message_api(ticket_id):
    ip = get_client_ip()

    if is_ip_banned(ip):
        return jsonify({"detail": "Your IP is banned from participating in ticket discussions."}), 403
    
    try:
        req_json = request.get_json() or {}
        if not isinstance(req_json, dict):
            return jsonify({"detail": "Invalid request body."}), 400
        payload = TicketMessagePayload(**req_json)
    except ValidationError as e:
        return jsonify({"detail": e.errors()}), 400

    data = load_suggestions()
    suggestions = data.get("suggestions", [])
    target_ticket = None
    for s in suggestions:
        if s.get("id") == ticket_id:
            target_ticket = s
            break

    if not target_ticket:
        return jsonify({"detail": f"Ticket #{ticket_id} not found."}), 404

    is_admin = bool(session.get("admin_logged_in"))
    if target_ticket.get("hidden") and not is_admin:
        return jsonify({"detail": f"Ticket #{ticket_id} not found."}), 404

    discord_user = session.get("discord_user") or {}
    user_discord_id = str(discord_user.get("id") or "")
    ticket_discord_id = str(target_ticket.get("discord_id") or "")
    follower_ids = {str(f.get("discord_id") or "") for f in (target_ticket.get("followers") or []) if isinstance(f, dict) and f.get("discord_id")}

    is_author = bool(user_discord_id and ticket_discord_id and user_discord_id == ticket_discord_id)
    is_follower = bool(user_discord_id and user_discord_id in follower_ids)

    if not is_admin and not is_author and not is_follower:
        return jsonify({"detail": "Only the ticket author, followers, and administrators can post messages in this discussion."}), 403

    msg_text = payload.message.strip()
    msg_media_urls = ticket_utils.sanitize_media_urls(payload.media_urls)
    if not msg_text and not msg_media_urls:
        return jsonify({"detail": "Message content cannot be empty."}), 400
    if not msg_text and msg_media_urls:
        msg_text = "\n".join(msg_media_urls)

    messages = target_ticket.setdefault("messages", [])
    new_msg_id = (max([m.get("id", 0) for m in messages]) if messages else 0) + 1

    if is_admin:
        admin_name = session.get("username") or "Administrator"
        admin_d_id = session.get("discord_id") or ""
        if not admin_d_id:
            if is_root_user(admin_name):
                r_ids = get_root_discord_ids()
                if r_ids:
                    admin_d_id = r_ids[0]
            if not admin_d_id:
                admins_data = load_admins()
                for k, v in admins_data.get("admins", {}).items():
                    if v.get("username") == admin_name or k == admin_name:
                        admin_d_id = v.get("discord_id") or (k if k.isdigit() else "")
                        break
        admin_avatar = discord_user.get("avatar_url") if discord_user else None
        msg_obj = {
            "id": new_msg_id,
            "sender_type": "admin",
            "sender_name": admin_name,
            "sender_discord_id": admin_d_id,
            "sender_avatar": admin_avatar,
            "message": msg_text,
            "media_urls": msg_media_urls,
            "source": "web",
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        log_audit_event("tickets.reply", "tickets", f"Posted admin reply on ticket #{ticket_id}", target=f"Ticket #{ticket_id}", details={"ticket_id": ticket_id, "message_id": new_msg_id}, username=admin_name)
    else:
        author_name = discord_user.get("global_name") or discord_user.get("username") or ("Follower" if is_follower and not is_author else "Author")
        msg_obj = {
            "id": new_msg_id,
            "sender_type": "author",
            "sender_name": author_name,
            "sender_discord_id": user_discord_id,
            "sender_avatar": discord_user.get("avatar_url"),
            "message": msg_text,
            "media_urls": msg_media_urls,
            "source": "web",
            "timestamp": datetime.now(timezone.utc).isoformat()
        }

    messages.append(msg_obj)
    if target_ticket.get("archived"):
        target_ticket["archived"] = False
        target_ticket["reopened_at"] = datetime.now(timezone.utc).isoformat()
    save_suggestions(data)
    broadcast_update("dashboard")

    broadcast_ticket_update(
        ticket_id,
        msg_obj,
        messages,
        target_ticket.get("discord_id"),
        target_ticket.get("anonymous"),
        follower_ids=follower_ids,
        is_hidden=bool(target_ticket.get("hidden", False)),
    )

    if is_admin:
        try:
            notify_ticket_author_dm(
                target_ticket,
                "message",
                {
                    "sender_name": msg_obj.get("sender_name", "Administrator"),
                    "message": msg_text,
                }
            )
        except Exception as dm_err:
            logger.warning(f"[Ticket Message] Failed to notify author via DM: {dm_err}")

    discussion_thread_id = target_ticket.get("discussion_thread_id")

    def _fwd_to_discord(t_id, m_text, s_name, is_adm, current_msg_id, disc_tid):
        try:
            d_id = forward_or_recreate_ticket_reply_to_discord(
                ticket_id=t_id,
                message_text=m_text,
                sender_name=s_name,
                is_admin=is_adm,
                source="web",
                discussion_thread_id=disc_tid,
            )
            if d_id:
                d = load_suggestions()
                for s in d.get("suggestions", []):
                    if s.get("id") == t_id:
                        for m in s.get("messages", []):
                            if m.get("id") == current_msg_id:
                                m["discord_message_id"] = d_id
                                break
                        break
                save_suggestions(d)
        except Exception as ex:
            logger.warning(f"[Disnake Forward] Failed to forward/recreate message in Discord: {ex}")

    fwd_msg_text = msg_text
    if msg_media_urls:
        extra_urls = [u for u in msg_media_urls if u not in fwd_msg_text]
        if extra_urls:
            fwd_msg_text = (fwd_msg_text + "\n" + "\n".join(extra_urls)).strip()

    threading.Thread(
        target=_fwd_to_discord,
        args=(ticket_id, fwd_msg_text, msg_obj.get("sender_name", "User"), is_admin, msg_obj.get("id"), discussion_thread_id),
        daemon=True
    ).start()

    return jsonify({
        "message": "Reply posted successfully.",
        "ticket_id": ticket_id,
        "new_message": msg_obj,
        "messages": messages
    })

@app.route("/tickets/<int:ticket_id>/messages/<int:message_id>", methods=["PATCH", "PUT"])
def edit_ticket_message_api(ticket_id, message_id):
    is_admin = bool(session.get("admin_logged_in"))
    discord_user = session.get("discord_user") or {}
    user_discord_id = str(discord_user.get("id") or "")
    if not is_admin and not user_discord_id:
        return jsonify({"detail": "Authentication required to edit replies."}), 403

    req_json = request.get_json() or {}
    new_text = str(req_json.get("message", "")).strip()
    if not new_text:
        return jsonify({"detail": "Message content cannot be empty."}), 400
    if len(new_text) > 2000:
        return jsonify({"detail": "Message content exceeds 2000 characters."}), 400

    data = load_suggestions()
    suggestions = data.get("suggestions", [])
    target_ticket = None
    for s in suggestions:
        if s.get("id") == ticket_id:
            target_ticket = s
            break

    if not target_ticket:
        return jsonify({"detail": f"Ticket #{ticket_id} not found."}), 404
    if target_ticket.get("hidden") and not is_admin:
        return jsonify({"detail": f"Ticket #{ticket_id} not found."}), 404

    messages = target_ticket.setdefault("messages", [])
    target_msg = next((m for m in messages if m.get("id") == message_id), None)
    if not target_msg:
        return jsonify({"detail": f"Message #{message_id} not found in Ticket #{ticket_id}."}), 404

    if not is_admin:
        msg_sender_id = str(target_msg.get("sender_discord_id") or "")
        if target_msg.get("sender_type") != "author" or not msg_sender_id or msg_sender_id != user_discord_id:
            return jsonify({"detail": "You can only edit your own replies."}), 403

    target_msg["message"] = new_text
    target_msg["edited"] = True
    target_msg["edited_at"] = datetime.now(timezone.utc).isoformat()

    save_suggestions(data)
    broadcast_update("dashboard")

    follower_ids = {str(f.get("discord_id") or "") for f in (target_ticket.get("followers") or []) if isinstance(f, dict) and f.get("discord_id")}
    broadcast_ticket_update(
        ticket_id,
        target_msg,
        messages,
        target_ticket.get("discord_id"),
        target_ticket.get("anonymous"),
        follower_ids=follower_ids
    )

    d_msg_id = target_msg.get("discord_message_id")
    if d_msg_id:
        discord_channel_id = target_ticket.get("discord_channel_id")
        discussion_thread_id = target_ticket.get("discussion_thread_id")
        channels_to_sync = [c for c in [discord_channel_id, discussion_thread_id] if c]
        if channels_to_sync:
            is_adm_msg = target_msg.get("sender_type") == "admin"
            def _edit_discord(chs, d_id, text, s_name, adm_flag):
                try:
                    edit_ticket_reply_in_discord(chs, d_id, text, s_name, adm_flag)
                except Exception as ex:
                    logger.warning(f"[Disnake Edit Forward] Failed to edit message in Discord: {ex}")

            threading.Thread(
                target=_edit_discord,
                args=(channels_to_sync, d_msg_id, new_text, target_msg.get("sender_name", "User"), is_adm_msg),
                daemon=True
            ).start()

    return jsonify({
        "success": True,
        "message": "Reply updated successfully.",
        "ticket_id": ticket_id,
        "updated_message": target_msg,
        "messages": messages
    })

@app.route("/tickets/<int:ticket_id>/messages/<int:message_id>", methods=["DELETE"])
def delete_ticket_message_api(ticket_id, message_id):
    if not session.get("admin_logged_in"):
        return jsonify({"detail": "Administrator authentication required."}), 403

    data = load_suggestions()
    suggestions = data.get("suggestions", [])
    target_ticket = None
    for s in suggestions:
        if s.get("id") == ticket_id:
            target_ticket = s
            break

    if not target_ticket:
        return jsonify({"detail": f"Ticket #{ticket_id} not found."}), 404

    messages = target_ticket.setdefault("messages", [])
    target_msg = next((m for m in messages if m.get("id") == message_id), None)
    if not target_msg:
        return jsonify({"detail": f"Message #{message_id} not found in Ticket #{ticket_id}."}), 404

    d_msg_id = target_msg.get("discord_message_id")
    messages[:] = [m for m in messages if m.get("id") != message_id]

    save_suggestions(data)
    broadcast_update("dashboard")

    broadcast_ticket_update(
        ticket_id,
        {"id": message_id, "deleted": True, "discord_message_id": d_msg_id},
        messages,
        target_ticket.get("discord_id"),
        target_ticket.get("anonymous")
    )

    if d_msg_id:
        discord_channel_id = target_ticket.get("discord_channel_id")
        discussion_thread_id = target_ticket.get("discussion_thread_id")
        channels_to_sync = [c for c in [discord_channel_id, discussion_thread_id] if c]
        if channels_to_sync:
            def _delete_discord(chs, d_id):
                try:
                    delete_ticket_reply_in_discord(chs, d_id)
                except Exception as ex:
                    logger.warning(f"[Disnake Delete Forward] Failed to delete message in Discord: {ex}")

            threading.Thread(
                target=_delete_discord,
                args=(channels_to_sync, d_msg_id),
                daemon=True
            ).start()

    return jsonify({
        "success": True,
        "message": "Reply deleted successfully.",
        "ticket_id": ticket_id,
        "deleted_message_id": message_id,
        "messages": messages
    })

def submit_suggestion():
    return submit_ticket()

def submit_ticket():
    ip = get_client_ip()

    if is_ip_banned(ip):
        return jsonify({"detail": "Your IP is banned from submitting tickets."}), 403
    
    try:
        req_json = request.get_json() or {}
        if not isinstance(req_json, dict):
            return jsonify({"detail": "Invalid request body."}), 400
        if not is_session_authenticated():
            captcha_ok, captcha_err = verify_turnstile_token(extract_turnstile_token(req_json), ip)
            if not captcha_ok:
                return jsonify({"detail": captcha_err}), 400
        payload = TicketPayload(**req_json)
    except ValidationError as e:
        return jsonify({"detail": e.errors()}), 400
    
    content = (payload.suggestion or payload.description or "").strip()
    if not content:
        return jsonify({"detail": "Ticket description/details cannot be empty."}), 400
    
    data = load_suggestions()
    suggestions = data.setdefault("suggestions", [])
    
    if ip != "unknown" and ip != "127.0.0.1":
        now = datetime.now(timezone.utc)
        limit_period = timedelta(minutes=15)
        for s in suggestions:
            if s.get("ip") == ip:
                try:
                    s_time = datetime.fromisoformat(s.get("timestamp"))
                    if now - s_time < limit_period:
                        time_left = limit_period - (now - s_time)
                        hours_left = int(time_left.total_seconds() // 3600)
                        mins_left = int((time_left.total_seconds() % 3600) // 60)
                        msg = f"Rate limit: Try again in {f'{hours_left}h ' if hours_left > 0 else ''}{mins_left}m."
                        return jsonify({"detail": msg}), 429
                except (ValueError, TypeError):
                    continue
    
    new_id = get_next_ticket_id(data)
        
    discord_user = session.get("discord_user") or {}
    discord_id = discord_user.get("id") or None
    discord_username = discord_user.get("username") or discord_user.get("global_name") or None
    discord_avatar = discord_user.get("avatar_url") or None
    
    if not discord_id:
        name = "Anonymous"
        is_anon = True
        discord_id = None
        discord_username = None
        discord_avatar = None
    else:
        is_anon = bool(payload.anonymous)
        if is_anon:
            name = "Anonymous"
        else:
            name = discord_username or "Discord User"
        
    if payload.target in ["point_graph", "points_graph", "point_history"]:
        target_val = "point_graph"
    elif payload.target == "server_checker" or payload.is_server_checker:
        target_val = "server_checker"
    elif payload.target in ["theme_creator", "theme-creator", "themecreator", "themes"]:
        target_val = "theme_creator"
    elif payload.target == "general":
        target_val = "general"
    else:
        target_val = "overlay"
    
    ticket_type = "bug_report" if payload.type in ["bug_report", "bug", "issue"] else "suggestion"
    initial_status = "open" if ticket_type == "bug_report" else "pending"
    media_urls = ticket_utils.sanitize_media_urls(payload.media_urls)
    now_iso = datetime.now(timezone.utc).isoformat()

    new_sug = {
        "id": new_id,
        "type": ticket_type,
        "title": payload.title.strip() if payload.title else "",
        "name": name,
        "suggestion": content,
        "description": content,
        "media_urls": media_urls,
        "upvotes": [],
        "resolved_version": "",
        "ip": ip,
        "timestamp": now_iso,
        "status": initial_status,
        "status_updated_at": now_iso,
        "target": target_val,
        "is_server_checker": target_val == "server_checker",
        "anonymous": is_anon,
        "discord_id": str(discord_id) if discord_id else None,
        "discord_username": discord_username,
        "discord_avatar": discord_avatar,
        "hidden": False,
        "archived": False,
        "channel_closed": False,
        "messages": [],
        "discord_channel_id": None
    }
    suggestions.append(new_sug)
    save_suggestions(data)
    broadcast_update("dashboard")

    def _create_channel_task(t_copy):
        ch_id = create_discord_ticket_channel(t_copy)
        if ch_id:
            d = load_suggestions()
            for s in d.get("suggestions", []):
                if s.get("id") == t_copy.get("id"):
                    s["discord_channel_id"] = ch_id
                    break
            save_suggestions(d)
            broadcast_update("dashboard")

    threading.Thread(target=_create_channel_task, args=(dict(new_sug),), daemon=True).start()

    in_guild = False
    is_logged_in_discord = bool(discord_id)
    if is_logged_in_discord:
        try:
            in_guild = is_user_in_guild(discord_id)
        except Exception as ex:
            logger.warning(f"Error checking guild membership for user {discord_id}: {ex}")
            in_guild = False

    return jsonify({
        "message": f"{'Bug report' if ticket_type == 'bug_report' else 'Suggestion'} submitted successfully.",
        "id": new_id,
        "type": ticket_type,
        "logged_in_discord": is_logged_in_discord,
        "in_guild": in_guild
    })

def sanitize_crash_text(text: str) -> str:
    if not text:
        return ""

    text = re.sub(r'(?i)[a-zA-Z]:[\\/]+Users[\\/]+[^\s\\/",\':;]+[\\/]+AppData[\\/]+Local[\\/]+Temp', '%temp%', text)
    text = re.sub(r'(?i)[a-zA-Z]:[\\/]+Users[\\/]+[^\s\\/",\':;]+[\\/]+AppData[\\/]+Roaming', '%appdata%', text)
    text = re.sub(r'(?i)[a-zA-Z]:[\\/]+Users[\\/]+[^\s\\/",\':;]+[\\/]+AppData[\\/]+Local', '%localappdata%', text)
    text = re.sub(r'(?i)[a-zA-Z]:[\\/]+Users[\\/]+[^\s\\/",\':;]+', '%userprofile%', text)

    text = re.sub(r'(?i)[\\/]+home[\\/]+[^\s\\/",\':;]+[\\/]+\.config', '$XDG_CONFIG_HOME', text)
    text = re.sub(r'(?i)[\\/]+home[\\/]+[^\s\\/",\':;]+', '$HOME', text)

    text = re.sub(r'(?i)[\\/]+Users[\\/]+[^\s\\/",\':;]+', '$HOME', text)

    return text

def normalize_traceback_signature(tb: str) -> str:
    if not tb:
        return ""

    s = re.sub(r'(?i)=== (?:CRASH OCCURRED|RBWR THEME CREATOR CRASH):[^\n\r]*===', '', tb)
    s = re.sub(r'\b\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}(?:\.\d+)?\b', '', s)
    s = re.sub(r'(?i)\bExecutable:[^\n\r]*', '', s)
    s = re.sub(r'(?i)\bBase Directory:[^\n\r]*', '', s)
    return s.strip()

def compute_crash_bundle_key(norm_sig: str) -> str:
    return hashlib.sha256(norm_sig.encode("utf-8")).hexdigest()[:24]

_CRASH_RATE_LOCK = threading.Lock()
_CRASH_IP_TIMESTAMPS: dict[str, list[float]] = {}
_CRASH_GLOBAL_TIMESTAMPS: list[float] = []
_CRASH_IP_STRIKES: dict[str, list[float]] = {}
_CRASH_IP_DEDUP: dict[tuple[str, str], tuple[float, int]] = {}

CRASH_IP_WINDOW_SHORT_SEC = 600       # 10 minutes
CRASH_IP_LIMIT_SHORT = 3              # max 3 per 10 min per IP
CRASH_IP_WINDOW_LONG_SEC = 3600       # 1 hour
CRASH_IP_LIMIT_LONG = 10              # max 10 per hour per IP
CRASH_GLOBAL_WINDOW_SEC = 3600        # 1 hour
CRASH_GLOBAL_LIMIT = 25               # max 25 per hour globally
CRASH_STRIKE_WINDOW_SEC = 300         # 5 minutes
CRASH_STRIKE_BAN_THRESHOLD = 5        # 5 rate-limited hits in 5 min -> auto-ban
CRASH_AUTO_BAN_DURATION_SEC = 86400   # 24 hours
CRASH_DEDUP_WINDOW_SEC = 900          # 15 minutes per (IP, bundle_key)
CRASH_MIN_TRACEBACK_LEN = 40

_CRASH_VERSION_RE = re.compile(
    r"^(?:ThemeCreator\s+v?)?v?\d+\.\d+(?:\.\d+)?(?:-[A-Za-z0-9._-]+)?$",
    re.IGNORECASE,
)
_CRASH_STRUCTURE_RE = re.compile(
    r"(?:=== (?:CRASH OCCURRED|RBWR THEME CREATOR CRASH|EXCEPTION INFORMATION)|Exception\b|Error:|Traceback\b|Stack\s*Trace|\n\s+at\s+\S)",
    re.IGNORECASE,
)

def _reset_crash_rate_limit_state() -> None:
    with _CRASH_RATE_LOCK:
        _CRASH_IP_TIMESTAMPS.clear()
        _CRASH_GLOBAL_TIMESTAMPS.clear()
        _CRASH_IP_STRIKES.clear()
        _CRASH_IP_DEDUP.clear()

def _get_crash_client_ip() -> str:
    return get_client_ip()

def _record_crash_strike_and_maybe_ban(ip: str, now_ts: float) -> bool:
    if not ip or ip == "unknown":
        return False
    should_ban = False
    with _CRASH_RATE_LOCK:
        strikes = [t for t in _CRASH_IP_STRIKES.get(ip, []) if now_ts - t < CRASH_STRIKE_WINDOW_SEC]
        strikes.append(now_ts)
        _CRASH_IP_STRIKES[ip] = strikes
        if len(strikes) >= CRASH_STRIKE_BAN_THRESHOLD:
            should_ban = True
            _CRASH_IP_STRIKES.pop(ip, None)

    if should_ban:
        try:
            canonical_key, _ = core.add_ip_ban(
                ip,
                CRASH_AUTO_BAN_DURATION_SEC,
                reason="Automated 24h ban: crash report endpoint spam",
                banned_by="system",
                scope="site",
            )
            log_audit_event(
                "crashes.auto_ban",
                "security",
                f"Auto-banned {canonical_key} for 24h after repeated /crashes rate-limit violations",
                target=canonical_key,
                details={"ip": ip, "duration_seconds": CRASH_AUTO_BAN_DURATION_SEC},
                username="system",
            )
            logger.warning(f"[Crash Guard] Auto-banned {canonical_key} for 24h due to /crashes spam.")
        except Exception as ex:
            logger.warning(f"[Crash Guard] Failed to auto-ban {ip}: {ex}")
        return True
    return False

def _check_crash_rate_limits(ip: str, now_ts: float) -> tuple[bool, str | None, bool]:
    """
    Validate per-IP and global /crashes rate limits.
    Returns (allowed, error_detail, is_per_ip_violation).
    """
    with _CRASH_RATE_LOCK:
        global_ts = [t for t in _CRASH_GLOBAL_TIMESTAMPS if now_ts - t < CRASH_GLOBAL_WINDOW_SEC]
        _CRASH_GLOBAL_TIMESTAMPS[:] = global_ts

        ip_ts = [t for t in _CRASH_IP_TIMESTAMPS.get(ip, []) if now_ts - t < CRASH_IP_WINDOW_LONG_SEC]
        if ip_ts:
            _CRASH_IP_TIMESTAMPS[ip] = ip_ts
        else:
            _CRASH_IP_TIMESTAMPS.pop(ip, None)

        recent_short = sum(1 for t in ip_ts if now_ts - t < CRASH_IP_WINDOW_SHORT_SEC)
        if recent_short >= CRASH_IP_LIMIT_SHORT:
            return False, "Rate limit exceeded. Too many crash reports submitted recently.", True

        if len(ip_ts) >= CRASH_IP_LIMIT_LONG:
            return False, "Hourly crash report limit exceeded. Please try again later.", True

        if len(global_ts) >= CRASH_GLOBAL_LIMIT:
            return False, "Crash report service is temporarily busy. Please try again later.", False

        ip_ts.append(now_ts)
        _CRASH_IP_TIMESTAMPS[ip] = ip_ts
        _CRASH_GLOBAL_TIMESTAMPS.append(now_ts)
        return True, None, False

def _persist_crash_bundle_message_id(bundle_key: str, message_id: str) -> None:
    if not bundle_key or not message_id:
        return
    try:
        with _crashes_lock:
            data = load_crashes()
            bundles = data.setdefault("discord_bundles", {})
            if bundles.get(bundle_key) != str(message_id):
                bundles[bundle_key] = str(message_id)
                save_crashes(data)
    except Exception as ex:
        logger.warning(f"Failed to persist Discord crash bundle message ID: {ex}")

@app.route("/crashes", methods=["POST"])
def submit_crash():
    ip = _get_crash_client_ip()

    if is_ip_banned(ip):
        return jsonify({"detail": "Your IP is banned."}), 403

    try:
        req_json = request.get_json(silent=True)
        if not isinstance(req_json, dict):
            return jsonify({"detail": "Invalid request body."}), 400
        payload = CrashPayload(**req_json)
    except ValidationError as e:
        return jsonify({"detail": e.errors()}), 400

    clean_version = payload.version.strip()
    clean_traceback = payload.traceback.strip()
    clean_log = payload.log_data.strip()
    clean_os = payload.os_info.strip() or "Unknown OS"
    clean_build_origin = payload.build_origin.strip() or "Unknown (Legacy Client)"

    if not _CRASH_VERSION_RE.match(clean_version):
        return jsonify({"detail": "Invalid application version format."}), 400

    if len(clean_traceback) < CRASH_MIN_TRACEBACK_LEN or not _CRASH_STRUCTURE_RE.search(clean_traceback):
        return jsonify({"detail": "Invalid crash traceback payload."}), 400

    now_ts = time.time()
    sanitized_traceback = sanitize_crash_text(clean_traceback)
    sanitized_log = sanitize_crash_text(clean_log)
    norm_sig = normalize_traceback_signature(sanitized_traceback)
    bundle_key = compute_crash_bundle_key(norm_sig)

    dedup_key = (ip, bundle_key)
    with _CRASH_RATE_LOCK:
        if len(_CRASH_IP_DEDUP) > 512:
            expired = [k for k, (ts, _) in _CRASH_IP_DEDUP.items() if now_ts - ts >= CRASH_DEDUP_WINDOW_SEC]
            for k in expired:
                _CRASH_IP_DEDUP.pop(k, None)
        existing_dedup = _CRASH_IP_DEDUP.get(dedup_key)
        if existing_dedup and (now_ts - existing_dedup[0] < CRASH_DEDUP_WINDOW_SEC):
            existing_id = existing_dedup[1]
            data = load_crashes()
            crashes = data.get("crashes", [])
            occurrence_count = sum(
                1 for c in crashes if normalize_traceback_signature(c.get("traceback", "")) == norm_sig
            )
            return jsonify({
                "message": "Duplicate crash report already recorded.",
                "id": existing_id,
                "occurrences": max(1, occurrence_count),
                "deduplicated": True,
            })

    allowed, rate_err, is_ip_violation = _check_crash_rate_limits(ip, now_ts)
    if not allowed:
        if is_ip_violation and _record_crash_strike_and_maybe_ban(ip, now_ts):
            return jsonify({"detail": "Your IP has been temporarily banned due to excessive requests."}), 403
        return jsonify({"detail": rate_err}), 429

    with _crashes_lock:
        data = load_crashes()
        crashes = data.setdefault("crashes", [])
        bundles = data.setdefault("discord_bundles", {})

        new_id = 1
        if crashes:
            new_id = max(c.get("id", 0) for c in crashes) + 1

        new_crash = {
            "id": new_id,
            "version": clean_version,
            "traceback": sanitized_traceback,
            "log_data": sanitized_log,
            "os_info": clean_os,
            "build_origin": clean_build_origin,
            "status": "OPEN",
            "ip": ip,
            "bundle_key": bundle_key,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        crashes.append(new_crash)
        save_crashes(data)

        occurrence_count = sum(
            1 for c in crashes if normalize_traceback_signature(c.get("traceback", "")) == norm_sig
        )
        existing_message_id = bundles.get(bundle_key)

    with _CRASH_RATE_LOCK:
        _CRASH_IP_DEDUP[dedup_key] = (now_ts, new_id)

    broadcast_update("dashboard")

    try:
        threading.Thread(
            target=report_crash_to_discord,
            kwargs={
                "crash": dict(new_crash),
                "occurrence_count": occurrence_count,
                "bundle_key": bundle_key,
                "existing_message_id": existing_message_id,
                "on_message_id": lambda msg_id, bk=bundle_key: _persist_crash_bundle_message_id(bk, msg_id),
            },
            daemon=True,
        ).start()
    except Exception as ex:
        logger.warning(f"Failed to dispatch Discord crash notification: {ex}")

    return jsonify({"message": "Crash report submitted successfully.", "id": new_id, "occurrences": occurrence_count})

class VisibilitySuggestionPayload(BaseModel):
    id: int
    hidden: bool

class UpdateAdminPermissionsPayload(BaseModel):
    discord_id: str
    permissions: dict[str, bool]

@app.route("/admin/crashes/status", methods=["POST"])
@admin_required
def update_crash_status(username):
    if not has_permission(username, "crashes"):
        return jsonify({"detail": "Permission denied for crash logs section"}), 403
    try:
        req_json = request.get_json() or {}
        if not isinstance(req_json, dict):
            return jsonify({"detail": "Invalid request body."}), 400
        payload = CrashStatusPayload(**req_json)
    except ValidationError as e:
        return jsonify({"detail": e.errors()}), 400

    target_ids = set()
    if payload.ids:
        target_ids.update(payload.ids)
    if payload.id is not None:
        target_ids.add(payload.id)

    if not target_ids:
        return jsonify({"detail": "No crash report IDs provided."}), 400

    data = load_crashes()
    crashes = data.get("crashes", [])
    updated = 0
    for c in crashes:
        if c.get("id") in target_ids:
            c["status"] = payload.status
            updated += 1

    if updated > 0:
        save_crashes(data)
        broadcast_update("dashboard")
        log_audit_event("crashes.status_update", "crashes", f"Updated {updated} crash report(s) status to '{payload.status}'", target=f"{updated} Crash Reports", details={"ids": sorted(list(target_ids)), "status": payload.status}, username=username)
        return jsonify({"message": f"{updated} crash report(s) updated to {payload.status}.", "status": payload.status, "count": updated})

    return jsonify({"detail": "No matching crash reports found."}), 404

@app.route("/admin/crashes/delete", methods=["POST"])
@admin_required
def delete_crash(username):
    if not has_permission(username, "crashes"):
        return jsonify({"detail": "Permission denied for crash logs section"}), 403
    try:
        req_json = request.get_json() or {}
        if not isinstance(req_json, dict):
            return jsonify({"detail": "Invalid request body."}), 400
        payload = DeleteCrashPayload(**req_json)
    except ValidationError as e:
        return jsonify({"detail": e.errors()}), 400

    target_ids = set()
    if payload.ids:
        target_ids.update(payload.ids)
    if payload.id is not None:
        target_ids.add(payload.id)

    if not target_ids:
        return jsonify({"detail": "No crash report IDs provided."}), 400

    with _crashes_lock:
        data = load_crashes()
        crashes = data.get("crashes", [])
        initial_len = len(crashes)
        remaining = [c for c in crashes if c.get("id") not in target_ids]
        data["crashes"] = remaining
        deleted_count = initial_len - len(remaining)

        if deleted_count > 0:
            active_bundles = {
                c.get("bundle_key") or compute_crash_bundle_key(normalize_traceback_signature(c.get("traceback", "")))
                for c in remaining
            }
            bundles = data.get("discord_bundles")
            if isinstance(bundles, dict):
                data["discord_bundles"] = {k: v for k, v in bundles.items() if k in active_bundles}
            save_crashes(data)

    if deleted_count > 0:
        broadcast_update("dashboard")
        log_audit_event("crashes.delete", "crashes", f"Deleted {deleted_count} crash report(s)", target=f"{deleted_count} Crash Reports", details={"ids": sorted(list(target_ids))}, username=username)
        return jsonify({"message": f"{deleted_count} crash report(s) deleted successfully.", "count": deleted_count})

    return jsonify({"detail": "No matching crash reports found."}), 404

@app.route("/admin/tickets/status", methods=["POST"])
@admin_required
def update_suggestion_status(username):
    if not has_permission(username, "suggestions"):
        return jsonify({"detail": "Permission denied for tickets section"}), 403
    try:
        req_json = request.get_json() or {}
        if not isinstance(req_json, dict):
            return jsonify({"detail": "Invalid request body."}), 400
        payload = StatusUpdatePayload(**req_json)
    except ValidationError as e:
        return jsonify({"detail": e.errors()}), 400

    data = load_suggestions()
    suggestions = data.get("suggestions", [])
    for s in suggestions:
        if s.get("id") == payload.id:
            is_bug = (s.get("type") == "bug_report")
            ticket_type = "bug_report" if is_bug else "suggestion"
            norm_status = (payload.status or "").strip().lower()

            if is_bug:
                if norm_status == "resolved":
                    norm_status = "fixed"
                elif norm_status == "closed":
                    norm_status = "invalid"
            else:
                if norm_status == "accepted":
                    norm_status = "implemented"

            valid_statuses = (
                {"open", "investigating", "confirmed", "fixed", "invalid"}
                if is_bug
                else {"pending", "considering", "planned", "implemented", "declined"}
            )
            if norm_status not in valid_statuses:
                return jsonify({
                    "detail": f"Invalid status '{payload.status}' for {ticket_type}. Allowed: {sorted(valid_statuses)}"
                }), 400

            prev_status = str(s.get("status") or ("open" if is_bug else "pending"))
            s["status"] = norm_status
            s["status_updated_at"] = datetime.now(timezone.utc).isoformat()
            if payload.resolved_version is not None:
                s["resolved_version"] = payload.resolved_version.strip()[:64]
            save_suggestions(data)
            broadcast_update("dashboard")
            log_audit_event("tickets.status_update", "tickets", f"Updated status of {ticket_type} #{payload.id} to '{norm_status}'", target=f"Ticket #{payload.id}", details={"ticket_id": payload.id, "prev_status": prev_status, "new_status": norm_status, "resolved_version": s.get("resolved_version") or ""}, username=username)
            try:
                notify_ticket_author_dm(
                    s,
                    "status",
                    {"changed_by": username, "status": norm_status, "resolved_version": s.get("resolved_version") or ""}
                )
            except Exception as dm_err:
                logger.warning(f"Failed to notify author of status change via DM: {dm_err}")
            try:
                actor_label = f"{username} (via Website)"
                update_discussion_thread_status(s, norm_status, changed_by=actor_label, prev_status=prev_status)
            except Exception as dt_err:
                logger.warning(f"Failed to update discussion thread status: {dt_err}")
            try:
                actor_label = f"{username} (via Website)"
                update_ticket_channel_message(s, changed_by=actor_label, prev_status=prev_status)
            except Exception as tcm_err:
                logger.warning(f"Failed to update ticket channel message: {tcm_err}")
            return jsonify({"message": "Status updated successfully.", "id": payload.id, "status": norm_status})
    return jsonify({"detail": f"Ticket with ID {payload.id} not found."}), 404

class MergeTicketPayload(BaseModel):
    id: int
    into: int

@app.route("/admin/tickets/merge", methods=["POST"])
@admin_required
def merge_suggestion(username):
    if not has_permission(username, "suggestions"):
        return jsonify({"detail": "Permission denied for tickets section"}), 403
    try:
        req_json = request.get_json() or {}
        if not isinstance(req_json, dict):
            return jsonify({"detail": "Invalid request body."}), 400
        payload = MergeTicketPayload(**req_json)
    except ValidationError as e:
        return jsonify({"detail": e.errors()}), 400
    try:
        source, target = apply_ticket_merge(payload.id, payload.into, f"{username} (via Website)")
    except ticket_merge.MergeError as exc:
        return jsonify({"detail": str(exc)}), 400
    log_audit_event("tickets.merge", "tickets", f"Merged ticket #{payload.id} into #{target['id']}",
                    target=f"Ticket #{payload.id}", details={"ticket_id": payload.id, "into": target["id"]}, username=username)
    return jsonify({"message": f"Ticket #{payload.id} was merged into #{target['id']}.", "id": payload.id,
                    "merged_into": target["id"], "status": source.get("status")})

@app.route("/admin/tickets/comment", methods=["POST"])
@admin_required
def update_suggestion_comment(username):
    if not has_permission(username, "suggestions"):
        return jsonify({"detail": "Permission denied for tickets section"}), 403
    try:
        req_json = request.get_json() or {}
        if not isinstance(req_json, dict):
            return jsonify({"detail": "Invalid request body."}), 400
        payload = CommentPayload(**req_json)
    except ValidationError as e:
        return jsonify({"detail": e.errors()}), 400

    data = load_suggestions()
    suggestions = data.get("suggestions", [])
    for s in suggestions:
        if s.get("id") == payload.id:
            s["admin_comment"] = payload.comment.strip()
            s["comment_by"] = username
            s["comment_timestamp"] = datetime.now(timezone.utc).isoformat()
            save_suggestions(data)
            broadcast_update("dashboard")
            log_audit_event("tickets.comment", "tickets", f"Updated admin comment on ticket #{payload.id}", target=f"Ticket #{payload.id}", details={"ticket_id": payload.id, "comment": payload.comment.strip()}, username=username)
            try:
                notify_ticket_author_dm(
                    s,
                    "note",
                    {"comment_by": username, "comment": payload.comment.strip()}
                )
            except Exception as dm_err:
                logger.warning(f"Failed to notify author of note change via DM: {dm_err}")
            try:
                update_ticket_channel_message(s)
            except Exception as tcm_err:
                logger.warning(f"Failed to update ticket channel message: {tcm_err}")
            try:
                update_discussion_thread_status(s, s.get("status") or "open")
            except Exception as dt_err:
                logger.warning(f"Failed to update discussion thread note: {dt_err}")
            return jsonify({"message": "Admin comment saved successfully.", "id": payload.id, "comment": payload.comment.strip(), "comment_by": username})
    return jsonify({"detail": f"Ticket with ID {payload.id} not found."}), 404

@app.route("/admin/tickets/visibility", methods=["POST"])
@admin_required
def update_suggestion_visibility(username):
    if not has_permission(username, "suggestions"):
        return jsonify({"detail": "Permission denied for tickets section"}), 403
    try:
        req_json = request.get_json() or {}
        if not isinstance(req_json, dict):
            return jsonify({"detail": "Invalid request body."}), 400
        payload = VisibilitySuggestionPayload(**req_json)
    except ValidationError as e:
        return jsonify({"detail": e.errors()}), 400

    data = load_suggestions()
    suggestions = data.get("suggestions", [])
    for s in suggestions:
        if s.get("id") == payload.id:
            s["hidden"] = payload.hidden
            save_suggestions(data)
            broadcast_update("dashboard")
            log_audit_event("tickets.visibility", "tickets", f"Set ticket #{payload.id} visibility to {'hidden' if payload.hidden else 'public'}", target=f"Ticket #{payload.id}", details={"ticket_id": payload.id, "hidden": payload.hidden}, username=username)
            return jsonify({"message": f"Ticket #{payload.id} visibility updated.", "id": payload.id, "hidden": payload.hidden})
    return jsonify({"detail": f"Ticket with ID {payload.id} not found."}), 404


class ArchiveTicketPayload(BaseModel):
    id: int
    archived: bool
    close_channel: bool = False


class CloseTicketChannelPayload(BaseModel):
    id: int
    archive: bool = True


class BulkArchiveCompletedPayload(BaseModel):
    close_channels: bool = False


@app.route("/admin/tickets/archive", methods=["POST"])
@admin_required
def archive_ticket_route(username):
    if not has_permission(username, "suggestions"):
        return jsonify({"detail": "Permission denied for tickets section"}), 403
    try:
        req_json = request.get_json() or {}
        if not isinstance(req_json, dict):
            return jsonify({"detail": "Invalid request body."}), 400
        payload = ArchiveTicketPayload(**req_json)
    except ValidationError as e:
        return jsonify({"detail": e.errors()}), 400

    data = load_suggestions()
    suggestions = data.get("suggestions", [])
    target = next((s for s in suggestions if s.get("id") == payload.id), None)
    if not target:
        return jsonify({"detail": f"Ticket with ID {payload.id} not found."}), 404

    now_iso = datetime.now(timezone.utc).isoformat()
    target["archived"] = payload.archived
    if payload.archived:
        target["archived_at"] = now_iso
        target["archived_by"] = username
    else:
        target["archived_at"] = None
        target["archived_by"] = None
    save_suggestions(data)
    broadcast_update("dashboard")

    channel_closed_note = ""
    if payload.archived and payload.close_channel and target.get("discord_channel_id"):
        ok, msg = close_discord_ticket_channel(payload.id, closed_by=f"{username} (via Website)", archive=True)
        channel_closed_note = " and Discord channel deleted" if ok else f" (channel close note: {msg})"

    log_audit_event(
        "tickets.archive",
        "tickets",
        f"{'Archived' if payload.archived else 'Unarchived'} ticket #{payload.id}{channel_closed_note}",
        target=f"Ticket #{payload.id}",
        details={"ticket_id": payload.id, "archived": payload.archived, "close_channel": payload.close_channel},
        username=username,
    )
    return jsonify({
        "message": f"Ticket #{payload.id} {'archived' if payload.archived else 'restored to active'}{channel_closed_note}.",
        "id": payload.id,
        "archived": payload.archived,
    })


@app.route("/admin/tickets/close_channel", methods=["POST"])
@admin_required
def close_ticket_channel_route(username):
    if not has_permission(username, "suggestions"):
        return jsonify({"detail": "Permission denied for tickets section"}), 403
    try:
        req_json = request.get_json() or {}
        if not isinstance(req_json, dict):
            return jsonify({"detail": "Invalid request body."}), 400
        payload = CloseTicketChannelPayload(**req_json)
    except ValidationError as e:
        return jsonify({"detail": e.errors()}), 400

    data = load_suggestions()
    target = next((s for s in data.get("suggestions", []) if s.get("id") == payload.id), None)
    if not target:
        return jsonify({"detail": f"Ticket with ID {payload.id} not found."}), 404

    ok, msg = close_discord_ticket_channel(payload.id, closed_by=f"{username} (via Website)", archive=payload.archive)
    if not ok:
        # Fallback if bot is offline: still update ticket metadata cleanly so it is marked closed/archived.
        now_iso = datetime.now(timezone.utc).isoformat()
        target["channel_closed"] = True
        target["channel_closed_at"] = now_iso
        target["channel_closed_by"] = f"{username} (via Website)"
        target["discord_channel_id"] = None
        target["discord_message_id"] = None
        target["panel_message_id"] = None
        if payload.archive:
            target["archived"] = True
            target["archived_at"] = now_iso
            target["archived_by"] = username
        save_suggestions(data)
        broadcast_update("dashboard")

    log_audit_event(
        "tickets.close_channel",
        "tickets",
        f"Closed Discord channel for ticket #{payload.id} (archive={payload.archive})",
        target=f"Ticket #{payload.id}",
        details={"ticket_id": payload.id, "archive": payload.archive, "bot_result": msg},
        username=username,
    )
    return jsonify({
        "message": f"Closed channel for Ticket #{payload.id}. It will be recreated with full history if a new reply arrives.",
        "id": payload.id,
        "archived": payload.archive,
        "bot_ok": ok,
        "detail": msg if not ok else None,
    })


@app.route("/admin/tickets/archive_completed", methods=["POST"])
@admin_required
def archive_completed_tickets_route(username):
    if not has_permission(username, "suggestions"):
        return jsonify({"detail": "Permission denied for tickets section"}), 403
    try:
        req_json = request.get_json(silent=True) or {}
        if not isinstance(req_json, dict):
            req_json = {}
        payload = BulkArchiveCompletedPayload(**req_json)
    except ValidationError as e:
        return jsonify({"detail": e.errors()}), 400

    completed_statuses = {"fixed", "resolved", "implemented", "accepted", "declined", "invalid", "closed"}
    data = load_suggestions()
    now_iso = datetime.now(timezone.utc).isoformat()
    archived_ids: list[int] = []
    channels_to_close: list[int] = []

    for s in data.get("suggestions", []):
        if s.get("archived"):
            continue
        st = str(s.get("status") or "").strip().lower()
        if st in completed_statuses or s.get("merged_into"):
            s["archived"] = True
            s["archived_at"] = now_iso
            s["archived_by"] = username
            tid = s.get("id")
            if tid is not None:
                archived_ids.append(int(tid))
                if payload.close_channels and s.get("discord_channel_id"):
                    channels_to_close.append(int(tid))

    save_suggestions(data)
    broadcast_update("dashboard")

    if channels_to_close:
        def _close_many(tids):
            for tid in tids:
                try:
                    close_discord_ticket_channel(tid, closed_by=f"{username} (bulk archive)", archive=True)
                except Exception as ex:
                    logger.warning(f"[Bulk Archive] Could not close channel for ticket #{tid}: {ex}")

        threading.Thread(target=_close_many, args=(channels_to_close,), daemon=True).start()

    log_audit_event(
        "tickets.archive_completed",
        "tickets",
        f"Bulk-archived {len(archived_ids)} completed ticket(s)",
        target="Tickets",
        details={"count": len(archived_ids), "ids": archived_ids[:100], "close_channels": payload.close_channels},
        username=username,
    )
    return jsonify({
        "message": f"Archived {len(archived_ids)} completed ticket(s).",
        "count": len(archived_ids),
        "ids": archived_ids,
    })


class SetTicketVersionPayload(BaseModel):
    id: int
    resolved_version: str = Field(default="", max_length=64)


@app.route("/admin/tickets/version", methods=["POST"])
@admin_required
def set_ticket_version_route(username):
    if not has_permission(username, "suggestions"):
        return jsonify({"detail": "Permission denied for tickets section"}), 403
    try:
        req_json = request.get_json() or {}
        if not isinstance(req_json, dict):
            return jsonify({"detail": "Invalid request body."}), 400
        payload = SetTicketVersionPayload(**req_json)
    except ValidationError as e:
        return jsonify({"detail": e.errors()}), 400

    data = load_suggestions()
    target = next((s for s in data.get("suggestions", []) if s.get("id") == payload.id), None)
    if not target:
        return jsonify({"detail": f"Ticket with ID {payload.id} not found."}), 404

    clean_ver = payload.resolved_version.strip()[:64]
    target["resolved_version"] = clean_ver
    save_suggestions(data)
    broadcast_update("dashboard")

    try:
        update_ticket_channel_message(target, changed_by=f"{username} (via Website)")
    except Exception as ex:
        logger.warning(f"Failed to update ticket channel message for version tag: {ex}")

    log_audit_event(
        "tickets.version",
        "tickets",
        f"Set release version tag on ticket #{payload.id} to '{clean_ver or '(cleared)'}'",
        target=f"Ticket #{payload.id}",
        details={"ticket_id": payload.id, "resolved_version": clean_ver},
        username=username,
    )
    return jsonify({
        "message": f"Release version updated for Ticket #{payload.id}." if clean_ver else f"Release version cleared for Ticket #{payload.id}.",
        "id": payload.id,
        "resolved_version": clean_ver,
    })


@app.route("/admin/tickets/run_auto_archive", methods=["POST"])
@admin_required
def run_auto_archive_route(username):
    if not has_permission(username, "suggestions"):
        return jsonify({"detail": "Permission denied for tickets section"}), 403
    archived = _run_ticket_auto_archive_once()
    ids = [item["id"] for item in archived]
    return jsonify({
        "message": f"Auto-archive sweep complete: archived {len(archived)} ticket(s)." if archived else "Auto-archive sweep complete: no tickets qualified (7d no-reply / 30d with-reply).",
        "count": len(archived),
        "ids": ids,
        "archived": archived,
    })

@app.route("/admin/tickets/delete", methods=["POST"])
@admin_required
def delete_suggestion(username):
    if not has_permission(username, "suggestions"):
        return jsonify({"detail": "Permission denied for tickets section"}), 403
    try:
        req_json = request.get_json() or {}
        if not isinstance(req_json, dict):
            return jsonify({"detail": "Invalid request body."}), 400
        payload = DeleteSuggestionPayload(**req_json)
    except ValidationError as e:
        return jsonify({"detail": e.errors()}), 400

    data = load_suggestions()
    suggestions = data.get("suggestions", [])
    target_ticket = None
    remaining_suggestions = []
    for s in suggestions:
        if s.get("id") == payload.id:
            target_ticket = s
        else:
            remaining_suggestions.append(s)

    if not target_ticket:
        return jsonify({"detail": f"Ticket with ID {payload.id} not found."}), 404

    data["suggestions"] = remaining_suggestions

    deleted_tickets = data.setdefault("deleted_tickets", [])
    deleted_record = {
        "id": payload.id,
        "title": target_ticket.get("title", ""),
        "type": target_ticket.get("type", "suggestion"),
        "name": target_ticket.get("name", "Anonymous"),
        "status": target_ticket.get("status", "pending"),
        "discord_id": target_ticket.get("discord_id"),
        "discord_channel_id": target_ticket.get("discord_channel_id"),
        "discussion_thread_id": target_ticket.get("discussion_thread_id"),
        "deleted_at": datetime.now(timezone.utc).isoformat(),
        "deleted_by": username,
        "content": target_ticket.get("suggestion") or target_ticket.get("description") or "",
    }
    deleted_tickets.append(deleted_record)
    data.setdefault("deleted_ticket_ids", []).append(payload.id)
    data["last_ticket_id"] = max(data.get("last_ticket_id", 0), payload.id)  # pyright: ignore[reportArgumentType]

    save_suggestions(data)
    broadcast_update("dashboard")
    log_audit_event("tickets.delete", "tickets", f"Deleted ticket #{payload.id} ('{target_ticket.get('title')}')", target=f"Ticket #{payload.id}", details={"ticket_id": payload.id, "title": target_ticket.get("title"), "type": target_ticket.get("type")}, username=username)

    try:
        notify_ticket_deleted(target_ticket, deleted_by=username)
    except Exception as del_err:
        logger.warning(f"Failed to send ticket deletion notice to Discord: {del_err}")

    return jsonify({"message": f"Ticket #{payload.id} deleted successfully.", "id": payload.id})

@app.route("/admin/tickets/ban", methods=["POST"])
@admin_required
def ban_ip(username):
    if not has_permission(username, "bans"):
        return jsonify({"detail": "Permission denied for bans section"}), 403
    try:
        req_json = request.get_json() or {}
        if not isinstance(req_json, dict):
            return jsonify({"detail": "Invalid request body."}), 400
        payload = BanPayload(**req_json)
    except ValidationError as e:
        return jsonify({"detail": e.errors()}), 400

    ip_to_ban = payload.ip.strip()
    if not ip_to_ban or ip_to_ban == "unknown":
        return jsonify({"detail": "Invalid IP address."}), 400

    duration_seconds = None
    if payload.duration_minutes is not None and payload.duration_minutes > 0:
        duration_seconds = int(payload.duration_minutes) * 60

    try:
        canonical_key, _ = core.add_ip_ban(
            ip_to_ban,
            duration_seconds,
            reason=payload.reason.strip() or "No reason provided",
            banned_by=username,
            scope="tickets",
        )
    except ValueError as exc:
        return jsonify({"detail": str(exc)}), 400

    broadcast_update("dashboard")
    log_audit_event("bans.ban_ip", "bans", f"Banned IP {canonical_key}: {payload.reason.strip() or 'No reason provided'}", target=f"IP {canonical_key}", details={"ip": canonical_key, "original_input": ip_to_ban, "reason": payload.reason.strip(), "duration_minutes": payload.duration_minutes}, username=username)
    return jsonify({"message": f"IP {canonical_key} has been banned.", "ip": canonical_key})

@app.route("/admin/tickets/unban", methods=["POST"])
@admin_required
def unban_ip(username):
    if not has_permission(username, "bans"):
        return jsonify({"detail": "Permission denied for bans section"}), 403
    try:
        req_json = request.get_json() or {}
        if not isinstance(req_json, dict):
            return jsonify({"detail": "Invalid request body."}), 400
        payload = UnbanPayload(**req_json)
    except ValidationError as e:
        return jsonify({"detail": e.errors()}), 400

    removed = core.remove_ip_ban(payload.ip, ended_by=username)
    if removed is not None:
        removed_key, _ = removed
        broadcast_update("dashboard")
        log_audit_event("bans.unban_ip", "bans", f"Unbanned IP {removed_key}", target=f"IP {removed_key}", details={"ip": removed_key}, username=username)
        return jsonify({"message": f"IP {removed_key} unbanned successfully.", "ip": removed_key})
    return jsonify({"detail": f"IP {payload.ip} is not currently banned."}), 404

@app.route("/admin/overview-stats", methods=["GET"])
@admin_required
def admin_overview_stats(username):
    """Counters for the Overview indicators, only for the sections this admin can open."""
    perms = get_user_permissions(username)
    out = {}
    if perms.get("suggestions"):
        tickets = load_suggestions().get("suggestions", [])
        out["bugs"] = sum(1 for t in tickets if t.get("type") == "bug_report"
                          and str(t.get("status") or "open") in ("open", "investigating", "confirmed"))
        out["suggestions"] = sum(1 for t in tickets if t.get("type") != "bug_report"
                                 and str(t.get("status") or "pending") == "pending")
    if perms.get("crashes"):
        out["crashes"] = sum(1 for c in load_crashes().get("crashes", []) if str(c.get("status", "OPEN")).upper() == "OPEN")
    if perms.get("contact"):
        out["messages"] = sum(1 for m in load_contact_messages().get("messages", []) if not m.get("read"))
    if perms.get("servers"):
        try:
            out["servers"] = len(build_server_cards(get_sc_data("servers.json") or {}))
        except Exception as e:
            logger.warning(f"[overview] server count failed: {e}")
    try:
        import bot_features as _bf
        out["bot_online"] = bool(_bf.is_ready())
        if perms.get("errors"):
            out["errors"] = sum(1 for e in _bf.errors_store.load().get("errors", []) if not e.get("resolved"))
    except Exception as e:
        logger.warning(f"[overview] bot stats failed: {e}")
    return jsonify(out)


@app.route("/admin/tickets", methods=["GET"])
@admin_required
def view_suggestions_dashboard(username):
    if not has_permission(username, "suggestions"):
        return redirect("/admin")
    discord_id = session.get("discord_id") or username
    notifier_cfg = get_admin_notifier_config(discord_id)
    return render_template(
        "admin_panel.html",
        username=username,
        discord_id=session.get("discord_id") or "",
        active_view="suggestions",
        is_root=is_root_user(username),
        permissions=get_user_permissions(username),
        me=admin_panel_identity(username),
        notifier=notifier_cfg
    )

@app.route("/admin/crashes", methods=["GET"])
@admin_required
def view_crashes_dashboard(username):
    if not has_permission(username, "crashes"):
        return redirect("/admin")
    discord_id = session.get("discord_id") or username
    notifier_cfg = get_admin_notifier_config(discord_id)
    return render_template(
        "admin_panel.html",
        username=username,
        discord_id=session.get("discord_id") or "",
        active_view="crashes",
        is_root=is_root_user(username),
        permissions=get_user_permissions(username),
        me=admin_panel_identity(username),
        notifier=notifier_cfg
    )

@app.route("/admin/contact", methods=["GET"])
@admin_required
def view_contact_dashboard(username):
    if not has_permission(username, "contact"):
        return redirect("/admin")
    discord_id = session.get("discord_id") or username
    notifier_cfg = get_admin_notifier_config(discord_id)
    return render_template(
        "admin_panel.html",
        username=username,
        discord_id=session.get("discord_id") or "",
        active_view="contact",
        is_root=is_root_user(username),
        permissions=get_user_permissions(username),
        me=admin_panel_identity(username),
        notifier=notifier_cfg
    )

@app.route("/admin/bans", methods=["GET"])
@admin_required
def view_bans_dashboard(username):
    if not has_permission(username, "bans"):
        return redirect("/admin")
    discord_id = session.get("discord_id") or username
    notifier_cfg = get_admin_notifier_config(discord_id)
    return render_template(
        "admin_panel.html",
        username=username,
        discord_id=session.get("discord_id") or "",
        active_view="bans",
        is_root=is_root_user(username),
        permissions=get_user_permissions(username),
        me=admin_panel_identity(username),
        notifier=notifier_cfg
    )

@app.route("/admin", methods=["GET"])
@admin_required
def admin_root(username):
    discord_id = session.get("discord_id") or username
    notifier_cfg = get_admin_notifier_config(discord_id)
    return render_template(
        "admin_panel.html",
        username=username,
        discord_id=session.get("discord_id") or "",
        active_view="overview",
        is_root=is_root_user(username),
        permissions=get_user_permissions(username),
        me=admin_panel_identity(username),
        notifier=notifier_cfg
    )

@app.route("/admin/<any(dms, moderation, automod, embeds, autorole, welcome, faq, commands, community, errors, credits):section>", methods=["GET"])
@admin_required
def view_bot_section_dashboard(username, section):
    if not has_permission(username, section):
        return redirect("/admin")
    discord_id = session.get("discord_id") or username
    return render_template(
        "admin_panel.html",
        username=username,
        discord_id=session.get("discord_id") or "",
        active_view=section,
        is_root=is_root_user(username),
        permissions=get_user_permissions(username),
        me=admin_panel_identity(username),
        notifier=get_admin_notifier_config(discord_id),
    )

@app.route("/admin/servers", methods=["GET"])
@admin_required
def view_servers_dashboard(username):
    if not has_permission(username, "servers"):
        return redirect("/admin")
    servers_data = get_sc_data("servers.json")
    server_cards = build_server_cards(servers_data)
    initial_tab = request.args.get("status") or request.args.get("tab") or "all"
    discord_id = session.get("discord_id") or username
    notifier_cfg = get_admin_notifier_config(discord_id)
    return render_template(
        "admin_panel.html",
        username=username,
        discord_id=session.get("discord_id") or "",
        active_view="servers",
        initial_server_tab=initial_tab,
        is_root=is_root_user(username),
        permissions=get_user_permissions(username),
        me=admin_panel_identity(username),
        servers=server_cards,
        notifier=notifier_cfg
    )

@app.route("/admin/servers/persist", methods=["POST"])
@admin_required
def toggle_server_persistence(username):
    if not has_permission(username, "servers"):
        return jsonify({"detail": "Permission denied for servers section"}), 403
    try:
        req_json = request.get_json() or {}
        if not isinstance(req_json, dict):
            return jsonify({"detail": "Invalid request body."}), 400
        payload = ServerPersistPayload(**req_json)
    except ValidationError as e:
        return jsonify({"detail": e.errors()}), 400

    job_id = payload.job_id.strip()
    if not job_id:
        return jsonify({"detail": "job_id is required."}), 400

    data = load_persistent_servers()
    persistent = data.setdefault("persistent", {})

    if payload.persistent:
        persistent[job_id] = {
            "marked_by": username,
            "marked_at": datetime.now(timezone.utc).isoformat(),
            "note": payload.note.strip()
        }
        msg = f"Server {job_id} marked as persistent."
    else:
        if job_id in persistent:
            del persistent[job_id]
        msg = f"Server {job_id} persistence removed."

    save_persistent_servers(data)
    broadcast_update("dashboard")
    log_audit_event("servers.persist_toggle", "servers", f"{'Marked' if payload.persistent else 'Removed'} persistence for server {job_id}", target=f"Server {job_id}", details={"job_id": job_id, "persistent": payload.persistent, "note": payload.note}, username=username)
    return jsonify({"success": True, "message": msg, "job_id": job_id, "is_persistent": payload.persistent})

@app.route("/admin/audit-logs", methods=["GET"])
@admin_required
def view_audit_logs_dashboard(username):
    if not has_permission(username, "audit_logs"):
        return redirect("/admin")
    discord_id = session.get("discord_id") or username
    notifier_cfg = get_admin_notifier_config(discord_id)
    return render_template(
        "admin_panel.html",
        username=username,
        discord_id=session.get("discord_id") or "",
        active_view="audit-logs",
        is_root=is_root_user(username),
        permissions=get_user_permissions(username),
        me=admin_panel_identity(username),
        notifier=notifier_cfg,
    )

@app.route("/admin/audit-logs/data", methods=["GET"])
@admin_required
def api_get_audit_logs(username):
    if not has_permission(username, "audit_logs"):
        return jsonify({"detail": "Forbidden - Root privileges required"}), 403
    category = request.args.get("category")
    action = request.args.get("action")
    actor = request.args.get("actor")
    q = request.args.get("q")
    try:
        page = int(request.args.get("page", 1))
    except (ValueError, TypeError):
        page = 1
    try:
        limit = int(request.args.get("limit", 50))
    except (ValueError, TypeError):
        limit = 50
    data = audit.query_audit_logs(
        category=category,
        action=action,
        actor=actor,
        query=q,
        page=page,
        limit=limit,
    )
    return jsonify(data)

@app.route("/admin/audit-logs/export", methods=["GET"])
@admin_required
def api_export_audit_logs(username):
    if not has_permission(username, "audit_logs"):
        return jsonify({"detail": "Forbidden - Root privileges required"}), 403
    logs = audit.load_raw_audit_logs()
    filename = f"rbwr_audit_logs_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.json"
    response = Response(
        json.dumps({"audit_logs": logs, "exported_at": datetime.now(timezone.utc).isoformat(), "exported_by": username}, indent=2),
        mimetype="application/json",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )
    log_audit_event("audit.export", "system", f"Exported {len(logs)} audit logs", target="Audit Logs", username=username)
    return response

@app.route("/admin/audit-logs/clear", methods=["POST"])
@admin_required
def api_clear_audit_logs(username):
    if not is_root_user(username):
        return jsonify({"detail": "Forbidden - Root privileges required"}), 403
    actor = get_current_audit_actor(username)
    ip = get_client_ip_address()
    ua = request.headers.get("User-Agent", "") if has_request_context() else ""
    audit.clear_audit_logs(actor, ip=ip, user_agent=ua)
    broadcast_update("audit_logs")
    return jsonify({"success": True, "message": "All prior audit logs have been purged."})

@app.route("/admin/accounts", methods=["GET"])
@admin_required
def view_accounts_dashboard(username):
    if not is_root_user(username):
        return redirect("/admin")
    discord_id = session.get("discord_id") or username
    notifier_cfg = get_admin_notifier_config(discord_id)
    return render_template(
        "admin_panel.html",
        username=username,
        discord_id=session.get("discord_id") or "",
        active_view="accounts",
        is_root=True,
        permissions=get_user_permissions(username),
        me=admin_panel_identity(username),
        notifier=notifier_cfg
    )

class CreateAdminPayload(BaseModel):
    discord_id: str = Field(..., min_length=15, max_length=25)
    username: str = Field(default="", max_length=50)

class DeleteAdminPayload(BaseModel):
    discord_id: str

@app.route("/admin/accounts/create", methods=["POST"])
@admin_required
def create_admin_account(username):
    if not is_root_user(username):
        return jsonify({"detail": "Forbidden - Root privileges required"}), 403
    try:
        req_json = request.get_json() or {}
        if not isinstance(req_json, dict):
            return jsonify({"detail": "Invalid request body."}), 400
        payload = CreateAdminPayload(**req_json)
    except ValidationError as e:
        return jsonify({"detail": e.errors()}), 400

    discord_id = payload.discord_id.strip()
    if not discord_id.isdigit():
        return jsonify({"detail": "Invalid Discord ID: must be numeric digits (17-20 characters)."}), 400

    root_ids = get_root_discord_ids()
    if discord_id in root_ids:
        return jsonify({"detail": "This Discord ID is already configured as the Root Administrator."}), 400

    admins_data = load_admins()
    admins = admins_data.setdefault("admins", {})
    if discord_id in admins:
        return jsonify({"detail": f"Admin with Discord ID '{discord_id}' already exists."}), 400

    admin_label = payload.username.strip() or f"Admin ({discord_id})"
    admins[discord_id] = {
        "discord_id": discord_id,
        "username": admin_label,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "permissions": normalize_permissions(None),
        "notifier": {
            "enabled": False,
            "categories": ["overlay", "theme_creator", "point_graph", "server_checker", "general"]
        }
    }
    save_admins(admins_data)
    broadcast_update("accounts")
    log_audit_event("accounts.create", "accounts", f"Authorized new administrator Discord ID: {discord_id} ('{admin_label}')", target=f"Admin {discord_id}", details={"discord_id": discord_id, "label": admin_label}, username=username)
    return jsonify({"message": f"Admin with Discord ID '{discord_id}' added successfully."})

@app.route("/admin/accounts/permissions", methods=["POST"])
@admin_required
def update_admin_permissions(username):
    if not is_root_user(username):
        return jsonify({"detail": "Forbidden - Root privileges required"}), 403
    try:
        req_json = request.get_json() or {}
        if not isinstance(req_json, dict):
            return jsonify({"detail": "Invalid request body."}), 400
        payload = UpdateAdminPermissionsPayload(**req_json)
    except ValidationError as e:
        return jsonify({"detail": e.errors()}), 400

    target_id = payload.discord_id.strip()
    admins_data = load_admins()
    admins = admins_data.get("admins", {})
    
    admin_entry = admins.get(target_id)
    if not admin_entry:
        for k, v in admins.items():
            if k == target_id or v.get("username") == target_id or v.get("discord_id") == target_id:
                admin_entry = v
                break
                
    if not admin_entry:
        return jsonify({"detail": f"Admin account '{target_id}' not found."}), 404

    admin_entry["permissions"] = normalize_permissions({**(admin_entry.get("permissions") or {}), **payload.permissions})
    save_admins(admins_data)
    broadcast_update("accounts")
    broadcast_update("dashboard")
    log_audit_event("accounts.permissions_update", "accounts", f"Updated permissions for admin '{target_id}'", target=f"Admin {target_id}", details={"target_id": target_id, "permissions": payload.permissions}, username=username)
    return jsonify({"message": f"Permissions for admin '{target_id}' updated successfully."})

@app.route("/admin/accounts/delete", methods=["POST"])
@admin_required
def delete_admin_account(username):
    if not is_root_user(username):
        return jsonify({"detail": "Forbidden - Root privileges required"}), 403
    try:
        req_json = request.get_json() or {}
        if not isinstance(req_json, dict):
            return jsonify({"detail": "Invalid request body."}), 400
        payload = DeleteAdminPayload(**req_json)
    except ValidationError as e:
        return jsonify({"detail": e.errors()}), 400

    target_id = payload.discord_id.strip()
    admins_data = load_admins()
    admins = admins_data.get("admins", {})
    
    key_to_delete = None
    if target_id in admins:
        key_to_delete = target_id
    else:
        for k, v in admins.items():
            if k == target_id or v.get("username") == target_id or v.get("discord_id") == target_id:
                key_to_delete = k
                break
                
    if key_to_delete:
        del admins[key_to_delete]
        save_admins(admins_data)
        broadcast_update("accounts")
        log_audit_event("accounts.delete", "accounts", f"Removed administrator account '{target_id}'", target=f"Admin {target_id}", details={"target_id": target_id, "key": key_to_delete}, username=username)
        return jsonify({"message": f"Admin account '{target_id}' removed successfully."})
    return jsonify({"detail": f"Admin account '{target_id}' not found."}), 404

_DEBUG_NON_FINITE_STRINGS = frozenset({
    "nan", "+nan", "-nan",
    "inf", "+inf", "-inf",
    "infinity", "+infinity", "-infinity",
})

_DEBUG_TEXT_METADATA_FIELDS = frozenset({
    "mode", "reactormode", "status", "state", "name", "version",
    "jobid", "privateserverownerid", "region", "servertype",
    "lastheartbeat", "placeid", "id", "owner", "ownername",
    "scramreason", "tripreason",
})

_DEBUG_SECTION_KEYS = ("Unit1", "Unit2", "Misc")

_DEBUG_FIELD_DESCRIPTIONS = {
    "DemandU1": "Active electrical demand setpoint",
    "DemandU2": "Active electrical demand setpoint",
    "NextDemandU1": "Next scheduled demand setpoint",
    "NextDemandU2": "Next scheduled demand setpoint",
    "Demand": "Legacy demand setpoint",
    "Demand Time Left": "Countdown timer to next demand update",
    "PointsPerSecond": "Points generation rate per second",
    "APRM": "Average Power Range Monitor percentage",
    "RTP": "Reactor Thermal Power percentage",
    "Output": "Generator electrical output",
    "Output (MW)": "Generator electrical output (MW)",
    "ElectricOutputMW": "Grid electrical output (MW)",
    "PradDoSieci": "Unit 2 grid electrical power (MW)",
    "Reactor Temp": "Reactor core temperature",
    "ReactorLevel": "Reactor water level",
    "Pressure": "Reactor vessel pressure",
    "Recirc1": "Recirculation pump 1 speed",
    "Recirc2": "Recirculation pump 2 speed",
    "FWP1": "Feedwater pump 1 speed",
    "FWP2": "Feedwater pump 2 speed",
    "TurbineHealth": "Turbine health percentage",
    "EstimatedFuel": "Estimated core fuel percentage",
    "Total points/second": "Plant points/sec rate",
    "PlayerCount": "Player count",
}

_DEBUG_NUMERIC_ROOT_FIELDS = frozenset({
    "Demand", "Total points/second", "PlayerCount", "FPS", "Ping", "Uptime",
})


def _sanitize_debug_json(obj: Any) -> Any:
    """Recursively replace non-finite floats (NaN/Inf) with readable strings so JSON responses stay strict RFC 8259."""
    if isinstance(obj, float):
        if math.isnan(obj):
            return "NaN"
        if math.isinf(obj):
            return "Infinity" if obj > 0 else "-Infinity"
        return obj
    if isinstance(obj, dict):
        return {k: _sanitize_debug_json(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_sanitize_debug_json(v) for v in obj]
    return obj


def _inspect_debug_field(
    ts: str,
    scope: str,
    field_name: str,
    val: Any,
    expect_numeric: bool = True,
) -> dict[str, Any] | None:
    if val is None or isinstance(val, bool):
        return None

    field_desc = _DEBUG_FIELD_DESCRIPTIONS.get(field_name, "")

    if isinstance(val, float):
        if math.isnan(val) or math.isinf(val):
            is_nan = math.isnan(val)
            label = "NaN" if is_nan else ("Infinity" if val > 0 else "-Infinity")
            return {
                "timestamp": ts,
                "unit": scope,
                "field": field_name,
                "field_desc": field_desc,
                "type": "float",
                "subtype": "float_nan" if is_nan else "float_inf",
                "is_roblox_nan": is_nan,
                "is_non_finite": True,
                "severity": "CRITICAL",
                "keys": [],
                "raw_value": label,
                "message": f"{scope}.{field_name} has a non-finite floating-point value ({label}).",
            }
        return None

    if isinstance(val, int):
        return None

    if isinstance(val, dict):
        v_lower = str(val.get("v", "")).strip().lower()
        is_roblox_nan = v_lower in ("nan", "+nan", "-nan")
        is_roblox_inf = v_lower in ("inf", "+inf", "-inf", "infinity", "+infinity", "-infinity")
        is_typed_num = "t" in val and "v" in val

        if is_roblox_nan:
            subtype = "roblox_nan_dict"
            message = (
                f"{scope}.{field_name} received Roblox serialized NaN float {json.dumps(_sanitize_debug_json(val))} "
                f"(typed numeric object representing 'nan' from division by zero or uninitialized float). "
                f"Passing this dictionary into float() triggers TypeError: float() argument must be a string or a real number, not 'dict'."
            )
        elif is_roblox_inf:
            subtype = "roblox_inf_dict"
            message = (
                f"{scope}.{field_name} received Roblox serialized Infinity float {json.dumps(_sanitize_debug_json(val))}."
            )
        elif is_typed_num:
            subtype = "typed_numeric_dict"
            message = (
                f"{scope}.{field_name} received typed numeric dictionary {json.dumps(_sanitize_debug_json(val))} "
                f"instead of a plain number."
            )
        else:
            subtype = "dict"
            message = (
                f"{scope}.{field_name} received a dictionary object {json.dumps(_sanitize_debug_json(val))} "
                f"(keys: {list(val.keys())}) instead of a numeric value."
            )

        return {
            "timestamp": ts,
            "unit": scope,
            "field": field_name,
            "field_desc": field_desc,
            "type": "dict",
            "subtype": subtype,
            "is_roblox_nan": is_roblox_nan,
            "is_non_finite": is_roblox_nan or is_roblox_inf,
            "severity": "CRITICAL",
            "keys": list(val.keys()),
            "raw_value": _sanitize_debug_json(val),
            "message": message,
        }

    if isinstance(val, list):
        return {
            "timestamp": ts,
            "unit": scope,
            "field": field_name,
            "field_desc": field_desc,
            "type": "list",
            "subtype": "list",
            "is_roblox_nan": False,
            "is_non_finite": False,
            "severity": "CRITICAL",
            "keys": [],
            "raw_value": _sanitize_debug_json(val),
            "message": f"{scope}.{field_name} received a list instead of a numeric value.",
        }

    if isinstance(val, str):
        cleaned = val.strip().lower()
        if cleaned in _DEBUG_NON_FINITE_STRINGS:
            is_nan = "nan" in cleaned
            return {
                "timestamp": ts,
                "unit": scope,
                "field": field_name,
                "field_desc": field_desc,
                "type": "str",
                "subtype": "str_nan" if is_nan else "str_inf",
                "is_roblox_nan": is_nan,
                "is_non_finite": True,
                "severity": "CRITICAL",
                "keys": [],
                "raw_value": val,
                "message": f"{scope}.{field_name} received non-finite string '{val}'.",
            }
        if expect_numeric and field_name.lower() not in _DEBUG_TEXT_METADATA_FIELDS:
            try:
                parsed_f = float(val)
                if math.isnan(parsed_f) or math.isinf(parsed_f):
                    is_nan = math.isnan(parsed_f)
                    return {
                        "timestamp": ts,
                        "unit": scope,
                        "field": field_name,
                        "field_desc": field_desc,
                        "type": "str",
                        "subtype": "str_nan" if is_nan else "str_inf",
                        "is_roblox_nan": is_nan,
                        "is_non_finite": True,
                        "severity": "CRITICAL",
                        "keys": [],
                        "raw_value": val,
                        "message": f"{scope}.{field_name} parses to a non-finite float ('{val}').",
                    }
            except ValueError:
                return {
                    "timestamp": ts,
                    "unit": scope,
                    "field": field_name,
                    "field_desc": field_desc,
                    "type": "str",
                    "subtype": "invalid_str",
                    "is_roblox_nan": False,
                    "is_non_finite": False,
                    "severity": "WARNING",
                    "keys": [],
                    "raw_value": val,
                    "message": f"{scope}.{field_name} is an unparseable non-numeric string '{val}'.",
                }
        return None

    return {
        "timestamp": ts,
        "unit": scope,
        "field": field_name,
        "field_desc": field_desc,
        "type": type(val).__name__,
        "subtype": "unexpected_type",
        "is_roblox_nan": False,
        "is_non_finite": False,
        "severity": "WARNING",
        "keys": [],
        "raw_value": str(val),
        "message": f"{scope}.{field_name} has unexpected type '{type(val).__name__}'.",
    }


def analyze_server_state_anomalies(snapshots: dict[str, Any], include_summary: bool = True) -> dict[str, Any]:
    if not isinstance(snapshots, dict):
        return {
            "total_snapshots": 0,
            "anomalous_snapshots_count": 0,
            "total_anomalies": 1,
            "has_dict_demand": False,
            "has_non_finite": False,
            "anomalies": [{
                "timestamp": "N/A",
                "unit": "Root",
                "field": "snapshots",
                "type": type(snapshots).__name__,
                "severity": "CRITICAL",
                "keys": [],
                "raw_value": str(snapshots),
                "message": f"Snapshots root is of type '{type(snapshots).__name__}', expected dictionary."
            }],
            "snapshots_summary": []
        }

    sorted_ts = sorted([k for k in snapshots.keys() if not str(k).startswith('_')])
    anomalies: list[dict[str, Any]] = []
    snapshots_summary: list[dict[str, Any]] = []
    anomalous_snapshots_set = set()

    for ts in sorted_ts:
        st = snapshots.get(ts)
        snap_anomalies = []
        if not isinstance(st, dict):
            anom = {
                "timestamp": ts,
                "unit": "Root",
                "field": "state",
                "type": type(st).__name__,
                "severity": "CRITICAL",
                "keys": [],
                "raw_value": str(st),
                "message": f"Snapshot state is of type '{type(st).__name__}' instead of a dictionary."
            }
            anomalies.append(anom)
            snap_anomalies.append(anom)
            anomalous_snapshots_set.add(ts)
            continue

        for section_key in _DEBUG_SECTION_KEYS:
            ust = st.get(section_key)
            if ust is None:
                continue
            if not isinstance(ust, dict):
                anom = {
                    "timestamp": ts,
                    "unit": section_key,
                    "field": section_key,
                    "type": type(ust).__name__,
                    "severity": "CRITICAL",
                    "keys": [],
                    "raw_value": str(ust),
                    "message": f"{section_key} state is of type '{type(ust).__name__}' instead of a dictionary."
                }
                anomalies.append(anom)
                snap_anomalies.append(anom)
                anomalous_snapshots_set.add(ts)
                continue

            for field_name, val in ust.items():
                if str(field_name).startswith('_'):
                    continue
                anom = _inspect_debug_field(ts, section_key, str(field_name), val, expect_numeric=True)
                if anom is not None:
                    anomalies.append(anom)
                    snap_anomalies.append(anom)
                    anomalous_snapshots_set.add(ts)

        for rf_name, rval in st.items():
            if rf_name in _DEBUG_SECTION_KEYS or str(rf_name).startswith('_'):
                continue
            anom = _inspect_debug_field(
                ts,
                "Root",
                str(rf_name),
                rval,
                expect_numeric=(rf_name in _DEBUG_NUMERIC_ROOT_FIELDS),
            )
            if anom is not None:
                anomalies.append(anom)
                snap_anomalies.append(anom)
                anomalous_snapshots_set.add(ts)

        if include_summary:
            u1_st = st.get("Unit1", {}) if isinstance(st.get("Unit1"), dict) else {}
            u2_st = st.get("Unit2", {}) if isinstance(st.get("Unit2"), dict) else {}
            u1_dem_val = u1_st.get("DemandU1") if "DemandU1" in u1_st else u1_st.get("Demand")
            u2_dem_val = u2_st.get("DemandU2") if "DemandU2" in u2_st else u2_st.get("Demand")
            ensure_unit_fuel_level("Unit1", u1_st)
            ensure_unit_fuel_level("Unit2", u2_st)

            u1_out_val = u1_st.get("Output (MW)", u1_st.get("Output", u1_st.get("ElectricOutputMW", "N/A")))
            u2_out_val = u2_st.get("Output (MW)", u2_st.get("Output", u2_st.get("ElectricOutputMW", "N/A")))

            snapshots_summary.append({
                "timestamp": ts,
                "has_anomaly": len(snap_anomalies) > 0,
                "anomaly_count": len(snap_anomalies),
                "anomalies": snap_anomalies,
                "has_dict_demand": any(a["type"] == "dict" and "Demand" in a["field"] for a in snap_anomalies),
                "is_roblox_nan": any(a.get("is_roblox_nan") for a in snap_anomalies),
                "is_non_finite": any(a.get("is_non_finite") for a in snap_anomalies),
                "u1_demand_type": type(u1_dem_val).__name__ if u1_dem_val is not None else "None",
                "u1_demand_val": str(_sanitize_debug_json(u1_dem_val)) if not isinstance(u1_dem_val, (dict, list)) else json.dumps(_sanitize_debug_json(u1_dem_val)),
                "u2_demand_type": type(u2_dem_val).__name__ if u2_dem_val is not None else "None",
                "u2_demand_val": str(_sanitize_debug_json(u2_dem_val)) if not isinstance(u2_dem_val, (dict, list)) else json.dumps(_sanitize_debug_json(u2_dem_val)),
                "u1_aprm": _sanitize_debug_json(u1_st.get("APRM", "N/A")),
                "u2_aprm": _sanitize_debug_json(u2_st.get("APRM", "N/A")),
                "u1_out": _sanitize_debug_json(u1_out_val),
                "u2_out": _sanitize_debug_json(u2_out_val),
                "u1_fuel": _sanitize_debug_json(u1_st.get("EstimatedFuel")),
                "u2_fuel": _sanitize_debug_json(u2_st.get("EstimatedFuel")),
            })

    first_anom_snap = None
    if anomalous_snapshots_set:
        sorted_anom_ts = sorted(list(anomalous_snapshots_set))
        first_anom_snap = {
            "timestamp": sorted_anom_ts[0],
            "state": _sanitize_debug_json(snapshots.get(sorted_anom_ts[0])) if include_summary else None,
        }

    return {
        "total_snapshots": len(sorted_ts),
        "anomalous_snapshots_count": len(anomalous_snapshots_set),
        "total_anomalies": len(anomalies),
        "has_dict_demand": any(a["type"] == "dict" and "Demand" in a["field"] for a in anomalies),
        "has_non_finite": any(a.get("is_non_finite") for a in anomalies),
        "anomalies": anomalies,
        "first_anomaly": anomalies[0] if anomalies else None,
        "first_anomalous_snapshot": first_anom_snap,
        "earliest_timestamp": sorted_ts[0] if sorted_ts else None,
        "latest_timestamp": sorted_ts[-1] if sorted_ts else None,
        "earliest_state": _sanitize_debug_json(snapshots.get(sorted_ts[0])) if (include_summary and sorted_ts) else None,
        "latest_state": _sanitize_debug_json(snapshots.get(sorted_ts[-1])) if (include_summary and sorted_ts) else None,
        "snapshots_summary": snapshots_summary,
    }

def diagnose_server_snapshots(job_id_query: str) -> dict[str, Any]:
    query = (job_id_query or "").strip()
    if not query:
        return {"found": False, "error": "No Server Job ID provided."}

    clean_q = query.lower()
    matched_job_id = None
    snapshots: dict[str, Any] = {}
    source_location = ""
    is_live = False

    if core._sc_latest_data and isinstance(core._sc_latest_data, dict):
        for s in core._sc_latest_data.get('data', {}).get('servers', []):
            jid = str(s.get('jobId') or "")
            if jid.lower() == clean_q or jid.lower().startswith(clean_q) or clean_q in jid.lower():
                matched_job_id = jid
                hb = s.get('lastHeartbeat') or datetime.now(timezone.utc).isoformat()
                snapshots[hb] = s.get('state') or {}
                source_location = "Live Memory Cache (core._sc_latest_data)"
                is_live = True
                break

    servers_data = get_sc_data("servers.json") or {}
    if isinstance(servers_data, dict):
        if matched_job_id and matched_job_id in servers_data and isinstance(servers_data[matched_job_id], dict):
            # Merge historical active snapshots with the latest live heartbeat
            merged = dict(servers_data[matched_job_id])
            merged.update(snapshots)
            snapshots = merged
            source_location = "Live Memory + servers.json (active cache)"
        elif not snapshots:
            if query in servers_data and isinstance(servers_data[query], dict):
                matched_job_id = query
                snapshots = dict(servers_data[query])
                source_location = "servers.json (active cache)"
            else:
                for jid, snaps in safe_dict_items(servers_data):
                    if str(jid).startswith('_') or not isinstance(snaps, dict):
                        continue
                    if jid.lower() == clean_q or jid.lower().startswith(clean_q) or clean_q in jid.lower():
                        matched_job_id = jid
                        snapshots = dict(snaps)
                        source_location = "servers.json (active cache)"
                        break

    if not snapshots:
        idx_jid, date_str = lookup_archive_server_date(query)
        if idx_jid and date_str:
            matched_job_id = idx_jid
            for ext in (".json.gz", ".json"):
                target_rel = os.path.join("archives", f"servers_{date_str}{ext}")
                full_path = os.path.join(ARCHIVES_DIR, f"servers_{date_str}{ext}")
                if os.path.exists(full_path):
                    day_data = get_sc_data(target_rel)
                    if isinstance(day_data, dict) and idx_jid in day_data:
                        snapshots = dict(day_data[idx_jid])
                        source_location = f"data/archives/servers_{date_str}{ext} (via index)"
                        break

    if not snapshots and os.path.exists(ARCHIVES_DIR):
        try:
            archive_files = sorted(os.listdir(ARCHIVES_DIR), reverse=True)
            for fname in archive_files:
                if not (fname.endswith(".json") or fname.endswith(".json.gz")):
                    continue
                fpath = os.path.join(ARCHIVES_DIR, fname)
                try:
                    if fname.endswith(".gz"):
                        with gzip.open(fpath, "rt", encoding="utf-8") as gf:
                            day_data = json.load(gf)
                    else:
                        with open(fpath, "r", encoding="utf-8") as jf:
                            day_data = json.load(jf)
                    if isinstance(day_data, dict):
                        target_id = None
                        if query in day_data:
                            target_id = query
                        else:
                            for jid in day_data.keys():
                                if jid.lower() == clean_q or jid.lower().startswith(clean_q) or clean_q in jid.lower():
                                    target_id = jid
                                    break
                        if target_id and isinstance(day_data[target_id], dict):
                            matched_job_id = target_id
                            snapshots = dict(day_data[target_id])
                            source_location = f"data/archives/{fname} (archive file scan)"
                            break
                except Exception as arc_ex:
                    logger.debug(f"Error reading archive file {fname} during debug scan: {arc_ex}")
        except Exception as scan_ex:
            logger.warning(f"Error during deep archive scan for {query}: {scan_ex}")

    matching_errors = []
    try:
        errors_path = os.path.join(DATA_DIR, "errors.json")
        if os.path.exists(errors_path):
            with open(errors_path, "r", encoding="utf-8") as ef:
                err_content = json.load(ef)
                for err in err_content.get("errors", []):
                    err_str = json.dumps(err).lower()
                    if clean_q in err_str or (matched_job_id and matched_job_id.lower() in err_str):
                        matching_errors.append(err)
    except Exception:
        pass

    if not snapshots or not matched_job_id:
        return {
            "found": False,
            "query": query,
            "searched_locations": [
                "Memory Cache (core._sc_latest_data)",
                "servers.json",
                f"archives_index.json ({len(core._sc_archive_server_index)} index entries)",
                f"data/archives/ ({len(os.listdir(ARCHIVES_DIR)) if os.path.exists(ARCHIVES_DIR) else 0} archive files)",
            ],
            "matching_errors": matching_errors,
            "message": f"Server '{query}' was not located in any active storage tiers or archive files."
        }

    analysis = analyze_server_state_anomalies(snapshots)
    persistent_data = load_persistent_servers()
    is_persistent = matched_job_id in persistent_data.get("persistent", {})
    meta = snapshots.get("_meta") or core._sc_server_meta.get(matched_job_id, {})
    if not meta or not meta.get("snapshot_count"):
        meta = build_server_metadata(matched_job_id, snapshots, existing_meta=meta)
        core._sc_server_meta[matched_job_id] = meta
    clean_snapshots = {k: v for k, v in snapshots.items() if not str(k).startswith('_')}
    fuel_eval = evaluate_server_fuel(clean_snapshots)

    return {
        "found": True,
        "job_id": matched_job_id,
        "query": query,
        "source": source_location,
        "is_live": is_live,
        "is_persistent": is_persistent,
        "meta": _sanitize_debug_json(meta),
        "snapshots": _sanitize_debug_json(clean_snapshots),
        "fuel_assessment": _sanitize_debug_json(fuel_eval.to_dict()),
        **analysis,
        "matching_errors": matching_errors,
    }


def _collect_non_archived_servers() -> tuple[dict[str, dict[str, Any]], set[str]]:
    """Collects all uncompressed active servers from servers.json and live memory (excludes data/archives/)."""
    combined: dict[str, dict[str, Any]] = {}
    live_ids: set[str] = set()

    servers_data = get_sc_data("servers.json") or {}
    if isinstance(servers_data, dict):
        for jid, snaps in safe_dict_items(servers_data):
            if str(jid).startswith('_') or not isinstance(snaps, dict):
                continue
            combined[str(jid)] = dict(snaps)

    if core._sc_latest_data and isinstance(core._sc_latest_data, dict):
        for s in core._sc_latest_data.get("data", {}).get("servers", []):
            if not isinstance(s, dict):
                continue
            jid = str(s.get("jobId") or "").strip()
            if not jid:
                continue
            live_ids.add(jid)
            hb = s.get("lastHeartbeat") or datetime.now(timezone.utc).isoformat()
            st = s.get("state") or {}
            entry = combined.setdefault(jid, {})
            entry[hb] = st

    return combined, live_ids


def scan_non_archived_servers() -> dict[str, Any]:
    """Scans all non-archived servers (servers.json + live memory) for snapshots containing bad/invalid data."""
    t0 = time.perf_counter()
    combined, live_ids = _collect_non_archived_servers()

    total_snapshots_scanned = 0
    total_anomalies = 0
    affected: list[dict[str, Any]] = []

    for jid, snaps in combined.items():
        analysis = analyze_server_state_anomalies(snaps, include_summary=False)
        snap_count = analysis.get("total_snapshots", 0)
        total_snapshots_scanned += snap_count

        anom_count = analysis.get("total_anomalies", 0)
        if anom_count <= 0:
            continue

        total_anomalies += anom_count
        anoms = analysis.get("anomalies", [])
        affected_fields = sorted({
            f"{a.get('unit', 'Root')}.{a.get('field', '?')}"
            for a in anoms
        })
        anomaly_types = sorted({
            str(a.get("subtype") or a.get("type") or "unknown")
            for a in anoms
        })
        first_anom = analysis.get("first_anomaly") or {}
        first_anom_snap = analysis.get("first_anomalous_snapshot") or {}

        is_live = jid in live_ids
        in_disk = jid in (get_sc_data("servers.json") or {})
        if is_live and in_disk:
            source = "Live + servers.json"
        elif is_live:
            source = "Live Memory"
        else:
            source = "servers.json"

        affected.append({
            "job_id": jid,
            "short_id": jid[:8] if len(jid) >= 8 else jid,
            "is_live": is_live,
            "source": source,
            "total_snapshots": snap_count,
            "anomalous_snapshots_count": analysis.get("anomalous_snapshots_count", 0),
            "total_anomalies": anom_count,
            "has_roblox_nan": any(a.get("is_roblox_nan") for a in anoms),
            "has_non_finite": bool(analysis.get("has_non_finite")),
            "has_dict_demand": bool(analysis.get("has_dict_demand")),
            "affected_fields": affected_fields,
            "anomaly_types": anomaly_types,
            "latest_timestamp": analysis.get("latest_timestamp"),
            "first_anomaly_timestamp": first_anom_snap.get("timestamp") or first_anom.get("timestamp"),
            "sample_field": f"{first_anom.get('unit', 'Root')}.{first_anom.get('field', '?')}",
            "sample_message": first_anom.get("message", ""),
            "sample_raw_value": _sanitize_debug_json(first_anom.get("raw_value")),
        })

    affected.sort(
        key=lambda item: (
            1 if item["is_live"] else 0,
            item["total_anomalies"],
            item["latest_timestamp"] or "",
        ),
        reverse=True,
    )

    elapsed_ms = int(round((time.perf_counter() - t0) * 1000))
    return {
        "scanned_servers": len(combined),
        "live_servers_count": len(live_ids),
        "scanned_snapshots": total_snapshots_scanned,
        "affected_servers_count": len(affected),
        "total_anomalies": total_anomalies,
        "scan_duration_ms": elapsed_ms,
        "sources": ["Live Memory Cache", "servers.json (uncompressed active cache)"],
        "servers": affected,
    }


def list_non_archived_servers(limit: int = 80) -> list[dict[str, Any]]:
    """Lightweight list of active non-archived servers for quick picker/autocomplete in Debug Inspector."""
    combined, live_ids = _collect_non_archived_servers()
    items: list[dict[str, Any]] = []
    for jid, snaps in combined.items():
        ts_keys = [str(k) for k in snaps.keys() if not str(k).startswith('_')]
        latest_ts = max(ts_keys) if ts_keys else ""
        items.append({
            "job_id": jid,
            "short_id": jid[:8] if len(jid) >= 8 else jid,
            "is_live": jid in live_ids,
            "snapshot_count": len(ts_keys),
            "latest_timestamp": latest_ts,
        })
    items.sort(key=lambda x: (1 if x["is_live"] else 0, x["latest_timestamp"]), reverse=True)
    return items[:limit]

@app.route("/admin/debug", methods=["GET"])
@admin_required
def view_debug_dashboard(username):
    if not has_permission(username, "debug"):
        return redirect("/admin")
    discord_id = session.get("discord_id") or username
    notifier_cfg = get_admin_notifier_config(discord_id)
    initial_job_id = request.args.get("job_id") or request.args.get("server") or request.args.get("q") or ""
    return render_template(
        "admin_panel.html",
        username=username,
        discord_id=session.get("discord_id") or "",
        active_view="debug",
        is_root=is_root_user(username),
        permissions=get_user_permissions(username),
        me=admin_panel_identity(username),
        notifier=notifier_cfg,
        initial_debug_job_id=initial_job_id,
    )

@app.route("/admin/debug/scan_active", methods=["GET"])
@admin_required
def api_debug_scan_active(username):
    if not has_permission(username, "debug"):
        return jsonify({"detail": "Forbidden - Root privileges required"}), 403
    return jsonify(scan_non_archived_servers())

@app.route("/admin/debug/active_servers", methods=["GET"])
@admin_required
def api_debug_active_servers(username):
    if not has_permission(username, "debug"):
        return jsonify({"detail": "Forbidden - Root privileges required"}), 403
    return jsonify({"servers": list_non_archived_servers()})

@app.route("/admin/debug/server/<path:job_id>", methods=["GET"])
@admin_required
def api_debug_server(username, job_id):
    if not has_permission(username, "debug"):
        return jsonify({"detail": "Forbidden - Root privileges required"}), 403
    result = diagnose_server_snapshots(job_id)
    return jsonify(result)

@app.route("/admin/debug/analyze_payload", methods=["POST"])
@admin_required
def api_debug_analyze_payload(username):
    if not has_permission(username, "debug"):
        return jsonify({"detail": "Forbidden - Root privileges required"}), 403
    try:
        req_json = request.get_json(silent=True) or {}
    except Exception as e:
        return jsonify({"error": f"Invalid JSON body: {e}"}), 400

    payload = req_json.get("payload") if isinstance(req_json, dict) and "payload" in req_json else req_json
    server_raw = None
    if isinstance(payload, dict):
        if "state" in payload and isinstance(payload["state"], dict):
            server_raw = payload
            server_state = dict(payload["state"])
            hb = payload.get("lastHeartbeat") or datetime.now(timezone.utc).isoformat()
            snapshots = {hb: server_state}
            matched_job_id = str(payload.get("jobId") or payload.get("id") or req_json.get("job_id", "Custom Payload"))
        elif "Unit1" in payload or "Unit2" in payload:
            now_ts = datetime.now(timezone.utc).isoformat()
            snapshots = {now_ts: payload}
            matched_job_id = str(req_json.get("job_id", "Custom Payload")) if isinstance(req_json, dict) else "Custom Payload"
        else:
            snapshots = payload
            matched_job_id = str(req_json.get("job_id", "Custom Payload")) if isinstance(req_json, dict) else "Custom Payload"
    else:
        snapshots = {}
        matched_job_id = "Custom Payload"

    analysis = analyze_server_state_anomalies(snapshots)
    meta = build_server_metadata(matched_job_id, snapshots, server_raw=server_raw)
    clean_snapshots = {k: v for k, v in snapshots.items() if not str(k).startswith('_')}
    return jsonify({
        "found": True,
        "job_id": matched_job_id,
        "source": "Custom Injected State Payload",
        "is_live": False,
        "is_persistent": False,
        "meta": _sanitize_debug_json(meta),
        "snapshots": _sanitize_debug_json(clean_snapshots),
        **analysis,
        "matching_errors": []
    })

def _parse_global_snapshot_metrics(ts: str, entry: Any, mw_threshold: float, pps_threshold: float) -> dict[str, Any]:
    reasons: list[str] = []
    if not isinstance(entry, dict):
        return {
            "timestamp": ts,
            "u1_mw": None,
            "u2_mw": None,
            "total_mw": None,
            "u1_pps": None,
            "u2_pps": None,
            "total_pps": None,
            "is_outlier": True,
            "reasons": ["Invalid non-object entry"],
            "raw": entry,
        }

    raw_u1 = entry.get("unit1")
    raw_u2 = entry.get("unit2")
    u1: dict[str, Any] = raw_u1 if isinstance(raw_u1, dict) else {}
    u2: dict[str, Any] = raw_u2 if isinstance(raw_u2, dict) else {}

    def _num(d: dict[str, Any], key: str, label: str) -> float:
        raw_v: Any = d.get(key, 0)
        if isinstance(raw_v, dict) and raw_v.get("t") == "numeric" and "v" in raw_v:
            raw_v = raw_v.get("v")
        if isinstance(raw_v, bool) or not isinstance(raw_v, (int, float, str)):
            reasons.append(f"{label} non-numeric ({raw_v!r})")
            return float("nan")
        try:
            v = float(raw_v)
        except (TypeError, ValueError):
            reasons.append(f"{label} non-numeric ({raw_v!r})")
            return float("nan")
        if not math.isfinite(v):
            reasons.append(f"{label} non-finite ({raw_v!r})")
        elif v < -1000.0:
            reasons.append(f"{label} < -1000 ({v:g})")
        return v

    u1_mw = _num(u1, "megawatts", "U1 MW")
    u2_mw = _num(u2, "megawatts", "U2 MW")
    u1_pps = _num(u1, "pointsPerSecond", "U1 PPS")
    u2_pps = _num(u2, "pointsPerSecond", "U2 PPS")

    total_mw = (u1_mw + u2_mw) if (math.isfinite(u1_mw) and math.isfinite(u2_mw)) else float("nan")
    total_pps = (u1_pps + u2_pps) if (math.isfinite(u1_pps) and math.isfinite(u2_pps)) else float("nan")

    if math.isfinite(total_mw) and total_mw > mw_threshold:
        reasons.append(f"Total MW > {mw_threshold:g}")
    elif math.isfinite(u1_mw) and u1_mw > mw_threshold:
        reasons.append(f"U1 MW > {mw_threshold:g}")
    elif math.isfinite(u2_mw) and u2_mw > mw_threshold:
        reasons.append(f"U2 MW > {mw_threshold:g}")

    if math.isfinite(total_pps) and total_pps > pps_threshold:
        reasons.append(f"Total PPS > {pps_threshold:g}")
    elif math.isfinite(u1_pps) and u1_pps > pps_threshold:
        reasons.append(f"U1 PPS > {pps_threshold:g}")
    elif math.isfinite(u2_pps) and u2_pps > pps_threshold:
        reasons.append(f"U2 PPS > {pps_threshold:g}")

    def _clean(v: float) -> float | None:
        return round(v, 4) if math.isfinite(v) else None

    return {
        "timestamp": ts,
        "u1_mw": _clean(u1_mw),
        "u2_mw": _clean(u2_mw),
        "total_mw": _clean(total_mw),
        "u1_pps": _clean(u1_pps),
        "u2_pps": _clean(u2_pps),
        "total_pps": _clean(total_pps),
        "is_outlier": len(reasons) > 0,
        "reasons": reasons,
        "raw": _sanitize_debug_json(entry),
    }


def _backup_data_file(filename: str) -> None:
    src = os.path.join(DATA_DIR, filename)
    if not os.path.exists(src):
        return
    try:
        dst = os.path.join(DATA_DIR, f"{filename}.bak")
        with open(src, "rb") as rf, open(dst, "wb") as wf:
            while True:
                chunk = rf.read(1024 * 1024)
                if not chunk:
                    break
                wf.write(chunk)
    except Exception as ex:
        logger.warning(f"[Admin Data] Failed creating backup for {filename}: {ex}")


def _extract_server_snapshot_power(snap: Any) -> tuple[float | None, float | None, float | None, bool]:
    if not isinstance(snap, dict):
        return None, None, None, True
    raw_u1 = snap.get("Unit1")
    raw_u2 = snap.get("Unit2")
    u1: dict[str, Any] = raw_u1 if isinstance(raw_u1, dict) else {}
    u2: dict[str, Any] = raw_u2 if isinstance(raw_u2, dict) else {}
    bad = False

    def _get_mw(u: dict) -> float | None:
        nonlocal bad
        raw = u.get("Megawatts", u.get("Output", 0))
        try:
            v = float(raw)
        except (TypeError, ValueError):
            bad = True
            return None
        if not math.isfinite(v) or v < -1000 or v > 50000:
            bad = True
        return round(v, 2) if math.isfinite(v) else None

    m1 = _get_mw(u1)
    m2 = _get_mw(u2)
    tot = round((m1 or 0.0) + (m2 or 0.0), 2) if (m1 is not None or m2 is not None) else None
    return m1, m2, tot, bad


@app.route("/admin/data", methods=["GET"])
@admin_required
def view_data_editor(username):
    if not has_permission(username, "debug"):
        return redirect("/admin")
    discord_id = session.get("discord_id") or username
    notifier_cfg = get_admin_notifier_config(discord_id)
    return render_template(
        "admin_panel.html",
        username=username,
        discord_id=session.get("discord_id") or "",
        active_view="data",
        is_root=is_root_user(username),
        permissions=get_user_permissions(username),
        me=admin_panel_identity(username),
        notifier=notifier_cfg,
    )


@app.route("/admin/data/global", methods=["GET"])
@admin_required
def api_admin_data_global_list(username):
    if not has_permission(username, "debug"):
        return jsonify({"detail": "Forbidden - Root privileges required"}), 403

    try:
        mw_threshold = float(request.args.get("mw_threshold", "200000"))
    except ValueError:
        mw_threshold = 200000.0
    try:
        pps_threshold = float(request.args.get("pps_threshold", "500"))
    except ValueError:
        pps_threshold = 500.0

    min_mw_raw = (request.args.get("min_mw") or "").strip()
    min_pps_raw = (request.args.get("min_pps") or "").strip()
    min_mw = float(min_mw_raw) if min_mw_raw else None
    min_pps = float(min_pps_raw) if min_pps_raw else None
    only_outliers = (request.args.get("only_outliers") or "").strip().lower() in ("1", "true", "yes")
    q = (request.args.get("q") or "").strip().lower()
    sort_by = (request.args.get("sort") or "total_mw_desc").strip().lower()
    limit = max(1, min(500, request.args.get("limit", 150, type=int) or 150))
    offset = max(0, request.args.get("offset", 0, type=int) or 0)

    raw_global = get_sc_data("global.json") or {}
    if not isinstance(raw_global, dict):
        raw_global = {}

    global_path = os.path.join(DATA_DIR, "global.json")
    file_size = os.path.getsize(global_path) if os.path.exists(global_path) else 0

    all_rows = [
        _parse_global_snapshot_metrics(str(ts), entry, mw_threshold, pps_threshold)
        for ts, entry in raw_global.items()
    ]

    valid_mws = sorted(r["total_mw"] for r in all_rows if r["total_mw"] is not None)
    valid_pps = sorted(r["total_pps"] for r in all_rows if r["total_pps"] is not None)
    outlier_count = sum(1 for r in all_rows if r["is_outlier"])

    def _median(vals: list[float]) -> float | None:
        if not vals:
            return None
        mid = len(vals) // 2
        return vals[mid] if len(vals) % 2 == 1 else round((vals[mid - 1] + vals[mid]) / 2.0, 2)

    stats = {
        "max_total_mw": max(valid_mws) if valid_mws else None,
        "median_total_mw": _median(valid_mws),
        "max_total_pps": max(valid_pps) if valid_pps else None,
        "median_total_pps": _median(valid_pps),
    }

    filtered = []
    for r in all_rows:
        if only_outliers and not r["is_outlier"]:
            continue
        if q and q not in r["timestamp"].lower():
            continue
        if min_mw is not None and (r["total_mw"] is None or r["total_mw"] < min_mw):
            continue
        if min_pps is not None and (r["total_pps"] is None or r["total_pps"] < min_pps):
            continue
        filtered.append(r)

    sort_field_map = {
        "total_mw": "total_mw",
        "u1_mw": "u1_mw",
        "u2_mw": "u2_mw",
        "total_pps": "total_pps",
    }
    if sort_by == "ts_asc":
        filtered.sort(key=lambda r: r["timestamp"])
    elif sort_by == "ts_desc":
        filtered.sort(key=lambda r: r["timestamp"], reverse=True)
    else:
        is_asc = sort_by.endswith("_asc")
        base_key = sort_by[:-4] if is_asc else (sort_by[:-5] if sort_by.endswith("_desc") else "total_mw")
        field = sort_field_map.get(base_key, "total_mw")
        if is_asc:
            filtered.sort(key=lambda r: (0 if r[field] is None else 1, r[field] if r[field] is not None else float("-inf"), r["timestamp"]))
        else:
            filtered.sort(key=lambda r: (1 if r[field] is None else 0, r[field] if r[field] is not None else float("inf"), r["timestamp"]), reverse=True)

    page = filtered[offset:offset + limit]
    return jsonify({
        "total_count": len(all_rows),
        "filtered_count": len(filtered),
        "outlier_count": outlier_count,
        "file_size_bytes": file_size,
        "stats": stats,
        "snapshots": page,
    })

@app.route("/admin/data/global/chart", methods=["GET"])
@admin_required
def api_admin_data_global_chart(username):
    if not has_permission(username, "debug"):
        return jsonify({"detail": "Forbidden - Root privileges required"}), 403

    try:
        mw_threshold = float(request.args.get("mw_threshold", "200000"))
    except ValueError:
        mw_threshold = 200000.0
    try:
        pps_threshold = float(request.args.get("pps_threshold", "500"))
    except ValueError:
        pps_threshold = 500.0
    try:
        window_hours = float(request.args.get("window_hours", "24"))
    except ValueError:
        window_hours = 24.0
    max_points = max(200, min(3000, request.args.get("max_points", 1200, type=int) or 1200))

    raw_global = get_sc_data("global.json") or {}
    if not isinstance(raw_global, dict):
        raw_global = {}

    cutoff_iso = None
    if window_hours > 0:
        cutoff_dt = datetime.now(timezone.utc) - timedelta(hours=window_hours)
        cutoff_iso = cutoff_dt.isoformat()

    items = sorted(raw_global.items(), key=lambda kv: str(kv[0]))
    if cutoff_iso is not None:
        items = [(ts, entry) for ts, entry in items if str(ts) >= cutoff_iso]

    parsed_rows = []
    outlier_indices: set[int] = set()
    for idx, (ts, entry) in enumerate(items):
        row = _parse_global_snapshot_metrics(str(ts), entry, mw_threshold, pps_threshold)
        try:
            dt = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
            epoch_ms = int(dt.timestamp() * 1000)
        except Exception:
            epoch_ms = idx * 60000
        row["epoch_ms"] = epoch_ms
        row.pop("raw", None)
        parsed_rows.append(row)
        if row["is_outlier"]:
            outlier_indices.add(idx)

    total_in_window = len(parsed_rows)
    if total_in_window <= max_points:
        selected = parsed_rows
    else:
        keep_indices: set[int] = set(outlier_indices)
        keep_indices.add(0)
        keep_indices.add(total_in_window - 1)
        remaining_budget = max(100, max_points - len(keep_indices))
        step = max(1.0, total_in_window / remaining_budget)
        pos = 0.0
        while int(pos) < total_in_window:
            keep_indices.add(int(pos))
            pos += step
        selected = [parsed_rows[i] for i in sorted(keep_indices)]

    return jsonify({
        "window_hours": window_hours,
        "window_total": total_in_window,
        "window_outliers": len(outlier_indices),
        "returned_count": len(selected),
        "points": selected,
    })

@app.route("/admin/data/global/origin", methods=["GET"])
@admin_required
def api_admin_data_global_origin(username):
    if not has_permission(username, "debug"):
        return jsonify({"detail": "Forbidden - Root privileges required"}), 403

    ts_raw = (request.args.get("timestamp") or "").strip()
    if not ts_raw:
        return jsonify({"detail": "timestamp query parameter is required."}), 400
    ts_norm = re.sub(r" (\d{2}:\d{2})$", r"+\1", ts_raw)

    try:
        target_dt = datetime.fromisoformat(ts_norm.replace("Z", "+00:00"))
        target_epoch = target_dt.timestamp()
        date_str = target_dt.strftime("%Y-%m-%d")
    except Exception:
        return jsonify({"detail": "Invalid ISO timestamp."}), 400

    window_sec = max(15.0, min(600.0, request.args.get("window_sec", 120.0, type=float) or 120.0))

    def _scan_server_map(srv_map: dict, source_label: str) -> list[dict[str, Any]]:
        hits: list[dict[str, Any]] = []
        if not isinstance(srv_map, dict):
            return hits
        for jid, snaps in srv_map.items():
            if not isinstance(snaps, dict):
                continue
            best_hit = None
            best_delta = float("inf")
            for snap_ts, snap_state in snaps.items():
                if str(snap_ts).startswith("_") or not isinstance(snap_state, dict):
                    continue
                try:
                    s_epoch = datetime.fromisoformat(str(snap_ts).replace("Z", "+00:00")).timestamp()
                except Exception:
                    continue
                delta = abs(s_epoch - target_epoch)
                if delta > window_sec:
                    continue
                for u_label in ("Unit1", "Unit2"):
                    u = snap_state.get(u_label)
                    if not isinstance(u, dict):
                        continue
                    raw_mw = u.get("Output (MW)", u.get("Output", u.get("PradDoSieci", u.get("Power"))))
                    raw_pps = u.get("Points/second", u.get("pointsPerSecond"))
                    mw_val = core._extract_chart_numeric(raw_mw)
                    pps_val = core._extract_chart_numeric(raw_pps)

                    reasons = []
                    if raw_mw is not None and mw_val is None:
                        reasons.append(f"{u_label} MW non-numeric/NaN")
                    elif mw_val is not None:
                        if not math.isfinite(mw_val):
                            reasons.append(f"{u_label} MW={'+inf' if mw_val > 0 else '-inf'}")
                        elif mw_val > 10_000.0 or mw_val < -1_000.0:
                            reasons.append(f"{u_label} MW={mw_val:.2e}" if abs(mw_val) >= 1e6 else f"{u_label} MW={mw_val:g}")

                    if raw_pps is not None and pps_val is None:
                        reasons.append(f"{u_label} PPS non-numeric/NaN")
                    elif pps_val is not None:
                        if not math.isfinite(pps_val):
                            reasons.append(f"{u_label} PPS={'+inf' if pps_val > 0 else '-inf'}")
                        elif pps_val > 10.0 or pps_val < -1_000.0:
                            reasons.append(f"{u_label} PPS={pps_val:g}")

                    if reasons and delta < best_delta:
                        best_delta = delta
                        best_hit = {
                            "job_id": str(jid),
                            "unit": u_label,
                            "snapshot_timestamp": str(snap_ts),
                            "delta_seconds": round(delta, 1),
                            "mw": ("+inf" if (mw_val is not None and math.isinf(mw_val) and mw_val > 0)
                                   else ("-inf" if (mw_val is not None and math.isinf(mw_val) and mw_val < 0)
                                         else (round(mw_val, 2) if (mw_val is not None and math.isfinite(mw_val)) else None))),
                            "pps": ("+inf" if (pps_val is not None and math.isinf(pps_val) and pps_val > 0)
                                    else ("-inf" if (pps_val is not None and math.isinf(pps_val) and pps_val < 0)
                                          else (round(pps_val, 2) if (pps_val is not None and math.isfinite(pps_val)) else None))),
                            "reasons": reasons,
                            "source": source_label,
                        }
            if best_hit is not None:
                hits.append(best_hit)
        return hits

    matches = _scan_server_map(get_sc_data("servers.json") or {}, "servers.json")

    if not matches:
        archives_dir = os.path.join(DATA_DIR, "archives")
        for candidate in (f"servers_{date_str}.json.gz", f"servers_{date_str}.json"):
            full_p = os.path.join(archives_dir, candidate)
            if os.path.exists(full_p):
                rel_p = os.path.join("archives", candidate)
                matches.extend(_scan_server_map(get_sc_data(rel_p) or {}, candidate))
                break

    matches.sort(key=lambda m: m["delta_seconds"])
    return jsonify({
        "timestamp": ts_raw,
        "window_sec": window_sec,
        "matches": matches[:25],
    })


@app.route("/admin/data/global/delete", methods=["POST"])
@admin_required
def api_admin_data_global_delete(username):
    if not has_permission(username, "debug"):
        return jsonify({"detail": "Forbidden - Root privileges required"}), 403

    req_json = request.get_json(silent=True) or {}
    if not isinstance(req_json, dict):
        return jsonify({"detail": "Invalid request body."}), 400

    raw_global = dict(get_sc_data("global.json") or {})
    delete_outliers = bool(req_json.get("delete_outliers"))
    timestamps = req_json.get("timestamps")

    removed_keys: list[str] = []
    if delete_outliers:
        try:
            mw_threshold = float(req_json.get("mw_threshold", 200000))
        except (TypeError, ValueError):
            mw_threshold = 200000.0
        try:
            pps_threshold = float(req_json.get("pps_threshold", 500))
        except (TypeError, ValueError):
            pps_threshold = 500.0

        for ts in list(raw_global.keys()):
            parsed = _parse_global_snapshot_metrics(str(ts), raw_global[ts], mw_threshold, pps_threshold)
            if parsed["is_outlier"]:
                raw_global.pop(ts, None)
                removed_keys.append(str(ts))
    elif isinstance(timestamps, list) and timestamps:
        for ts in timestamps:
            key = str(ts)
            if key in raw_global:
                raw_global.pop(key, None)
                removed_keys.append(key)
    else:
        return jsonify({"detail": "Provide 'timestamps' list or 'delete_outliers': true."}), 400

    if not removed_keys:
        return jsonify({"deleted": 0, "remaining": len(raw_global), "message": "No matching snapshots found."})

    _backup_data_file("global.json")
    if not core.save_sc_data(raw_global, "global.json"):
        return jsonify({"detail": "Failed to save updated global.json."}), 500

    log_audit_event(
        "data.global_delete",
        "data",
        f"Deleted {len(removed_keys)} snapshot(s) from global.json",
        target="global.json",
        details={"deleted_count": len(removed_keys), "sample_timestamps": removed_keys[:10]},
        username=username,
    )
    return jsonify({
        "deleted": len(removed_keys),
        "remaining": len(raw_global),
        "message": f"Removed {len(removed_keys)} snapshot(s) from global.json.",
    })


@app.route("/admin/data/global/snapshot", methods=["POST"])
@admin_required
def api_admin_data_global_edit_snapshot(username):
    if not has_permission(username, "debug"):
        return jsonify({"detail": "Forbidden - Root privileges required"}), 403

    req_json = request.get_json(silent=True) or {}
    if not isinstance(req_json, dict):
        return jsonify({"detail": "Invalid request body."}), 400

    ts = str(req_json.get("timestamp") or "").strip()
    if not ts:
        return jsonify({"detail": "timestamp is required."}), 400

    if isinstance(req_json.get("entry"), dict):
        new_entry = req_json["entry"]
    else:
        try:
            u1_mw = float(req_json.get("u1_mw", 0))
            u1_pps = float(req_json.get("u1_pps", 0))
            u2_mw = float(req_json.get("u2_mw", 0))
            u2_pps = float(req_json.get("u2_pps", 0))
            if not all(math.isfinite(x) for x in (u1_mw, u1_pps, u2_mw, u2_pps)):
                return jsonify({"detail": "All numeric values must be finite."}), 400
        except (TypeError, ValueError):
            return jsonify({"detail": "Invalid numeric values."}), 400
        new_entry = {
            "unit1": {"megawatts": u1_mw, "pointsPerSecond": u1_pps},
            "unit2": {"megawatts": u2_mw, "pointsPerSecond": u2_pps},
        }

    raw_global = dict(get_sc_data("global.json") or {})
    raw_global[ts] = new_entry
    _backup_data_file("global.json")
    if not core.save_sc_data(raw_global, "global.json"):
        return jsonify({"detail": "Failed to save global.json."}), 500

    log_audit_event(
        "data.global_edit_snapshot",
        "data",
        f"Edited snapshot {ts} in global.json",
        target=f"global.json:{ts}",
        details={"timestamp": ts, "entry": new_entry},
        username=username,
    )
    return jsonify({"message": f"Updated snapshot {ts}.", "timestamp": ts, "entry": new_entry})


@app.route("/admin/data/global/raw", methods=["GET", "PUT"])
@admin_required
def api_admin_data_global_raw(username):
    if not has_permission(username, "debug"):
        return jsonify({"detail": "Forbidden - Root privileges required"}), 403

    if request.method == "GET":
        raw_global = get_sc_data("global.json") or {}
        formatted = json.dumps(raw_global, indent=2)
        return jsonify({
            "content": formatted,
            "entry_count": len(raw_global) if isinstance(raw_global, dict) else 0,
            "byte_length": len(formatted.encode("utf-8")),
        })

    req_json = request.get_json(silent=True) or {}
    content = req_json.get("content") if isinstance(req_json, dict) else None
    if not isinstance(content, str):
        return jsonify({"detail": "Expected JSON string in 'content'."}), 400

    try:
        parsed = json.loads(content)
    except json.JSONDecodeError as e:
        return jsonify({"detail": f"Invalid JSON syntax at line {e.lineno}, col {e.colno}: {e.msg}"}), 400

    if not isinstance(parsed, dict):
        return jsonify({"detail": "global.json root must be a JSON object mapping timestamps to snapshot objects."}), 400

    for k, v in parsed.items():
        if not isinstance(v, dict):
            return jsonify({"detail": f"Entry '{k}' must be a JSON object."}), 400

    _backup_data_file("global.json")
    if not core.save_sc_data(parsed, "global.json"):
        return jsonify({"detail": "Failed to save global.json."}), 500

    log_audit_event(
        "data.global_raw_save",
        "data",
        f"Saved raw global.json ({len(parsed)} snapshots)",
        target="global.json",
        details={"entry_count": len(parsed)},
        username=username,
    )
    return jsonify({"message": f"Saved global.json ({len(parsed)} snapshots).", "entry_count": len(parsed)})


@app.route("/admin/data/servers", methods=["GET"])
@admin_required
def api_admin_data_servers_list(username):
    if not has_permission(username, "debug"):
        return jsonify({"detail": "Forbidden - Root privileges required"}), 403

    q = (request.args.get("q") or "").strip().lower()
    sort_by = (request.args.get("sort") or "latest_desc").strip().lower()
    limit = max(1, min(300, request.args.get("limit", 100, type=int) or 100))

    servers_data = get_sc_data("servers.json") or {}
    if not isinstance(servers_data, dict):
        servers_data = {}

    servers_path = os.path.join(DATA_DIR, "servers.json")
    file_size = os.path.getsize(servers_path) if os.path.exists(servers_path) else 0

    rows = []
    for jid, snaps in servers_data.items():
        jid_str = str(jid)
        if q and q not in jid_str.lower():
            continue
        if not isinstance(snaps, dict):
            rows.append({
                "job_id": jid_str,
                "snapshot_count": 0,
                "latest_timestamp": "",
                "max_mw": None,
                "has_bad_values": True,
            })
            continue

        snap_keys = [k for k in snaps.keys() if not str(k).startswith("_")]
        latest_ts = max(snap_keys) if snap_keys else ""
        max_mw: float | None = None
        has_bad = False
        for k in snap_keys:
            _, _, tot, bad = _extract_server_snapshot_power(snaps.get(k))
            if bad:
                has_bad = True
            if tot is not None and (max_mw is None or tot > max_mw):
                max_mw = tot
        rows.append({
            "job_id": jid_str,
            "snapshot_count": len(snap_keys),
            "latest_timestamp": latest_ts,
            "max_mw": max_mw,
            "has_bad_values": has_bad,
        })

    if sort_by == "max_mw_desc":
        rows.sort(key=lambda r: (1 if r["has_bad_values"] else 0, r["max_mw"] if r["max_mw"] is not None else -1.0), reverse=True)
    elif sort_by == "snaps_desc":
        rows.sort(key=lambda r: r["snapshot_count"], reverse=True)
    else:
        rows.sort(key=lambda r: r["latest_timestamp"], reverse=True)

    return jsonify({
        "total_servers": len(servers_data),
        "filtered_count": len(rows),
        "file_size_bytes": file_size,
        "servers": rows[:limit],
    })


@app.route("/admin/data/servers/<path:job_id>", methods=["GET", "PUT", "DELETE"])
@admin_required
def api_admin_data_server_entry(username, job_id):
    if not has_permission(username, "debug"):
        return jsonify({"detail": "Forbidden - Root privileges required"}), 403

    clean_jid = (job_id or "").strip()
    servers_data = dict(get_sc_data("servers.json") or {})

    if request.method == "GET":
        if clean_jid not in servers_data:
            return jsonify({"detail": f"Server '{clean_jid}' not found in servers.json."}), 404
        entry = servers_data[clean_jid]
        snap_rows = []
        if isinstance(entry, dict):
            for ts, snap in sorted(entry.items(), key=lambda kv: str(kv[0]), reverse=True):
                if str(ts).startswith("_"):
                    continue
                m1, m2, tot, bad = _extract_server_snapshot_power(snap)
                snap_rows.append({
                    "timestamp": str(ts),
                    "u1_mw": m1,
                    "u2_mw": m2,
                    "total_mw": tot,
                    "has_bad_values": bad,
                })
        raw_text = json.dumps(_sanitize_debug_json(entry), indent=2)
        return jsonify({
            "job_id": clean_jid,
            "snapshot_count": len(snap_rows),
            "snapshots": snap_rows,
            "raw_json": raw_text if len(raw_text) <= 2_500_000 else "",
            "raw_truncated": len(raw_text) > 2_500_000,
            "raw_byte_length": len(raw_text.encode("utf-8")),
        })

    if request.method == "DELETE":
        if clean_jid not in servers_data:
            return jsonify({"detail": f"Server '{clean_jid}' not found in servers.json."}), 404
        servers_data.pop(clean_jid, None)
        if not core.save_sc_data(servers_data, "servers.json"):
            return jsonify({"detail": "Failed to save servers.json."}), 500
        log_audit_event(
            "data.servers_delete",
            "data",
            f"Deleted server entry {clean_jid} from servers.json",
            target=f"servers.json:{clean_jid}",
            username=username,
        )
        return jsonify({"message": f"Deleted server {clean_jid} from servers.json."})

    # PUT: replace server entry JSON
    req_json = request.get_json(silent=True) or {}
    content = req_json.get("content") if isinstance(req_json, dict) else None
    if not isinstance(content, str):
        return jsonify({"detail": "Expected JSON string in 'content'."}), 400
    try:
        parsed = json.loads(content)
    except json.JSONDecodeError as e:
        return jsonify({"detail": f"Invalid JSON syntax at line {e.lineno}, col {e.colno}: {e.msg}"}), 400
    if not isinstance(parsed, dict):
        return jsonify({"detail": "Server entry must be a JSON object mapping timestamps to snapshot dicts."}), 400

    servers_data[clean_jid] = parsed
    if not core.save_sc_data(servers_data, "servers.json"):
        return jsonify({"detail": "Failed to save servers.json."}), 500
    log_audit_event(
        "data.servers_edit",
        "data",
        f"Replaced server entry {clean_jid} in servers.json ({len(parsed)} keys)",
        target=f"servers.json:{clean_jid}",
        username=username,
    )
    return jsonify({"message": f"Saved server entry {clean_jid} ({len(parsed)} keys)."})


@app.route("/admin/data/servers/<path:job_id>/snapshots/delete", methods=["POST"])
@admin_required
def api_admin_data_server_snapshots_delete(username, job_id):
    if not has_permission(username, "debug"):
        return jsonify({"detail": "Forbidden - Root privileges required"}), 403

    clean_jid = (job_id or "").strip()
    req_json = request.get_json(silent=True) or {}
    if not isinstance(req_json, dict):
        return jsonify({"detail": "Invalid request body."}), 400

    servers_data = dict(get_sc_data("servers.json") or {})
    entry = servers_data.get(clean_jid)
    if not isinstance(entry, dict):
        return jsonify({"detail": f"Server '{clean_jid}' not found in servers.json."}), 404

    entry = dict(entry)
    removed: list[str] = []
    if req_json.get("delete_bad"):
        for ts in list(entry.keys()):
            if str(ts).startswith("_"):
                continue
            _, _, _, bad = _extract_server_snapshot_power(entry.get(ts))
            if bad:
                entry.pop(ts, None)
                removed.append(str(ts))
    elif isinstance(req_json.get("timestamps"), list):
        for ts in req_json["timestamps"]:
            key = str(ts)
            if key in entry:
                entry.pop(key, None)
                removed.append(key)
    else:
        return jsonify({"detail": "Provide 'timestamps' list or 'delete_bad': true."}), 400

    if not removed:
        return jsonify({"deleted": 0, "remaining": len(entry), "message": "No matching snapshots found."})

    servers_data[clean_jid] = entry
    if not core.save_sc_data(servers_data, "servers.json"):
        return jsonify({"detail": "Failed to save servers.json."}), 500

    log_audit_event(
        "data.servers_delete_snapshots",
        "data",
        f"Deleted {len(removed)} snapshot(s) from server {clean_jid} in servers.json",
        target=f"servers.json:{clean_jid}",
        details={"deleted_count": len(removed), "sample_timestamps": removed[:10]},
        username=username,
    )
    return jsonify({
        "deleted": len(removed),
        "remaining": sum(1 for k in entry.keys() if not str(k).startswith("_")),
        "message": f"Removed {len(removed)} snapshot(s) from {clean_jid}.",
    })

@app.route("/auth/discord/login", methods=["GET"])
def discord_login():
    client_id = os.environ.get("DISCORD_CLIENT_ID", "").strip()
    next_url = request.args.get("next") or request.referrer or "/tickets"
    if not next_url.startswith("/") or next_url.startswith("//") or next_url.startswith("/\\"):
        next_url = "/tickets"
        
    if not client_id:
        if next_url.startswith("/admin"):
            return render_template("admin_login.html", error="Discord OAuth2 is not configured on the server yet (DISCORD_CLIENT_ID missing in .env).", next_url=next_url), 500
        return render_template("tickets.html", tickets=get_public_tickets(), error="Discord OAuth2 is not configured on the server yet (DISCORD_CLIENT_ID missing in .env)."), 500

    state = secrets.token_hex(16)
    session["oauth_state"] = state
    session["oauth_next"] = next_url
    
    redirect_uri = get_discord_redirect_uri(request)
    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": "identify applications.commands",
        "integration_type": "1",
        "state": state,
        "prompt": "consent"
    }
    auth_url = f"{DISCORD_OAUTH_AUTHORIZE_URL}?{urlencode(params)}"
    return redirect(auth_url)

@app.route("/auth/discord/callback", methods=["GET"])
def discord_callback():
    error_code = request.args.get("error")
    if error_code:
        err_desc = request.args.get("error_description") or "Authorization was cancelled or denied by Discord."
        next_dest = session.pop("oauth_next", None) or "/tickets"
        if next_dest.startswith("/admin"):
            return redirect(f"/admin/login?error={quote(err_desc)}")
        return redirect(f"/tickets?error={quote(err_desc)}")

    state = request.args.get("state")
    saved_state = session.pop("oauth_state", None)
    if not state or state != saved_state:
        next_dest = session.pop("oauth_next", None) or "/tickets"
        if next_dest.startswith("/admin"):
            return redirect(f"/admin/login?error={quote('OAuth state verification failed. Please try logging in again.')}")
        return redirect(f"/tickets?error={quote('OAuth state verification failed. Please try logging in again.')}")

    code = request.args.get("code")
    if not code:
        next_dest = session.pop("oauth_next", None) or "/tickets"
        return redirect(f"{next_dest}?error={quote('Missing authorization code from Discord.')}")

    client_id = os.environ.get("DISCORD_CLIENT_ID", "").strip()
    client_secret = os.environ.get("DISCORD_CLIENT_SECRET", "").strip()
    redirect_uri = get_discord_redirect_uri(request)

    if not client_id or not client_secret:
        return "Discord OAuth2 configuration incomplete on server.", 500

    token_payload = {
        "client_id": client_id,
        "client_secret": client_secret,
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redirect_uri
    }
    headers = {"Content-Type": "application/x-www-form-urlencoded"}
    try:
        token_res = requests.post(DISCORD_OAUTH_TOKEN_URL, data=token_payload, headers=headers, timeout=10)
        if token_res.status_code != 200:
            logger.warning(f"[Discord OAuth] Token exchange failed: {token_res.status_code} {token_res.text}")
            next_dest = session.pop("oauth_next", None) or "/tickets"
            if next_dest.startswith("/admin"):
                return redirect(f"/admin/login?error={quote('Discord token exchange failed. Please verify credentials in .env.')}")
            return redirect(f"/tickets?error={quote('Failed to authenticate with Discord.')}")

        token_data = token_res.json()
        access_token = token_data.get("access_token")
        if not access_token:
            next_dest = session.pop("oauth_next", None) or "/tickets"
            return redirect(f"{next_dest}?error={quote('No access token received from Discord.')}")

        user_res = requests.get(
            f"{DISCORD_API_BASE}/users/@me",
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=10
        )
        if user_res.status_code != 200:
            next_dest = session.pop("oauth_next", None) or "/tickets"
            return redirect(f"{next_dest}?error={quote('Failed to fetch Discord user profile.')}")

        user_data = user_res.json()
        d_id = str(user_data.get("id"))
        d_username = user_data.get("username", "")
        d_global_name = user_data.get("global_name") or d_username
        d_avatar = user_data.get("avatar")
        d_avatar_url = get_discord_avatar_url(d_id, d_avatar)

        discord_user_obj = {
            "id": d_id,
            "username": d_username,
            "global_name": d_global_name,
            "avatar": d_avatar,
            "avatar_url": d_avatar_url
        }
        session["session_v"] = CURRENT_SESSION_VERSION
        session["discord_user"] = discord_user_obj

        next_dest = session.pop("oauth_next", None) or "/tickets"
        if not next_dest.startswith("/") or next_dest.startswith("//") or next_dest.startswith("/\\"):
            next_dest = "/tickets"

        root_ids = get_root_discord_ids()
        is_root = (d_id in root_ids)
        admins_data = load_admins()
        is_admin = is_root or (d_id in admins_data.get("admins", {}))

        auth_username = d_username or d_id
        if next_dest.startswith("/admin"):
            if is_admin:
                session.permanent = True
                session["admin_logged_in"] = True
                session["discord_id"] = d_id
                session["username"] = auth_username
                session["is_root"] = is_root
                if d_id in admins_data.get("admins", {}):
                    admins_data["admins"][d_id]["username"] = auth_username
                    admins_data["admins"][d_id]["display_name"] = d_global_name or auth_username
                    admins_data["admins"][d_id]["avatar_url"] = d_avatar_url
                    save_admins(admins_data)
                log_audit_event("auth.discord_login", "auth", f"Administrator logged in via Discord OAuth: @{auth_username} (ID: {d_id})", target=f"@{auth_username}", username=auth_username)
                return redirect(next_dest)
            else:
                log_audit_event("auth.discord_denied", "auth", f"Unauthorized Discord user attempted admin login: @{auth_username} (ID: {d_id})", target=f"@{auth_username}", username=auth_username)
                return redirect(f"/admin/login?error={quote(f'Access Denied: Discord user @{auth_username} (ID: {d_id}) is not an authorized administrator. Please contact Root.')}")

        if is_admin:
            session.permanent = True
            session["admin_logged_in"] = True
            session["discord_id"] = d_id
            session["username"] = auth_username
            session["is_root"] = is_root

        return redirect(next_dest)

    except Exception as e:
        logger.error(f"[Discord OAuth] Exception during callback: {e}", exc_info=True)
        next_dest = session.pop("oauth_next", None) or "/tickets"
        return redirect(f"{next_dest}?error={quote(f'Internal OAuth error: {str(e)}')}")

@app.route("/auth/discord/logout", methods=["POST"])
def discord_logout():
    if not _is_same_origin_request(request):
        return jsonify({"detail": "CSRF verification failed - Same origin required"}), 403
    if session.get("admin_logged_in"):
        uname = session.get("username") or "Administrator"
        log_audit_event("auth.logout", "auth", f"Administrator logged out: {uname}", target=uname, username=uname)
    session.clear()
    next_url = request.form.get("next") or request.args.get("next") or "/tickets"
    if not next_url.startswith("/") or next_url.startswith("//") or next_url.startswith("/\\"):
        next_url = "/tickets"
    return redirect(next_url)

@app.route("/admin/contact/delete/<msg_id>", methods=["POST"])
@admin_required
def delete_contact_message(username, msg_id):
    if not has_permission(username, "contact"):
        return jsonify({"detail": "Permission denied for contact messages section"}), 403
    contact_data = load_contact_messages()
    messages = contact_data.get("messages", [])
    filtered = [m for m in messages if m.get("id") != msg_id]
    if len(filtered) == len(messages):
        return jsonify({"detail": "Message not found"}), 404
    save_contact_messages({"messages": filtered})
    broadcast_update("dashboard")
    log_audit_event("contact.delete", "contact", f"Deleted contact message #{msg_id}", target=f"Message #{msg_id}", details={"msg_id": msg_id}, username=username)
    return jsonify({"success": True})

@app.route("/admin/contact/read/<msg_id>", methods=["POST"])
@admin_required
def toggle_read_contact_message(username, msg_id):
    if not has_permission(username, "contact"):
        return jsonify({"detail": "Permission denied for contact messages section"}), 403
    contact_data = load_contact_messages()
    messages = contact_data.get("messages", [])
    found = False
    for m in messages:
        if m.get("id") == msg_id:
            m["read"] = not m.get("read", False)
            found = True
            break
    if not found:
        return jsonify({"detail": "Message not found"}), 404
    save_contact_messages({"messages": messages})
    broadcast_update("dashboard")
    log_audit_event("contact.mark_read", "contact", f"Toggled read state for contact message #{msg_id}", target=f"Message #{msg_id}", details={"msg_id": msg_id}, username=username)
    return jsonify({"success": True})

_login_attempts = {}
_login_attempts_last_gc = 0.0

def prune_login_attempts(clear_all: bool = False) -> int:
    global _login_attempts_last_gc
    if clear_all:
        removed = len(_login_attempts)
        _login_attempts.clear()
        _login_attempts_last_gc = time.monotonic()
        return removed
    now = datetime.now(timezone.utc)
    cutoff = timedelta(minutes=1)
    stale_ips = []
    for ip, attempts in list(_login_attempts.items()):
        fresh = [t for t in attempts if now - t < cutoff]
        if fresh:
            _login_attempts[ip] = fresh
        else:
            stale_ips.append(ip)
    for ip in stale_ips:
        _login_attempts.pop(ip, None)
    _login_attempts_last_gc = time.monotonic()
    return len(stale_ips)

def is_login_rate_limited(ip: str) -> bool:
    if ip == "unknown":
        return False
    if time.monotonic() - _login_attempts_last_gc > 300.0:
        prune_login_attempts()
    now = datetime.now(timezone.utc)
    attempts = _login_attempts.get(ip)
    if not attempts:
        return False
    attempts[:] = [t for t in attempts if now - t < timedelta(minutes=1)]
    if not attempts:
        _login_attempts.pop(ip, None)
        return False
    return len(attempts) >= 5

def record_login_attempt(ip: str):
    if ip != "unknown":
        _login_attempts.setdefault(ip, []).append(datetime.now(timezone.utc))

def clear_login_attempts(ip: str):
    if ip in _login_attempts:
        del _login_attempts[ip]

@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    error = request.args.get("error")
    next_url = request.args.get("next") or request.form.get("next") or "/admin"
    
    ip = get_client_ip()
        
    if is_ip_banned(ip):
        return render_template("admin_login.html", error="Your IP is banned.", next_url=next_url), 403
        
    discord_client_id = os.environ.get("DISCORD_CLIENT_ID", "").strip()
    discord_login_url = f"/auth/discord/login?next={quote(next_url)}"
    
    if request.method == "POST":
        if not _is_same_origin_request(request):
            return render_template("admin_login.html", error="CSRF verification failed - Same origin required.", next_url=next_url, discord_login_url=discord_login_url, discord_configured=bool(discord_client_id)), 403
            
        if is_login_rate_limited(ip):
            return render_template("admin_login.html", error="Too many login attempts. Please try again in 1 minute.", next_url=next_url, discord_login_url=discord_login_url, discord_configured=bool(discord_client_id)), 429

        captcha_ok, captcha_err = verify_turnstile_token(extract_turnstile_token(), ip)
        if not captcha_ok:
            return render_template("admin_login.html", error=captcha_err, next_url=next_url, discord_login_url=discord_login_url, discord_configured=bool(discord_client_id)), 400

        username = request.form.get("username", "")
        password = request.form.get("password", "")
        
        root_user, root_pass = get_admin_credentials()
        is_root_username = safe_compare_digest(username, root_user)
        is_root_password = safe_compare_digest(password, root_pass)
        
        authenticated = False
        if is_root_username and is_root_password:
            authenticated = True
        else:
            admins_data = load_admins()
            admin_info = admins_data.get("admins", {}).get(username)
            if admin_info:
                stored_hash = admin_info.get("password_hash")
                if stored_hash and verify_password(stored_hash, password):
                    authenticated = True
                    
        if authenticated:
            clear_login_attempts(ip)
            
            session.clear()
            session.permanent = True
            session["session_v"] = CURRENT_SESSION_VERSION
            session["admin_logged_in"] = True
            session["username"] = username
            session["is_root"] = is_root_user(username)
            log_audit_event("auth.login", "auth", f"Administrator logged in via username/password: {username}", target=username, username=username, ip=ip)
            
            if not next_url.startswith("/") or next_url.startswith("//") or next_url.startswith("/\\"):
                next_url = "/admin"
            return redirect(next_url)
        else:
            record_login_attempt(ip)
            log_audit_event("auth.login_failed", "auth", f"Failed admin login attempt for user: '{username}'", target=username, username=username, ip=ip)
            error = "Invalid username or secret key credentials. Note: Admins are required to authenticate with Discord."
            
    return render_template(
        "admin_login.html",
        error=error,
        next_url=next_url,
        discord_login_url=discord_login_url,
        discord_configured=bool(discord_client_id)
    )

@app.route("/admin/logout", methods=["POST"])
def admin_logout():
    if not _is_same_origin_request(request):
        return jsonify({"detail": "CSRF verification failed - Same origin required"}), 403
    uname = session.get("username") or "Administrator"
    log_audit_event("auth.logout", "auth", f"Administrator logged out: {uname}", target=uname, username=uname)
    session.clear()
    return redirect("/admin/login")

_singleton_socket = None

def close_singleton_socket():
    global _singleton_socket
    if _singleton_socket:
        try:
            _singleton_socket.close()
        except Exception:
            pass
        _singleton_socket = None

def is_singleton():
    global _singleton_socket
    if _singleton_socket is not None:
        return True
    try:
        import socket
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(('127.0.0.1', 8405))
        s.listen(1)
        _singleton_socket = s
        return True
    except Exception:
        return False

_console_handler = None


def start_console_handler():
    global _console_handler
    if not is_singleton():
        return

    try:
        from cli_ih import InputHandler, safe_print
        import subprocess
        import signal
        import sys
        import time

        handler = InputHandler(
            logger=app.logger,
            on_exit=close_singleton_socket,
        )
        _console_handler = handler
        atexit.register(lambda: handler.stop(join=True, timeout=0.5))

        @handler.command(
            name="update",
            category="Server",
            description="Pulls latest server/bot code from origin and restarts the web server.",
        )
        def update_cmd():
            safe_print("Updating the web server and pulling changes...")
            try:
                if os.path.exists(".git"):
                    safe_print("Git repository found, pulling changes...")
                    subprocess.run("git config core.sparseCheckout true", shell=True, check=False)
                    sparse_file = os.path.join(".git", "info", "sparse-checkout")
                    os.makedirs(os.path.dirname(sparse_file), exist_ok=True)
                    with open(sparse_file, "w", encoding="utf-8") as f:
                        f.write("server/*\nbot/*\n")

                    subprocess.run("git fetch origin main", shell=True, check=False)
                    subprocess.run("git checkout origin/main -- server bot", shell=True, check=False)
                    subprocess.run("git pull origin main", shell=True, check=False)

                if os.path.exists("server"):
                    safe_print("Copying server files...")
                    subprocess.run("cp -a server/. . && rm -rf server", shell=True, check=False)
                if os.path.exists("bot"):
                    safe_print("Bot directory ready.")
                    if os.path.exists(os.path.join("bot", "bot.py")):
                        subprocess.run("cp -a bot/bot.py .", shell=True, check=False)
            except Exception as e:
                safe_print(f"Error during git pull/copy: {e}")

            try:
                is_gunicorn = "gunicorn" in os.environ.get("SERVER_SOFTWARE", "").lower()
                handler.stop()
                close_singleton_socket()
                if is_gunicorn:
                    safe_print("Sending SIGHUP to Gunicorn master process...")
                    os.kill(os.getppid(), signal.SIGHUP)
                else:
                    safe_print("Restarting local Flask server via execv...")
                    time.sleep(0.2)
                    os.execv(sys.executable, [sys.executable] + sys.argv)
            except Exception as e:
                safe_print(f"Error restarting server: {e}")

        @handler.command(
            name="test_notification",
            aliases=["test_notify", "notify"],
            category="Server",
            usage="test_notification <user_id> [message...]",
            description="Sends a test notification DM to a Discord user.",
        )
        def test_notification_cmd(user_id: str, *message: str):
            """Sends a test DM via the Discord bot.
            Example: test_notification 123456789012345678 "Hello from CLI"
            """
            clean_uid = user_id.strip()
            if not clean_uid:
                safe_print(f"Usage: {handler.format_usage('test_notification')}")
                return

            custom_msg = " ".join(message).strip() if message else None
            safe_print(f"Sending test notification to Discord user {clean_uid}...")

            try:
                success, info = send_test_notification_dm(clean_uid, custom_msg)
                if success:
                    safe_print(f"[SUCCESS] {info}")
                else:
                    safe_print(f"[ERROR] {info}")
            except Exception as ex:
                safe_print(f"[ERROR] Failed to execute test notification: {ex}")

        @handler.command(
            name="api_status",
            category="API",
            description="Shows status, PID, port, and live health of the FastAPI subservice.",
        )
        def api_status_cmd():
            st = get_api_subservice_status(probe_http=True)
            mode = "managed" if st["managed_process_running"] else ("external" if st["port_open"] else "stopped")
            safe_print(
                f"[API] mode={mode} | port={st['port']} (open={st['port_open']}) | "
                f"pid={st['pid']} | supervisor={st['supervisor_active']} | disabled={st['disabled']}"
            )
            if st["health"]:
                h = st["health"]
                safe_print(
                    f"[API] health={h.get('status')} | version={h.get('version')} | uptime={h.get('uptime')}"
                )
            elif st["health_error"]:
                safe_print(f"[API] health_error={st['health_error']}")

        @handler.command(
            name="api_health",
            category="API",
            description="Probes /api/status, /api/grid/summary, and /api/openapi.json with latency.",
        )
        def api_health_cmd():
            port = _get_api_port()
            for ep in ("/api/status", "/api/grid/summary", "/api/openapi.json"):
                t0 = time.perf_counter()
                try:
                    resp = requests.get(f"http://127.0.0.1:{port}{ep}", timeout=3.0)
                    ms = round((time.perf_counter() - t0) * 1000, 1)
                    safe_print(f"[API] GET {ep} -> HTTP {resp.status_code} ({ms} ms)")
                except Exception as ex:
                    ms = round((time.perf_counter() - t0) * 1000, 1)
                    safe_print(f"[API] GET {ep} -> ERROR ({ms} ms): {ex}")

        @handler.command(
            name="api_start",
            category="API",
            description="Starts the managed FastAPI subservice if not already running.",
        )
        def api_start_cmd():
            ok, msg = start_api_subservice()
            safe_print(f"[{'OK' if ok else 'WARN'}] {msg}")

        @handler.command(
            name="api_stop",
            category="API",
            description="Stops the managed FastAPI subservice and pauses auto-restart.",
        )
        def api_stop_cmd():
            ok, msg = stop_api_subservice()
            safe_print(f"[{'OK' if ok else 'WARN'}] {msg}")

        @handler.command(
            name="api_restart",
            category="API",
            description="Restarts the managed FastAPI subservice.",
        )
        def api_restart_cmd():
            ok, msg = restart_api_subservice()
            safe_print(f"[{'OK' if ok else 'WARN'}] {msg}")

        @handler.command(
            name="api_refresh",
            category="API",
            description="Triggers POST /api/servers/refresh using API_REFRESH_KEY.",
        )
        def api_refresh_cmd():
            port = _get_api_port()
            key = (os.environ.get("API_REFRESH_KEY") or os.environ.get("RBWR_API_KEY") or "").strip()
            if not key:
                safe_print("[ERROR] API_REFRESH_KEY is not configured in environment.")
                return
            try:
                resp = requests.post(
                    f"http://127.0.0.1:{port}/api/servers/refresh",
                    headers={"X-API-Key": key},
                    timeout=15.0,
                )
                safe_print(f"[API] POST /api/servers/refresh -> HTTP {resp.status_code}: {resp.text[:200]}")
            except Exception as ex:
                safe_print(f"[ERROR] Failed to reach API refresh endpoint: {ex}")

        @handler.command(
            name="mem",
            category="Diagnostics",
            description="Shows memory usage (RSS), GC stats, and in-memory cache sizes.",
        )
        def mem_status_cmd():
            rep = core.get_memory_report()
            rss_str = f"{rep['rss_mb']:.2f} MiB" if rep["rss_mb"] is not None else "unavailable"
            api_proc = _api_process
            api_rss_str = "stopped"
            if api_proc is not None and api_proc.poll() is None:
                api_rss = core.get_process_rss_mb(api_proc.pid)
                api_rss_str = f"{api_rss:.2f} MiB (PID {api_proc.pid})" if api_rss is not None else f"running (PID {api_proc.pid})"
            ws_count = len(active_connections) if "active_connections" in globals() else 0
            safe_print(
                f"[MEM] Web PID {rep['pid']}: RSS={rss_str} | API: {api_rss_str} | "
                f"GC={rep['gc_counts']} | WS={ws_count} | login_ips={len(_login_attempts)}"
            )
            safe_print(
                f"[MEM] Caches: files={rep['file_cache_count']} ({', '.join(rep['file_cache_keys']) or 'none'}) | "
                f"archives={rep['archive_cache_count']} ({', '.join(rep['archive_cache_keys']) or 'none'})"
            )
            safe_print(
                f"[MEM] Meta/Cards: server_meta={rep['server_meta_count']} | "
                f"active_cards={rep['active_cards_cached']} | historical_cards={rep['historical_cards_cached']} | "
                f"servers_payload={rep['servers_payload_cache_kb']} KB"
            )
            if rep["tracemalloc_active"]:
                safe_print(
                    f"[MEM] tracemalloc: current={rep['tracemalloc_current_mb']:.2f} MiB | "
                    f"peak={rep['tracemalloc_peak_mb']:.2f} MiB"
                )

        @handler.command(
            name="mem_gc",
            category="Diagnostics",
            description="Runs full Python garbage collection and trims unused OS heap pages.",
        )
        def mem_gc_cmd():
            pruned_ips = prune_login_attempts()
            res = core.trim_process_memory(run_gc=True)
            before = f"{res['rss_before_mb']:.2f}" if res["rss_before_mb"] is not None else "?"
            after = f"{res['rss_after_mb']:.2f}" if res["rss_after_mb"] is not None else "?"
            freed = f"{res['freed_mb']:+.2f} MiB" if res["freed_mb"] is not None else "n/a"
            safe_print(
                f"[MEM] GC collected={res['gc_collected']} objs | pruned_login_ips={pruned_ips} | "
                f"malloc_trim={res['malloc_trimmed']} | RSS: {before} -> {after} MiB (delta {freed})"
            )

        @handler.command(
            name="mem_clear",
            category="Diagnostics",
            usage="mem_clear [all|archives|cards|files]",
            description="Clears in-memory caches and runs garbage collection.",
        )
        def mem_clear_cmd(scope: str = "all"):
            clean_scope = (scope or "all").strip().lower()
            if clean_scope not in ("all", "archives", "cards", "files"):
                safe_print(f"Usage: {handler.format_usage('mem_clear')}")
                return
            pruned_ips = prune_login_attempts(clear_all=(clean_scope == "all"))
            res = core.clear_memory_caches(scope=clean_scope, run_gc=True)
            before = f"{res['rss_before_mb']:.2f}" if res["rss_before_mb"] is not None else "?"
            after = f"{res['rss_after_mb']:.2f}" if res["rss_after_mb"] is not None else "?"
            freed = f"{res['freed_mb']:+.2f} MiB" if res["freed_mb"] is not None else "n/a"
            safe_print(
                f"[MEM] Cleared scope={clean_scope} ({res['cleared']}, login_ips={pruned_ips}) | "
                f"GC={res['gc_collected']} | RSS: {before} -> {after} MiB (delta {freed})"
            )

        @handler.command(
            name="mem_top",
            category="Diagnostics",
            usage="mem_top [count|stop]",
            description="Profiles top Python memory allocations via tracemalloc.",
        )
        def mem_top_cmd(arg: str = "10"):
            """Starts tracemalloc on first call, prints top N allocations on subsequent calls, or stops with 'mem_top stop'."""
            import tracemalloc
            token = (arg or "10").strip().lower()
            if token == "stop":
                if tracemalloc.is_tracing():
                    tracemalloc.stop()
                    safe_print("[MEM] tracemalloc stopped.")
                else:
                    safe_print("[MEM] tracemalloc is not running.")
                return
            if not tracemalloc.is_tracing():
                tracemalloc.start(10)
                safe_print("[MEM] tracemalloc started (run 'mem_top' again after traffic, or 'mem_top stop' to disable).")
                return
            try:
                limit = max(1, min(30, int(token)))
            except ValueError:
                safe_print(f"Usage: {handler.format_usage('mem_top')}")
                return
            snap = tracemalloc.take_snapshot()
            stats = snap.statistics("lineno")[:limit]
            cur, peak = tracemalloc.get_traced_memory()
            safe_print(f"[MEM] Top {len(stats)} allocations (traced={cur / 1048576:.2f} MiB, peak={peak / 1048576:.2f} MiB):")
            for idx, st in enumerate(stats, 1):
                safe_print(f"  {idx:>2}. {st}")

        @handler.command(
            name="cpu",
            aliases=["cpu_status"],
            category="Diagnostics",
            description="Shows CPU usage (%), core count, load avg, and thread count for Web & API.",
        )
        def cpu_status_cmd(sample_s: float = 0.25):
            extra = {}
            api_proc = _api_process
            if api_proc is not None and api_proc.poll() is None:
                extra["api"] = api_proc.pid
            rep = core.get_cpu_report(sample_seconds=sample_s, extra_pids=extra)
            web = rep["processes"]["web"]
            web_pct = f"{web['cpu_percent']:.1f}%" if web["cpu_percent"] is not None else "n/a"
            web_time = f"{web['cpu_time_s']:.1f}s" if web["cpu_time_s"] is not None else "n/a"
            if "api" in rep["processes"]:
                ap = rep["processes"]["api"]
                api_pct = f"{ap['cpu_percent']:.1f}%" if ap["cpu_percent"] is not None else "n/a"
                api_time = f"{ap['cpu_time_s']:.1f}s" if ap["cpu_time_s"] is not None else "n/a"
                api_str = f"{api_pct} (PID {ap['pid']}, total {api_time})"
            else:
                api_str = "stopped"
            load_str = f" | load={rep['load_avg']}" if rep["load_avg"] is not None else ""
            safe_print(
                f"[CPU] Web PID {web['pid']}: {web_pct} (total {web_time}) | API: {api_str} | "
                f"cores={rep['cpu_count']} | threads={rep['thread_count']}{load_str}"
            )

        @handler.command(
            name="cpu_threads",
            category="Diagnostics",
            description="Lists all active Python threads and their current executing frame.",
        )
        def cpu_threads_cmd():
            stacks = core.get_thread_stacks()
            safe_print(f"[CPU] Active threads ({len(stacks)}):")
            for th in stacks:
                kind = "daemon" if th["daemon"] else "main"
                safe_print(f"  - {th['name']} ({kind}) -> {th['location']}")

        @handler.command(
            name="cpu_top",
            category="Diagnostics",
            description="Samples all Python threads to find hot code paths.",
        )
        def cpu_top_cmd(seconds: float = 2.0, count: int = 10):
            safe_print(f"[CPU] Sampling threads for {max(0.5, min(15.0, seconds)):.1f}s...")
            res = core.sample_hot_threads(duration=seconds, top_n=count)
            safe_print(f"[CPU] Top {len(res['hotspots'])} thread frames ({res['total_samples']} samples over {res['duration_s']}s):")
            for idx, item in enumerate(res["hotspots"], 1):
                safe_print(f"  {idx:>2}. {item['percent']:5.1f}% ({item['hits']} hits) - {item['location']}")

        @handler.command(
            name="ban",
            aliases=["block", "ip_ban"],
            category="Security",
            usage="ban <ip|prefix|cidr> <duration> [--hide-logs] [reason...]",
            description="Silently times out an IP or IPv4/IPv6 prefix site-wide.",
        )
        def ban_ip_cmd(target: str, duration: str, *reason_parts: str):
            """Supports single IPs, CIDR ranges, and shorthand prefixes (e.g. 2a03:2880:f814 -> /48).
            Examples:
              ban 2a03:2880:f814 2h scraper spam
              ban 2a03:2880:f814 2h --hide-logs "log flooder"
              ban 198.51.100 30m abuse
              ban 203.0.113.5 perm
            """
            clean_target = target.strip()
            clean_duration = duration.strip()
            hide_logs = False
            filtered_reason: list[str] = []
            for part in reason_parts:
                if part.strip().lower() in ("--hide-logs", "--hidelogs", "--quiet", "--silent", "-q"):
                    hide_logs = True
                else:
                    filtered_reason.append(part)
            try:
                dur_sec, dur_label = core.parse_ban_duration(clean_duration)
                reason = " ".join(filtered_reason).strip() or "Blocked via CLI"
                canonical_key, entry = core.add_ip_ban(
                    clean_target,
                    dur_sec,
                    reason=reason,
                    banned_by="cli",
                    scope="site",
                    hide_logs=hide_logs,
                )
            except ValueError as exc:
                safe_print(f"[BAN] Error: {exc}")
                return
            except Exception as exc:
                safe_print(f"[BAN] Failed to save ban: {exc}")
                return

            broadcast_update("dashboard")
            log_audit_event(
                "bans.ban_ip",
                "bans",
                f"CLI site-blocked {canonical_key} for {dur_label}: {reason}",
                target=f"IP {canonical_key}",
                details={
                    "ip": canonical_key,
                    "original_input": clean_target,
                    "scope": "site",
                    "duration_seconds": dur_sec,
                    "hide_logs": hide_logs,
                    "reason": reason,
                },
                username="cli",
            )
            prefix_note = " (all matching IPs in prefix)" if entry.get("is_prefix") else ""
            exp_note = f"expires {entry['expires_at']}" if entry.get("expires_at") else "permanent"
            log_note = " | logs=HIDDEN" if hide_logs else ""
            safe_print(f"[BAN] Silently timing out {canonical_key}{prefix_note} for {dur_label} ({exp_note}){log_note} | reason: {reason}")

        @handler.command(
            name="ban_mute",
            aliases=["ban_hidelogs", "ban_quiet"],
            category="Security",
            usage="ban_mute <ip|prefix|cidr>",
            description="Hides all server/access logs for an active banned IP or prefix.",
        )
        def mute_ban_logs_cmd(target: str):
            res = core.set_ip_ban_hide_logs(target.strip(), True)
            if not res:
                safe_print(f"[BAN] No active ban matched '{target.strip()}'.")
                return
            matched_key, _ = res
            safe_print(f"[BAN] Logs are now HIDDEN for banned rule {matched_key}.")

        @handler.command(
            name="ban_unmute",
            aliases=["ban_showlogs"],
            category="Security",
            usage="ban_unmute <ip|prefix|cidr>",
            description="Re-enables server/access logs for an active banned IP or prefix.",
        )
        def unmute_ban_logs_cmd(target: str):
            res = core.set_ip_ban_hide_logs(target.strip(), False)
            if not res:
                safe_print(f"[BAN] No active ban matched '{target.strip()}'.")
                return
            matched_key, _ = res
            safe_print(f"[BAN] Logs are now VISIBLE again for banned rule {matched_key}.")

        @handler.command(
            name="unban",
            aliases=["unblock", "ip_unban"],
            category="Security",
            usage="unban <ip|prefix|cidr>",
            description="Unblocks an active IP or prefix ban and archives it to history.",
        )
        def unban_ip_cmd(target: str):
            clean_target = target.strip()
            removed = core.remove_ip_ban(clean_target, ended_by="cli")
            if not removed:
                safe_print(f"[BAN] No active ban matched '{clean_target}'.")
                return
            removed_key, _ = removed
            broadcast_update("dashboard")
            log_audit_event(
                "bans.unban_ip",
                "bans",
                f"CLI unblocked {removed_key}",
                target=f"IP {removed_key}",
                details={"ip": removed_key, "original_input": clean_target},
                username="cli",
            )
            safe_print(f"[BAN] Unblocked {removed_key} (archived to ban history).")

        @handler.command(
            name="bans",
            aliases=["ban_list", "ip_bans"],
            category="Security",
            usage="bans [active|history|all] [limit]",
            description="Lists current active and previous IP/prefix bans.",
        )
        def list_bans_cmd(mode: str = "all", limit: int = 25):
            clean_mode = (mode or "all").strip().lower()
            if clean_mode.isdigit():
                limit = int(clean_mode)
                clean_mode = "all"
            if clean_mode not in ("all", "active", "current", "history", "previous", "past"):
                safe_print(f"Usage: {handler.format_usage('bans')}")
                return
            limit = max(1, min(200, limit))

            snap = core.list_ip_bans(history_limit=limit)
            active = snap["active"]
            history = snap["history"]

            if clean_mode in ("all", "active", "current"):
                safe_print(f"[BAN] Current Active Bans ({len(active)}):")
                if not active:
                    safe_print("  (none)")
                for idx, item in enumerate(active, 1):
                    orig = f" (input: {item['original_input']})" if item["original_input"] != item["target"] else ""
                    rem = f"remaining={item['remaining_str']}" if item["expires_at"] else "permanent"
                    muted = " | logs=HIDDEN" if item.get("hide_logs") else ""
                    hits = f" | hits={item['hits']}" if item.get("hits") else ""
                    safe_print(
                        f"  {idx:>2}. {item['target']}{orig} | scope={item['scope']} | {rem}{muted}{hits} | "
                        f"by={item['banned_by']} | reason={item['reason']}"
                    )

            if clean_mode in ("all", "history", "previous", "past"):
                safe_print(f"[BAN] Previous Bans ({len(history)} shown):")
                if not history:
                    safe_print("  (none)")
                for idx, item in enumerate(history, 1):
                    orig = f" (input: {item.get('original_input')})" if item.get("original_input") and item.get("original_input") != item.get("target") else ""
                    ended = (item.get("ended_at") or "?")[:19].replace("T", " ")
                    safe_print(
                        f"  {idx:>2}. {item.get('target')}{orig} | {item.get('end_reason', 'ended')} at {ended}Z "
                        f"(by {item.get('ended_by', '?')}) | scope={item.get('scope', 'tickets')} | reason={item.get('reason', '')}"
                    )

        @handler.command(
            name="ban_check",
            aliases=["ip_check"],
            category="Security",
            usage="ban_check <ip>",
            description="Checks if an IP address matches any active ban rule.",
        )
        def check_ban_cmd(ip_str: str):
            clean_ip = ip_str.strip()
            matched = core.match_ip_ban(clean_ip)
            if not matched:
                safe_print(f"[BAN] {clean_ip} is NOT currently blocked.")
                return
            rule_key, info = matched
            exp = info.get("expires_at") or "permanent"
            muted = " | logs=HIDDEN" if info.get("hide_logs") else ""
            safe_print(
                f"[BAN] {clean_ip} IS BLOCKED by rule {rule_key} | scope={info.get('scope', 'tickets')} | "
                f"expires={exp}{muted} | reason={info.get('reason', '')}"
            )

        handler.start()
    except Exception as exc:
        logger.warning(f"[CLI] Console handler failed to initialize: {exc}")

# ==============================================================================
# Standalone FastAPI REST Service Supervisor & /api/* Reverse Proxy
# ==============================================================================

API_SCRIPT_PATH = os.path.join(BASE_DIR, "api.py")
_api_process = None
_api_supervisor_thread = None
_api_supervisor_started = False
_api_external_detected = False
_api_shutting_down = False
_api_manual_stopped = False
_api_immediate_restart = False
_api_supervisor_lock = threading.Lock()
_api_recovery_lock = threading.Lock()
_api_last_recovery_ts = 0.0
_API_AUTO_RECOVERY_COOLDOWN_S = 10.0
_HOP_BY_HOP_HEADERS = frozenset({
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailers",
    "transfer-encoding",
    "upgrade",
    "content-encoding",
    "content-length",
})

def _get_api_port() -> int:
    try:
        return int(os.environ.get("API_PORT", "8401"))
    except ValueError:
        return 8401

def _is_local_port_open(port: int, timeout: float = 0.25) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=timeout):
            return True
    except OSError:
        return False

def _stop_api_subprocess():
    global _api_shutting_down, _api_process
    _api_shutting_down = True
    proc = _api_process
    if proc is not None and proc.poll() is None:
        try:
            proc.terminate()
            proc.wait(timeout=3)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
    _api_process = None

atexit.register(_stop_api_subprocess)

def _api_supervisor_loop():
    global _api_process, _api_immediate_restart, _api_supervisor_started, _api_external_detected
    backoff = 1.0
    spawned_once = False
    while not _api_shutting_down:
        if not os.path.exists(API_SCRIPT_PATH):
            break
        api_host = os.environ.get("API_HOST", "0.0.0.0")
        api_port = _get_api_port()
        if not spawned_once:
            if _is_local_port_open(api_port):
                if not _api_external_detected:
                    _api_external_detected = True
                    logger.info(f"[REST API] Detected existing listener on 127.0.0.1:{api_port}; proxying /api/* to it.")
                break
        else:
            close_deadline = time.time() + 2.0
            while _is_local_port_open(api_port, timeout=0.1) and time.time() < close_deadline:
                time.sleep(0.1)

        cmd = [
            sys.executable,
            "-m",
            "uvicorn",
            "api:app",
            "--host",
            api_host,
            "--port",
            str(api_port),
            "--log-level",
            "warning",
        ]
        try:
            proc = subprocess.Popen(cmd, cwd=BASE_DIR)
            _api_process = proc
            spawned_once = True
            logger.info(f"[REST API] Started api.py Uvicorn subprocess (PID {proc.pid}) on {api_host}:{api_port}")
            started_at = time.monotonic()
            exit_code = proc.wait()
            if _api_shutting_down:
                break
            if _api_immediate_restart:
                _api_immediate_restart = False
                backoff = 1.0
                logger.info("[REST API] Restarting api.py Uvicorn subprocess...")
                continue
            if time.monotonic() - started_at >= 30:
                backoff = 1.0
            logger.warning(f"[REST API] Uvicorn subprocess exited with code {exit_code}; restarting in {backoff:.0f}s.")
        except Exception as e:
            logger.error(f"[REST API] Failed to launch api.py subprocess: {e}")

        time.sleep(backoff)
        backoff = min(backoff * 2, 60.0)
    with _api_supervisor_lock:
        _api_supervisor_started = False


def get_api_subservice_status(probe_http: bool = True) -> dict:
    port = _get_api_port()
    proc = _api_process
    pid = proc.pid if proc is not None else None
    running = proc is not None and proc.poll() is None
    returncode = None if proc is None else proc.poll()
    port_open = _is_local_port_open(port, timeout=0.3)

    info = {
        "host": os.environ.get("API_HOST", "0.0.0.0"),
        "port": port,
        "script_exists": os.path.exists(API_SCRIPT_PATH),
        "disabled": os.environ.get("DISABLE_API_PROCESS") == "1",
        "supervisor_active": bool(_api_supervisor_started and _api_supervisor_thread and _api_supervisor_thread.is_alive()),
        "shutting_down": _api_shutting_down,
        "managed_process_running": running,
        "pid": pid,
        "returncode": returncode,
        "port_open": port_open,
        "health": None,
        "health_error": None,
    }
    if probe_http and port_open:
        try:
            resp = requests.get(f"http://127.0.0.1:{port}/api/status", timeout=2.0)
            if resp.status_code == 200:
                info["health"] = resp.json()
            else:
                info["health_error"] = f"HTTP {resp.status_code}"
        except Exception as e:
            info["health_error"] = str(e)
    return info


def start_api_subservice() -> tuple[bool, str]:
    global _api_shutting_down, _api_manual_stopped, _api_supervisor_started, _api_external_detected
    if os.environ.get("DISABLE_API_PROCESS") == "1":
        return False, "API subprocess is disabled via DISABLE_API_PROCESS=1."
    if not os.path.exists(API_SCRIPT_PATH):
        return False, f"api.py not found at {API_SCRIPT_PATH}."
    port = _get_api_port()
    with _api_supervisor_lock:
        _api_shutting_down = False
        _api_manual_stopped = False
        _api_external_detected = False
        if _api_process is not None and _api_process.poll() is None:
            return True, f"API subservice is already running (PID {_api_process.pid}, port {port})."
        if _is_local_port_open(port, timeout=0.25):
            _api_external_detected = True
            return True, f"External API listener already active on 127.0.0.1:{port}."
        if _api_supervisor_thread is None or not _api_supervisor_thread.is_alive():
            _api_supervisor_started = False

    start_api_subprocess()
    deadline = time.time() + 5.0
    while time.time() < deadline:
        if _is_local_port_open(port, timeout=0.2):
            pid = _api_process.pid if _api_process else None
            return True, f"API subservice started (PID {pid}, port {port})."
        time.sleep(0.15)
    return False, f"API subservice launch requested, but 127.0.0.1:{port} did not open within 5s."


def stop_api_subservice() -> tuple[bool, str]:
    global _api_manual_stopped
    _api_manual_stopped = True
    proc = _api_process
    pid = proc.pid if proc is not None else None
    was_running = proc is not None and proc.poll() is None
    _stop_api_subprocess()
    if was_running:
        return True, f"Stopped managed API subservice (PID {pid})."
    port = _get_api_port()
    if _is_local_port_open(port, timeout=0.2):
        return False, f"No managed API subprocess was running, but an external process is still listening on 127.0.0.1:{port}."
    return True, "API subservice is already stopped."


def restart_api_subservice() -> tuple[bool, str]:
    global _api_immediate_restart, _api_shutting_down, _api_manual_stopped
    if os.environ.get("DISABLE_API_PROCESS") == "1":
        return False, "API subprocess is disabled via DISABLE_API_PROCESS=1."
    _api_manual_stopped = False
    port = _get_api_port()
    proc = _api_process
    if proc is not None and proc.poll() is None and _api_supervisor_thread is not None and _api_supervisor_thread.is_alive():
        _api_shutting_down = False
        _api_immediate_restart = True
        old_pid = proc.pid
        try:
            proc.terminate()
            proc.wait(timeout=3)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
        deadline = time.time() + 5.0
        while time.time() < deadline:
            new_proc = _api_process
            if new_proc is not None and new_proc.pid != old_pid and new_proc.poll() is None and _is_local_port_open(port, timeout=0.2):
                return True, f"Restarted API subservice (old PID {old_pid} -> new PID {new_proc.pid}, port {port})."
            time.sleep(0.15)
        return False, f"Terminated old API process (PID {old_pid}), waiting for port {port} to reopen."

    return start_api_subservice()

def start_api_subprocess():
    global _api_supervisor_started, _api_supervisor_thread
    with _api_supervisor_lock:
        if _api_supervisor_started:
            return
        if os.environ.get("DISABLE_API_PROCESS") == "1":
            return
        if "unittest" in sys.modules:
            return
        if not os.path.exists(API_SCRIPT_PATH):
            return
        is_reloader_active = os.environ.get("WERKZEUG_RUN_MAIN") is not None
        if is_reloader_active and os.environ.get("WERKZEUG_RUN_MAIN") != "true":
            return

        _api_supervisor_started = True
        _api_supervisor_thread = threading.Thread(
            target=_api_supervisor_loop,
            daemon=True,
            name="APISupervisorThread",
        )
        _api_supervisor_thread.start()

def _attempt_api_auto_recovery(reason: str) -> bool:
    global _api_last_recovery_ts
    if os.environ.get("DISABLE_API_PROCESS") == "1" or "unittest" in sys.modules:
        return False
    if _api_manual_stopped or not os.path.exists(API_SCRIPT_PATH):
        return False

    api_port = _get_api_port()
    with _api_recovery_lock:
        if _is_local_port_open(api_port, timeout=0.2):
            return True
        now = time.monotonic()
        if (now - _api_last_recovery_ts) < _API_AUTO_RECOVERY_COOLDOWN_S:
            return False
        _api_last_recovery_ts = now

        logger.warning(f"[REST API Proxy] Triggering automatic recovery ({reason})...")
        proc = _api_process
        if proc is not None and proc.poll() is None:
            ok, msg = restart_api_subservice()
        else:
            ok, msg = start_api_subservice()

        if ok:
            logger.info(f"[REST API Proxy] Auto-recovery succeeded: {msg}")
        else:
            logger.warning(f"[REST API Proxy] Auto-recovery did not complete: {msg}")
        return ok


@app.before_request
def ensure_api_subprocess():
    if not _api_manual_stopped and not _api_supervisor_started and not _api_external_detected:
        start_api_subprocess()

@app.route("/api", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"])
@app.route("/api/<path:subpath>", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"])
def proxy_api_request(subpath: str = ""):
    if not _api_manual_stopped and not _api_supervisor_started and not _api_external_detected:
        start_api_subprocess()

    api_port = _get_api_port()
    if _api_external_detected and not _is_local_port_open(api_port, timeout=0.15):
        _attempt_api_auto_recovery(f"external listener on 127.0.0.1:{api_port} is no longer reachable")
    elif _api_supervisor_started and not _is_local_port_open(api_port, timeout=0.15):
        deadline = time.time() + 4.0
        while time.time() < deadline:
            if _is_local_port_open(api_port, timeout=0.2):
                break
            time.sleep(0.1)

    if subpath:
        if "\\" in subpath or any(seg == ".." for seg in subpath.split("/")):
            return jsonify({"success": False, "detail": "Invalid API path."}), 400
    target_path = f"/api/{subpath}" if subpath else "/api"
    qs = request.query_string.decode("utf-8", errors="replace") if request.query_string else ""
    upstream_url = f"http://127.0.0.1:{api_port}{target_path}"
    if qs:
        upstream_url = f"{upstream_url}?{qs}"

    fwd_headers = {}
    for k, v in request.headers.items():
        lk = k.lower()
        if lk in _HOP_BY_HOP_HEADERS or lk in ("host", "accept-encoding", "x-forwarded-for", "cf-connecting-ip", "x-real-ip"):
            continue
        fwd_headers[k] = v

    client_ip = get_client_ip()
    if client_ip and client_ip != "unknown":
        fwd_headers["X-Forwarded-For"] = client_ip
    fwd_headers["X-Forwarded-Host"] = request.host
    fwd_headers["X-Forwarded-Proto"] = request.scheme
    fwd_headers["Accept-Encoding"] = "identity"

    req_body = request.get_data()

    def _send_upstream():
        return requests.request(
            method=request.method,
            url=upstream_url,
            headers=fwd_headers,
            data=req_body,
            stream=True,
            allow_redirects=False,
            timeout=(5, 60),
        )

    try:
        upstream_resp = _send_upstream()
    except requests.RequestException as e:
        logger.warning(f"[REST API Proxy] Failed reaching 127.0.0.1:{api_port}{target_path}: {e}")
        if _attempt_api_auto_recovery(f"proxy request failed for {target_path}: {e}"):
            try:
                upstream_resp = _send_upstream()
            except requests.RequestException as retry_err:
                logger.warning(f"[REST API Proxy] Retry after auto-recovery failed for 127.0.0.1:{api_port}{target_path}: {retry_err}")
                return jsonify({
                    "success": False,
                    "detail": "REST API service is currently unavailable.",
                }), 503
        else:
            return jsonify({
                "success": False,
                "detail": "REST API service is currently unavailable.",
            }), 503

    resp_headers = [
        (k, v)
        for k, v in upstream_resp.headers.items()
        if k.lower() not in _HOP_BY_HOP_HEADERS
    ]

    content_type = upstream_resp.headers.get("Content-Type", "")
    is_sse = "text/event-stream" in content_type.lower()

    if is_sse:
        def _stream_sse():
            try:
                for chunk in upstream_resp.iter_content(chunk_size=1):
                    if chunk:
                        yield chunk
            finally:
                upstream_resp.close()

        return Response(
            _stream_sse(),
            status=upstream_resp.status_code,
            headers=resp_headers,
            direct_passthrough=True,
        )

    def _stream_body():
        try:
            for chunk in upstream_resp.iter_content(chunk_size=65536):
                if chunk:
                    yield chunk
        finally:
            upstream_resp.close()

    return Response(
        _stream_body(),
        status=upstream_resp.status_code,
        headers=resp_headers,
    )

start_console_handler()
core.start_auto_mem_gc_worker(before_gc=prune_login_attempts, log_label="WebServer")

if __name__ == "__main__":
    import sys
    
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    
    host = os.environ.get("HOST", "0.0.0.0")
    try:
        port = int(os.environ.get("SERVER_PORT", "8400"))
    except ValueError:
        port = 8400
        
    start_server_checker_worker()
    start_ticket_auto_archive_worker()
    start_api_subprocess()
    app.run(host=host, port=port, debug=False)