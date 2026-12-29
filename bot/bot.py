import asyncio
from datetime import datetime, timezone
import io
import json
import logging
import os
import re
import sys
import hashlib
import threading
import time
from urllib.parse import quote
import traceback
from typing import Any, Callable, Optional

import aiohttp
import disnake
from disnake.ext import commands
from dotenv import load_dotenv
import requests

try:
    from server.scoring import calculate_server_top_score
except ImportError:
    try:
        from scoring import calculate_server_top_score  # pyright: ignore[reportMissingImports]
    except ImportError:
        calculate_server_top_score = None  # pyright: ignore[reportConstantRedefinition]

load_dotenv()

_server_dir = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
# the web server's .env (server/.env) also configures the bot when it is started from the repository
load_dotenv(os.path.join(_server_dir, ".env"))
if os.path.isdir(_server_dir) and _server_dir not in sys.path:
    sys.path.append(_server_dir)
import ticket_merge  # noqa: E402  (manual ticket merging, shared with the web server)  # pyright: ignore[reportMissingImports]
import ticket_utils  # noqa: E402  (transcripts, media refresh, auto-archive helpers)  # pyright: ignore[reportMissingImports]
import bot_features  # noqa: E402  (admin panel features: moderation, automod, welcome, FAQ, custom commands...)  # pyright: ignore[reportMissingImports]

TOKEN = os.getenv("DISCORD_BOT_TOKEN", "").strip()
GUILD_ID = (os.getenv("DISCORD_GUILD_ID", "").strip() or "1547514559097733141")
TICKETS_CATEGORY_ID = (os.getenv("DISCORD_TICKETS_CATEGORY_ID", "").strip() or "1547529007334162432")
SUGGESTIONS_DISCUSSION_CHANNEL_ID = int(os.getenv("DISCORD_SUGGESTIONS_DISCUSSION_CHANNEL_ID", "").strip() or "1555617766827098192")
BUGS_DISCUSSION_CHANNEL_ID = int(os.getenv("DISCORD_BUGS_DISCUSSION_CHANNEL_ID", "").strip() or "1555618312333951066")

ERROR_ALERT_CHANNEL_ID = int(os.getenv("DISCORD_ERROR_ALERT_CHANNEL_ID", "").strip() or "1559242589251702895")
ERROR_ALERT_PING_USER_ID = (os.getenv("DISCORD_ERROR_ALERT_PING_USER_ID", "").strip() or "1096176878575956119")
CRASH_ALERT_CHANNEL_ID = int(os.getenv("DISCORD_CRASH_ALERT_CHANNEL_ID", "").strip() or "1562502830580048035")

DEFAULT_SERVER_BASE_URL = os.getenv("SERVER_BASE_URL", "https://rbwr.hotment.dev").rstrip("/")
RBWR_API_URL = os.getenv("RBWR_API_URL", f"{DEFAULT_SERVER_BASE_URL}/api/public/servers")
LOCAL_SERVER_PORT = os.getenv("SERVER_PORT", "8400").strip() or "8400"

logging.basicConfig(level=logging.INFO,
                    format="[%(asctime)s] [%(levelname)s] %(name)s: %(message)s")
log = logging.getLogger("rbwr-bot")

INFO_ALIASES = {
    "aprm": "APRM", "rtp": "RTP", "xenon": "Xenon",
    "reactor_temp": "Reactor Temp", "temperature": "Reactor Temp",
    "outputmw": "Output (MW)", "recirc1": "Recirc1", "recirc2": "Recirc2",
    "pps": "PointsPerSecond",
}

INFO_CHOICES = [
    disnake.OptionChoice(name="APRM", value="aprm"),
    disnake.OptionChoice(name="RTP", value="rtp"),
    disnake.OptionChoice(name="Xenon", value="xenon"),
    disnake.OptionChoice(name="Reactor Temperature", value="reactor_temp"),
    disnake.OptionChoice(name="Output (MW)", value="outputmw"),
    disnake.OptionChoice(name="Recirc 1", value="recirc1"),
    disnake.OptionChoice(name="Recirc 2", value="recirc2"),
    disnake.OptionChoice(name="Points / second", value="pps"),
    disnake.OptionChoice(name="ALL", value="all"),
]

def is_server_public(server: dict[str, Any]) -> bool:
    """
    Returns True only if the server is confirmed to be public.
    Filters out private/VIP servers based on is_private flags,
    privateServerOwnerId, or internal state metadata.
    """
    if not isinstance(server, dict):
        return False

    if server.get("isPrivate") is True:
        return False
    if server.get("is_private") is True:
        return False
    if server.get("IsPrivate") is True:
        return False

    owner_id = server.get("privateServerOwnerId")
    if owner_id not in (None, "", 0, "None", "null", False):
        return False

    st = server.get("state")
    if isinstance(st, dict):
        if st.get("IsPrivate") is True or st.get("isPrivate") is True:
            return False

    return True

def is_exact_job_or_server_id_match(query: str, job_id: str) -> bool:
    """
    Returns True ONLY if query is an exact match for:
    1. The full Job ID (with or without hyphens).
    2. The shortened Server ID (e.g. '77f6-4b2f' or '77f64b2f'), which is parts[1]-parts[2] of the UUID.
    3. The first 8-character block of the UUID (e.g. '00109df1').
    Partial queries (e.g. '77f6', 'b', '001') return False.
    """
    if not query or not job_id:
        return False
    q = query.strip().lower()
    jid = job_id.strip().lower()
    if not q or not jid:
        return False

    if q == jid:
        return True

    clean_jid = jid.replace("-", "")
    clean_q = q.replace("-", "")
    if clean_q == clean_jid and len(clean_q) >= 8:
        return True

    j_parts = [p for p in jid.split("-") if p]
    if len(j_parts) >= 3:
        short_id = f"{j_parts[1]}-{j_parts[2]}"
        short_id_compact = f"{j_parts[1]}{j_parts[2]}"
        if q == short_id or q == short_id_compact:
            return True

        q_parts = [p for p in q.split("-") if p]
        if len(q_parts) == 2 and q_parts[0] == j_parts[1] and q_parts[1] == j_parts[2]:
            return True

    if len(j_parts) >= 1 and len(q) == 8 and q == j_parts[0]:
        return True

    return False

def normalize_server_power(server: dict[str, Any]) -> dict[str, Any]:
    """
    Ensures 'Output (MW)' is automatically populated on Unit 2 (and Unit 1)
    using 'PradDoSieci' or fallback keys so it is uniform and easy to consume.
    """
    if not isinstance(server, dict):
        return server
    state = server.get("state")
    if isinstance(state, dict):
        for u_name in ("Unit1", "Unit2"):
            u = state.get(u_name)
            if isinstance(u, dict) and u.get("Output (MW)") is None:
                p_val = u.get("PradDoSieci")
                if p_val is None:
                    p_val = u.get("Output") or u.get("Power") or u.get("megawatts")
                if p_val is not None:
                    u["Output (MW)"] = p_val
    return server

class RBWRClient:
    def __init__(
        self,
        api_url: str | None = None,
        data_supplier: Callable[[bool], dict[str, Any]] | None = None,
    ):
        self.api_url = api_url or RBWR_API_URL
        self.data_supplier = data_supplier
        self.session: aiohttp.ClientSession | None = None
        self.cache: dict[str, Any] | None = None

    def start(self) -> bool:
        if self.session is None or self.session.closed:
            self.session = aiohttp.ClientSession(headers={
                "User-Agent": "RBWR-Discord-Bot/1.0",
                "Accept": "application/json",
            })
        return True

    async def close(self):
        if self.session and not self.session.closed:
            await self.session.close()

    async def fetch(self, public_only: bool = True) -> dict[str, Any]:
        if self.data_supplier is not None:
            try:
                res = await asyncio.to_thread(self.data_supplier, public_only)
                if isinstance(res, dict):
                    servers = res.get("data", {}).get("servers", [])
                    if isinstance(servers, list):
                        for s in servers:
                            normalize_server_power(s)
                        if public_only:
                            res = dict(res, data=dict(res.get("data", {}), servers=[s for s in servers if is_server_public(s)]))
                    self.cache = res
                    return res
            except Exception as ex:
                log.warning(f"[RBWRClient] Direct server data supplier failed, falling back to HTTP: {ex}")

        if self.session is None or self.session.closed:
            self.start()

        session = self.session
        if session is None:
            raise RuntimeError("Failed to start RBWR HTTP client session")

        last_error = None
        params = {"public_only": "true"} if public_only else None
        try:
            async with session.get(self.api_url, params=params, timeout=aiohttp.ClientTimeout(total=20)) as r:
                if r.status == 200:
                    data = await r.json(content_type=None)
                    if isinstance(data, dict):
                        servers = data.get("data", {}).get("servers", [])
                        if isinstance(servers, list):
                            for s in servers:
                                normalize_server_power(s)
                            if public_only:
                                filtered = [s for s in servers if is_server_public(s)]
                                data["data"] = dict(data.get("data", {}), servers=filtered)
                        self.cache = data
                        return data
                last_error = f"HTTP {r.status}"
        except Exception as e:
            last_error = str(e)

        if self.cache is not None:
            if public_only:
                cached_copy = dict(self.cache)
                raw_servers = cached_copy.get("data", {}).get("servers", [])
                if isinstance(raw_servers, list):
                    cached_copy["data"] = dict(cached_copy.get("data", {}), servers=[s for s in raw_servers if is_server_public(s)])
                return cached_copy
            return self.cache
        raise RuntimeError(f"Failed to fetch RBWR data from server API: {last_error}")

    @staticmethod
    def norm(value: str) -> str:
        return value.strip().lower().replace("-", "")

    @staticmethod
    def short_id(job_id: str) -> str:
        parts = [p for p in job_id.split("-") if p]
        return f"{parts[1]}-{parts[2]}" if len(parts) >= 3 else job_id

    async def find_server(
        self,
        server_id: str,
        public_only: bool = True,
        allow_exact_private: bool = False,
    ) -> dict[str, Any] | None:
        can_check_private = allow_exact_private or not public_only
        payload = await self.fetch(public_only=not can_check_private)
        servers = payload.get("data", {}).get("servers", [])
        wanted = self.norm(server_id)

        for server in servers:
            if not is_server_public(server):
                continue
            job_id = str(server.get("jobId", ""))
            if not job_id:
                continue
            if (
                self.norm(job_id) == wanted or
                self.norm(self.short_id(job_id)) == wanted or
                is_exact_job_or_server_id_match(server_id, job_id)
            ):
                return server

        if can_check_private:
            for server in servers:
                if is_server_public(server):
                    continue
                job_id = str(server.get("jobId", ""))
                if not job_id:
                    continue
                if is_exact_job_or_server_id_match(server_id, job_id):
                    return server

        return None

    async def fetch_score_breakdown(self, server_id: str) -> dict[str, Any] | None:
        target_jid = (server_id or "").strip()
        try:
            server = await self.find_server(server_id, allow_exact_private=True)
            if server:
                target_jid = str(server.get("jobId", server_id)).strip()
        except Exception:
            pass

        if not target_jid or not re.fullmatch(r"[A-Za-z0-9-]+", target_jid):
            return None

        if self.session is None or self.session.closed:
            self.start()
        if not self.session:
            return None

        encoded_jid = quote(target_jid, safe="")
        urls = [f"{DEFAULT_SERVER_BASE_URL}/api/servers/{encoded_jid}/score_breakdown"]
        if "127.0.0.1" not in DEFAULT_SERVER_BASE_URL and "localhost" not in DEFAULT_SERVER_BASE_URL:
            urls.append(f"http://127.0.0.1:{LOCAL_SERVER_PORT}/api/servers/{encoded_jid}/score_breakdown")

        for u in urls:
            try:
                async with self.session.get(u, timeout=aiohttp.ClientTimeout(total=8)) as r:
                    if r.status == 200:
                        data = await r.json(content_type=None)
                        if isinstance(data, dict) and data.get("success"):
                            return data
            except Exception:
                pass
        return None

    async def calculate(
        self,
        unit: int = 1,
        demand: float | None = None,
        thermal: float | None = None,
        recirc_override: float | None = None,
    ) -> dict[str, Any] | None:
        payload: dict[str, Any] = {"unit": unit}
        if demand is not None:
            payload["demand"] = demand
        if thermal is not None:
            payload["thermal"] = thermal
        if recirc_override is not None:
            payload["recirc_override"] = recirc_override

        if self.session is None or self.session.closed:
            self.start()

        if self.session and not self.session.closed:
            urls = [f"{DEFAULT_SERVER_BASE_URL}/api/calculate"]
            if "127.0.0.1" not in DEFAULT_SERVER_BASE_URL and "localhost" not in DEFAULT_SERVER_BASE_URL:
                urls.append(f"http://127.0.0.1:{LOCAL_SERVER_PORT}/api/calculate")

            for u in urls:
                try:
                    async with self.session.post(u, json=payload, timeout=aiohttp.ClientTimeout(total=8)) as r:
                        if r.status == 200:
                            data = await r.json(content_type=None)
                            if isinstance(data, dict) and data.get("success"):
                                return data.get("data")
                except Exception:
                    pass

        try:
            from server.calculator import calculate_reactor_metrics
            return calculate_reactor_metrics(unit=unit, demand=demand, thermal=thermal, recirc_override=recirc_override)
        except Exception:
            try:
                from calculator import calculate_reactor_metrics  # pyright: ignore[reportMissingImports]
                return calculate_reactor_metrics(unit=unit, demand=demand, thermal=thermal, recirc_override=recirc_override)
            except Exception:
                return None

    async def fetch_latest_version(self) -> dict[str, Any] | None:
        if self.session is None or self.session.closed:
            self.start()

        if self.session and not self.session.closed:
            urls = [f"{DEFAULT_SERVER_BASE_URL}/api/version/latest"]
            if "127.0.0.1" not in DEFAULT_SERVER_BASE_URL and "localhost" not in DEFAULT_SERVER_BASE_URL:
                urls.append(f"http://127.0.0.1:{LOCAL_SERVER_PORT}/api/version/latest")

            for u in urls:
                try:
                    async with self.session.get(u, timeout=aiohttp.ClientTimeout(total=8)) as r:
                        if r.status == 200:
                            data = await r.json(content_type=None)
                            if isinstance(data, dict) and "version" in data:
                                return data
                except Exception:
                    pass

            try:
                async with self.session.get(
                    "https://api.github.com/repos/Hotment/RBWR-Utility/releases/latest",
                    headers={"User-Agent": "RBWR-Discord-Bot/1.0"},
                    timeout=aiohttp.ClientTimeout(total=8),
                ) as r:
                    if r.status == 200:
                        rel = await r.json(content_type=None)
                        tag_name = rel.get("tag_name", "")
                        version = tag_name.lstrip("vV") if tag_name else "unknown"
                        pub = rel.get("published_at", "")
                        release_date = pub.split("T")[0] if pub else ""
                        html_url = rel.get("html_url", "https://github.com/Hotment/RBWR-Utility/releases/latest")
                        download_url = html_url
                        assets = []
                        for a in rel.get("assets", []):
                            assets.append({"name": a.get("name"), "size": a.get("size"), "download_url": a.get("browser_download_url")})

                        for a in assets:
                            aname = (a.get("name") or "").lower()
                            if "win-x64" in aname and aname.endswith(".exe"):
                                download_url = a.get("download_url") or html_url
                                break
                        if download_url == html_url:
                            for a in assets:
                                aname = (a.get("name") or "").lower()
                                if aname.endswith((".exe", ".zip")):
                                    download_url = a.get("download_url") or html_url
                                    break
                        return {
                            "version": version,
                            "tag_name": tag_name,
                            "name": rel.get("name", f"Release {version}"),
                            "release_date": release_date,
                            "notes": rel.get("body", "") or "No release notes available.",
                            "html_url": html_url,
                            "download_url": download_url,
                            "assets": assets,
                        }
            except Exception:
                pass

        return {
            "version": "2.0.5",
            "tag_name": "v2.0.5",
            "name": "RBWR Utility v2.0.5",
            "release_date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "published_at": datetime.now(timezone.utc).isoformat(),
            "notes": "Latest verified stable build of the RBWR Utility suite.",
            "html_url": "https://github.com/Hotment/RBWR-Utility/releases/latest",
            "download_url": "https://github.com/Hotment/RBWR-Utility/releases/latest",
            "assets": [
                {
                    "name": "RBWR_APR_Overlay_Windows_x64.zip",
                    "size": 75000000,
                    "download_url": "https://github.com/Hotment/RBWR-Utility/releases/latest"
                }
            ],
        }

disnake_bot: commands.InteractionBot | None = None
disnake_bot_loop: asyncio.AbstractEventLoop | None = None

_last_error_hashes: dict[str, float] = {}
_error_lock = threading.Lock()

def _should_suppress_error(origin: str, error_type: str, error_msg: str, cooldown_seconds: float = 5.0) -> bool:
    """
    Prevents flooding Discord channels / hitting 429 rate limits if identical errors
    occur rapidly in a loop. Allows new/different errors through immediately.
    """
    signature = f"{origin}:{error_type}:{error_msg[:120]}"
    now = time.time()
    with _error_lock:
        for k in list(_last_error_hashes.keys()):
            if now - _last_error_hashes[k] > 60:
                del _last_error_hashes[k]
        last_time = _last_error_hashes.get(signature, 0.0)
        if (now - last_time) < cooldown_seconds:
            return True
        _last_error_hashes[signature] = now
        return False

def _build_alert_payload_dict(
    origin: str,
    error: BaseException | str,
    full_traceback: str,
    context_info: dict[str, Any] | None = None,
    ping_user_id: str = ERROR_ALERT_PING_USER_ID,
    entry: dict[str, Any] | None = None,
) -> tuple[str, dict[str, Any], bytes | None]:
    err_type = type(error).__name__ if isinstance(error, BaseException) else "Exception"
    err_msg = str(error) if error else "Unknown error"

    mention_content = f"<@{ping_user_id}> Critical Exception Alert in {origin}"

    embed = disnake.Embed(
        title=f"[{origin}] {err_type}"[:256],
        color=0xEF4444,
        timestamp=datetime.now(timezone.utc),
    )

    if context_info:
        for k, v in context_info.items():
            if v is not None and str(v).strip():
                embed.add_field(name=str(k)[:256], value=str(v)[:1024], inline=True)

    err_display = f"{err_type}: {err_msg}"
    embed.add_field(name="Error Details", value=err_display[:1024], inline=False)
    if entry:
        embed.add_field(name="Occurrences", value=str(entry.get("count", 1)), inline=True)
        embed.add_field(name="Admin Panel", value=f"[Open error #{entry.get('id')}]({DEFAULT_SERVER_BASE_URL}/admin/errors)", inline=True)

    tb_clean = (full_traceback or "").strip()
    file_bytes: bytes | None = None

    if len(tb_clean) <= 3200:
        embed.description = f"```py\n{tb_clean}\n```" if tb_clean else "```py\nNo traceback available\n```"
    else:
        top_slice = tb_clean[:350]
        bottom_slice = tb_clean[-2600:]
        embed.description = (
            f"```py\n{top_slice}\n\n"
            f"... [Traceback truncated. Full stack trace attached as traceback.txt] ...\n\n"
            f"{bottom_slice}\n```"
        )
        file_bytes = tb_clean.encode("utf-8")

    embed.set_footer(text="RBWR System Fault Monitor")
    return mention_content, embed.to_dict(), file_bytes  # pyright: ignore[reportReturnType]

def _record_error_entry(
    origin: str,
    err_type: str,
    err_msg: str,
    full_tb: str,
    context_info: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """Stores the error in the admin panel's error monitor (data/errors.json)."""
    try:
        return bot_features.record_error(origin, err_type, err_msg, full_tb, context_info)
    except Exception as ex:
        log.warning(f"[Error Monitor] Could not record error: {ex}")
        return None
      
def _build_alert_action_view() -> disnake.ui.View | None:
    try:
        view = disnake.ui.View(timeout=None)
        view.add_item(disnake.ui.Button(
            label="Bug Reports & Tickets",
            url=f"{DEFAULT_SERVER_BASE_URL}/tickets",
            style=disnake.ButtonStyle.link,
        ))
        view.add_item(disnake.ui.Button(
            label="Web Portal",
            url=DEFAULT_SERVER_BASE_URL,
            style=disnake.ButtonStyle.link,
        ))
        return view
    except Exception:
        return None

def _build_crash_action_view(admin_url: str) -> disnake.ui.View | None:
    try:
        view = disnake.ui.View(timeout=None)
        view.add_item(disnake.ui.Button(
            label="Open Crashes Dashboard",
            url=admin_url,
            style=disnake.ButtonStyle.link,
        ))
        view.add_item(disnake.ui.Button(
            label="Web Portal",
            url=DEFAULT_SERVER_BASE_URL,
            style=disnake.ButtonStyle.link,
        ))
        return view
    except Exception:
        return None

async def send_interaction_error(
    inter: disnake.Interaction,
    title: str,
    description: str,
    error: BaseException | None = None,
    ephemeral: bool = True,
) -> None:
    c_items: list[Any] = [
        disnake.ui.TextDisplay(f"## {title}\n{description}"),
    ]
    if error is not None:
        err_type = type(error).__name__
        err_msg = str(error).strip() or "No additional diagnostic info."
        if len(err_msg) > 350:
            err_msg = err_msg[:350] + "..."
        c_items.append(disnake.ui.Separator(divider=True))
        c_items.append(disnake.ui.TextDisplay(f"**Diagnostic Code:** `{err_type}`\n```{err_msg}```"))

    c_items.append(disnake.ui.Separator(divider=False))
    c_items.append(disnake.ui.TextDisplay("-# RBWR Fault Monitor • Automated Incident Logging"))
    c_items.append(disnake.ui.ActionRow(
        disnake.ui.Button(label="Submit Ticket / Report", url=f"{DEFAULT_SERVER_BASE_URL}/tickets"),
        disnake.ui.Button(label="Web Portal", url=DEFAULT_SERVER_BASE_URL),
    ))
    container = disnake.ui.Container(*c_items, accent_colour=disnake.Color.red())

    embed = disnake.Embed(
        title=title[:256],
        description=description,
        color=0xEF4444,
        timestamp=datetime.now(timezone.utc),
    )
    if error is not None:
        err_type = type(error).__name__
        err_msg = str(error).strip() or "No additional diagnostic info."
        embed.add_field(name="Diagnostic Code", value=f"`{err_type}`", inline=True)
        embed.add_field(name="Details", value=f"```{err_msg[:500]}```", inline=False)
    embed.set_footer(text="RBWR Fault Monitor")

    view = disnake.ui.View()
    view.add_item(disnake.ui.Button(label="Submit Ticket / Report", url=f"{DEFAULT_SERVER_BASE_URL}/tickets"))
    view.add_item(disnake.ui.Button(label="Web Portal", url=DEFAULT_SERVER_BASE_URL))

    try:
        if inter.response.is_done():
            try:
                await inter.followup.send(components=[container], ephemeral=ephemeral)
            except Exception:
                await inter.followup.send(embed=embed, view=view, ephemeral=ephemeral)
        else:
            try:
                await inter.response.send_message(components=[container], ephemeral=ephemeral)
            except Exception:
                await inter.response.send_message(embed=embed, view=view, ephemeral=ephemeral)
    except Exception as ex:
        log.warning(f"[Discord Error Handler] Failed to send interaction error: {ex}")

async def _send_alert_coro(
    channel_id: int,
    content: str,
    embed_dict: dict[str, Any],
    file_bytes: bytes | None = None,
    view: disnake.ui.View | None = None,
    action_type: str = "alert",
    admin_url: str = "",
) -> bool:
    global disnake_bot
    if not disnake_bot:
        return False
    try:
        channel = disnake_bot.get_channel(channel_id)
        if not channel:
            channel = await disnake_bot.fetch_channel(channel_id)

        if not channel or not hasattr(channel, "send") or not isinstance(channel, disnake.abc.Messageable):
            log.warning(f"[Discord Alert] Channel {channel_id} not found or cannot send messages.")
            return False

        if view is None:
            if action_type == "crash":
                view = _build_crash_action_view(admin_url)
            else:
                view = _build_alert_action_view()

        embed = disnake.Embed.from_dict(embed_dict)  # pyright: ignore[reportArgumentType]
        send_kwargs: dict[str, Any] = {"content": content, "embed": embed}
        if file_bytes:
            send_kwargs["file"] = disnake.File(io.BytesIO(file_bytes), filename="traceback.txt")
        if view:
            send_kwargs["view"] = view

        await channel.send(**send_kwargs)
        log.info(f"[Discord Alert] Successfully sent alert to channel {channel_id} via Disnake bot")
        return True
    except Exception as ex:
        log.warning(f"[Discord Alert] Disnake channel send failed: {ex}")
        return False

def _send_error_alert_http(
    content: str,
    embed_dict: dict[str, Any],
    file_bytes: bytes | None = None,
    channel_id: int = ERROR_ALERT_CHANNEL_ID,
    token: str | None = None,
    components: list[dict[str, Any]] | None = None,
) -> bool:
    bot_token = token or TOKEN or os.getenv("DISCORD_BOT_TOKEN", "").strip()
    if not bot_token:
        log.warning("[Discord Alert] DISCORD_BOT_TOKEN not configured; cannot dispatch alert via REST API.")
        return False

    url = f"https://discord.com/api/v10/channels/{channel_id}/messages"
    headers = {"Authorization": f"Bot {bot_token}"}
    payload_data: dict[str, Any] = {
        "content": content,
        "embeds": [embed_dict],
    }
    if components is not None:
        payload_data["components"] = components
    else:
        payload_data["components"] = [
            {
                "type": 1,
                "components": [
                    {
                        "type": 2,
                        "style": 5,
                        "label": "Bug Reports & Tickets",
                        "url": f"{DEFAULT_SERVER_BASE_URL}/tickets",
                    },
                    {
                        "type": 2,
                        "style": 5,
                        "label": "Web Portal",
                        "url": DEFAULT_SERVER_BASE_URL,
                    },
                ],
            }
        ]

    try:
        if file_bytes:
            data = {"payload_json": json.dumps(payload_data)}
            files = {"files[0]": ("traceback.txt", file_bytes, "text/plain")}
            resp = requests.post(url, headers=headers, data=data, files=files, timeout=8)
        else:
            headers["Content-Type"] = "application/json"
            resp = requests.post(url, headers=headers, json=payload_data, timeout=8)

        if resp.status_code in (200, 201):
            log.info(f"[Discord Alert] Error alert dispatched via HTTP REST API to channel {channel_id}")
            return True
        else:
            log.warning(f"[Discord Alert] Discord REST API error {resp.status_code}: {resp.text}")
            return False
    except Exception as ex:
        log.warning(f"[Discord Alert] HTTP REST request failed: {ex}")
        return False

async def send_error_alert_async(
    origin: str,
    error: BaseException | str,
    traceback_str: str | None = None,
    context_info: dict[str, Any] | None = None,
    channel_id: int = ERROR_ALERT_CHANNEL_ID,
    ping_user_id: str = ERROR_ALERT_PING_USER_ID,
) -> bool:
    try:
        err_type = type(error).__name__ if isinstance(error, BaseException) else "Exception"
        err_msg = str(error) if error else "Unknown"
        full_tb = traceback_str or (traceback.format_exc() if isinstance(error, BaseException) else str(error))
        if full_tb.strip() == "NoneType: None":
            full_tb = ""
        entry = _record_error_entry(origin, err_type, err_msg, full_tb, context_info)
        if _should_suppress_error(origin, err_type, err_msg):
            log.info(f"[Discord Alert] Suppressed duplicate alert for {origin} ({err_type}) within cooldown.")
            return False

        content, embed_dict, file_bytes = _build_alert_payload_dict(
            origin=origin,
            error=error,
            full_traceback=full_tb,
            context_info=context_info,
            ping_user_id=ping_user_id,
            entry=entry,
        )

        alert_view = _build_alert_action_view()
        sent = await _send_alert_coro(channel_id, content, embed_dict, file_bytes, view=alert_view)
        if sent:
            return True

        return _send_error_alert_http(
            content=content,
            embed_dict=embed_dict,
            file_bytes=file_bytes,
            channel_id=channel_id,
        )
    except Exception as ex:
        log.error(f"[Discord Alert] Unexpected error in send_error_alert_async: {ex}", exc_info=True)
        return False

def report_error_to_discord(
    origin: str,
    error: BaseException | str,
    traceback_str: str | None = None,
    context_info: dict[str, Any] | None = None,
    channel_id: int = ERROR_ALERT_CHANNEL_ID,
    ping_user_id: str = ERROR_ALERT_PING_USER_ID,
    token: str | None = None,
) -> bool:
    try:
        err_type = type(error).__name__ if isinstance(error, BaseException) else "Exception"
        err_msg = str(error) if error else "Unknown"
        full_tb = traceback_str or (traceback.format_exc() if isinstance(error, BaseException) else str(error))
        if full_tb.strip() == "NoneType: None":
            full_tb = ""
        entry = _record_error_entry(origin, err_type, err_msg, full_tb, context_info)
        if _should_suppress_error(origin, err_type, err_msg):
            log.info(f"[Discord Alert] Suppressed duplicate alert for {origin} ({err_type}) within cooldown.")
            return False

        content, embed_dict, file_bytes = _build_alert_payload_dict(
            origin=origin,
            error=error,
            full_traceback=full_tb,
            context_info=context_info,
            ping_user_id=ping_user_id,
            entry=entry,
        )

        global disnake_bot, disnake_bot_loop
        if disnake_bot and disnake_bot.is_ready() and disnake_bot_loop and disnake_bot_loop.is_running():
            try:
                fut = asyncio.run_coroutine_threadsafe(
                    _send_alert_coro(channel_id, content, embed_dict, file_bytes, action_type="alert"),
                    disnake_bot_loop,
                )
                if fut.result(timeout=6):
                    return True
            except Exception as bot_send_err:
                log.warning(f"[Discord Alert] Disnake loop send failed: {bot_send_err}. Falling back to REST API.")

        return _send_error_alert_http(
            content=content,
            embed_dict=embed_dict,
            file_bytes=file_bytes,
            channel_id=channel_id,
            token=token,
        )
    except Exception as ex:
        log.error(f"[Discord Alert] Unexpected error in report_error_to_discord: {ex}", exc_info=True)
        return False

_crash_discord_lock = threading.Lock()
_crash_bundle_messages: dict[str, str] = {}
_crash_new_ping_timestamps: list[float] = []
CRASH_DISCORD_GLOBAL_WINDOW_SEC = 300   # 5 minutes
CRASH_DISCORD_GLOBAL_LIMIT = 3          # max 3 new Discord crash pings per 5 minutes


def _reset_crash_discord_state() -> None:
    with _crash_discord_lock:
        _crash_bundle_messages.clear()
        _crash_new_ping_timestamps.clear()


def _allow_new_crash_discord_ping(now_ts: float | None = None) -> bool:
    ts = time.time() if now_ts is None else now_ts
    with _crash_discord_lock:
        recent = [t for t in _crash_new_ping_timestamps if ts - t < CRASH_DISCORD_GLOBAL_WINDOW_SEC]
        _crash_new_ping_timestamps[:] = recent
        if len(recent) >= CRASH_DISCORD_GLOBAL_LIMIT:
            return False
        _crash_new_ping_timestamps.append(ts)
        return True


async def _send_crash_alert_coro(
    channel_id: int,
    content: str,
    embed_dict: dict[str, Any],
    file_bytes: bytes | None = None,
    admin_url: str = "",
) -> str | None:
    global disnake_bot
    if not disnake_bot:
        return None
    try:
        channel = disnake_bot.get_channel(channel_id)
        if not channel:
            channel = await disnake_bot.fetch_channel(channel_id)
        if not channel or not hasattr(channel, "send") or not isinstance(channel, disnake.abc.Messageable):
            log.warning(f"[Discord Alert] Channel {channel_id} not found or cannot send messages.")
            return None

        view = _build_crash_action_view(admin_url)
        embed = disnake.Embed.from_dict(embed_dict)  # pyright: ignore[reportArgumentType]
        send_kwargs: dict[str, Any] = {"content": content, "embed": embed, "view": view}
        if file_bytes:
            send_kwargs["file"] = disnake.File(io.BytesIO(file_bytes), filename="traceback.txt")

        sent_msg = await channel.send(**send_kwargs)
        log.info(f"[Discord Alert] Sent crash alert message {sent_msg.id} to channel {channel_id} via Disnake bot")
        return str(sent_msg.id)
    except Exception as ex:
        log.warning(f"[Discord Alert] Disnake crash channel send failed: {ex}")
        return None


async def _edit_crash_alert_coro(
    channel_id: int,
    message_id: str,
    content: str,
    embed_dict: dict[str, Any],
    admin_url: str = "",
) -> tuple[bool, bool]:
    global disnake_bot
    if not disnake_bot:
        return False, False
    try:
        channel = disnake_bot.get_channel(channel_id)
        if not channel:
            channel = await disnake_bot.fetch_channel(channel_id)
        if not channel or not hasattr(channel, "get_partial_message"):
            return False, False

        partial = channel.get_partial_message(int(message_id))  # pyright: ignore[reportAttributeAccessIssue]
        embed = disnake.Embed.from_dict(embed_dict)  # pyright: ignore[reportArgumentType]
        view = _build_crash_action_view(admin_url)
        await partial.edit(
            content=content,
            embed=embed,
            view=view,
            allowed_mentions=disnake.AllowedMentions.none(),
        )
        log.info(f"[Discord Alert] Updated bundled crash alert message {message_id} in channel {channel_id}")
        return True, False
    except disnake.NotFound:
        log.info(f"[Discord Alert] Previous crash alert message {message_id} no longer exists; will post fresh alert.")
        return False, True
    except Exception as ex:
        log.warning(f"[Discord Alert] Disnake crash message edit failed for {message_id}: {ex}")
        return False, False


def _send_crash_alert_http(
    content: str,
    embed_dict: dict[str, Any],
    file_bytes: bytes | None = None,
    channel_id: int = CRASH_ALERT_CHANNEL_ID,
    token: str | None = None,
    components: list[dict[str, Any]] | None = None,
) -> str | None:
    bot_token = token or TOKEN or os.getenv("DISCORD_BOT_TOKEN", "").strip()
    if not bot_token:
        log.warning("[Discord Alert] DISCORD_BOT_TOKEN not configured; cannot dispatch crash alert via REST API.")
        return None

    url = f"https://discord.com/api/v10/channels/{channel_id}/messages"
    headers = {"Authorization": f"Bot {bot_token}"}
    payload_data: dict[str, Any] = {
        "content": content,
        "embeds": [embed_dict],
    }
    if components is not None:
        payload_data["components"] = components

    try:
        if file_bytes:
            data = {"payload_json": json.dumps(payload_data)}
            files = {"files[0]": ("traceback.txt", file_bytes, "text/plain")}
            resp = requests.post(url, headers=headers, data=data, files=files, timeout=8)
        else:
            headers["Content-Type"] = "application/json"
            resp = requests.post(url, headers=headers, json=payload_data, timeout=8)

        if resp.status_code in (200, 201):
            msg_id = None
            try:
                msg_id = resp.json().get("id")
            except Exception:
                msg_id = None
            log.info(f"[Discord Alert] Crash alert dispatched via HTTP REST API to channel {channel_id} (id={msg_id})")
            return str(msg_id) if msg_id else ""
        log.warning(f"[Discord Alert] Discord REST API error {resp.status_code}: {resp.text}")
        return None
    except Exception as ex:
        log.warning(f"[Discord Alert] HTTP REST crash send failed: {ex}")
        return None


def _edit_crash_alert_http(
    channel_id: int,
    message_id: str,
    content: str,
    embed_dict: dict[str, Any],
    token: str | None = None,
    components: list[dict[str, Any]] | None = None,
) -> tuple[bool, bool]:
    bot_token = token or TOKEN or os.getenv("DISCORD_BOT_TOKEN", "").strip()
    if not bot_token:
        return False, False

    url = f"https://discord.com/api/v10/channels/{channel_id}/messages/{message_id}"
    headers = {
        "Authorization": f"Bot {bot_token}",
        "Content-Type": "application/json",
    }
    payload_data: dict[str, Any] = {
        "content": content,
        "embeds": [embed_dict],
        "allowed_mentions": {"parse": []},
    }
    if components is not None:
        payload_data["components"] = components

    try:
        resp = requests.patch(url, headers=headers, json=payload_data, timeout=8)
        if resp.status_code in (200, 201):
            log.info(f"[Discord Alert] Updated bundled crash alert message {message_id} via HTTP REST API")
            return True, False
        if resp.status_code == 404:
            log.info(f"[Discord Alert] Previous crash alert message {message_id} returned 404; will post fresh alert.")
            return False, True
        log.warning(f"[Discord Alert] Discord REST PATCH error {resp.status_code}: {resp.text}")
        return False, False
    except Exception as ex:
        log.warning(f"[Discord Alert] HTTP REST crash edit failed: {ex}")
        return False, False


def report_crash_to_discord(
    crash: dict[str, Any],
    occurrence_count: int = 1,
    channel_id: int = CRASH_ALERT_CHANNEL_ID,
    ping_user_id: str = ERROR_ALERT_PING_USER_ID,
    token: str | None = None,
    bundle_key: str | None = None,
    existing_message_id: str | None = None,
    on_message_id: Callable[[str], None] | None = None,
) -> bool:
    try:
        crash_id = crash.get("id", "Unknown")
        version = crash.get("version", "Unknown")
        os_info = crash.get("os_info", "Unknown")
        build_origin = (crash.get("build_origin") or "").strip() or "Unknown (Legacy Client)"
        raw_tb = (crash.get("traceback") or "").strip()
        first_line = raw_tb.splitlines()[0] if raw_tb else "Fatal Application Crash"

        effective_bundle_key = (
            bundle_key
            or crash.get("bundle_key")
            or hashlib.sha256(f"{version}|{first_line}".encode("utf-8")).hexdigest()[:24]
        )

        admin_url = f"{DEFAULT_SERVER_BASE_URL}/admin/crashes"
        origin_suffix = f" | {build_origin}" if build_origin != "Official Release" else ""
        content = f"<@{ping_user_id}> Crash Report: Fatal Desktop Overlay Crash (v{version}{origin_suffix})"

        embed = disnake.Embed(
            title=f"Fatal Desktop Application Crash (v{version})",
            color=0xEF4444,
            timestamp=datetime.now(timezone.utc),
        )

        crash_id_label = f"#{crash_id} (latest)" if occurrence_count > 1 else f"#{crash_id}"
        occ_label = f"{occurrence_count} (bundled)" if occurrence_count > 1 else str(occurrence_count)

        embed.add_field(name="Crash ID", value=crash_id_label, inline=True)
        embed.add_field(name="App Version", value=f"v{version}", inline=True)
        embed.add_field(name="Build Origin", value=str(build_origin)[:128], inline=True)
        embed.add_field(name="Operating System", value=str(os_info)[:256], inline=True)
        embed.add_field(name="Reports", value=occ_label, inline=True)
        embed.add_field(name="Admin Panel", value=f"[Open Crashes Dashboard]({admin_url})", inline=False)

        file_bytes: bytes | None = None
        if len(raw_tb) <= 3200:
            embed.description = f"```py\n{raw_tb}\n```" if raw_tb else "```py\nNo traceback provided\n```"
        else:
            top_slice = raw_tb[:350]
            bottom_slice = raw_tb[-2600:]
            embed.description = (
                f"```py\n{top_slice}\n\n"
                f"... [Traceback truncated. Full stack trace attached as traceback.txt] ...\n\n"
                f"{bottom_slice}\n```"
            )
            file_bytes = raw_tb.encode("utf-8")

        embed.set_footer(text="RBWR Desktop Crash Monitoring")
        embed_dict: dict = embed.to_dict()  # pyright: ignore[reportAssignmentType]

        crash_components = [
            {
                "type": 1,
                "components": [
                    {
                        "type": 2,
                        "style": 5,
                        "label": "Open Crashes Dashboard",
                        "url": admin_url,
                    },
                    {
                        "type": 2,
                        "style": 5,
                        "label": "Web Portal",
                        "url": DEFAULT_SERVER_BASE_URL,
                    },
                ],
            }
        ]

        with _crash_discord_lock:
            target_msg_id = str(existing_message_id) if existing_message_id else _crash_bundle_messages.get(effective_bundle_key)

        global disnake_bot, disnake_bot_loop
        bot_ready = bool(disnake_bot and disnake_bot.is_ready() and disnake_bot_loop and disnake_bot_loop.is_running())

        if target_msg_id:
            edited_ok = False
            not_found = False
            if bot_ready and disnake_bot_loop is not None:
                try:
                    fut = asyncio.run_coroutine_threadsafe(
                        _edit_crash_alert_coro(channel_id, target_msg_id, content, embed_dict, admin_url=admin_url),
                        disnake_bot_loop,
                    )
                    edited_ok, not_found = fut.result(timeout=6)
                except Exception as bot_edit_err:
                    log.warning(f"[Discord Alert] Disnake loop edit failed for crash alert: {bot_edit_err}. Falling back to REST API.")

            if not edited_ok and not not_found:
                edited_ok, not_found = _edit_crash_alert_http(
                    channel_id=channel_id,
                    message_id=target_msg_id,
                    content=content,
                    embed_dict=embed_dict,
                    token=token,
                    components=crash_components,
                )

            if edited_ok:
                with _crash_discord_lock:
                    _crash_bundle_messages[effective_bundle_key] = target_msg_id
                return True

            if not_found:
                with _crash_discord_lock:
                    _crash_bundle_messages.pop(effective_bundle_key, None)
            else:
                return False

        if not _allow_new_crash_discord_ping():
            log.warning(
                f"[Discord Alert] Global crash ping throttle reached ({CRASH_DISCORD_GLOBAL_LIMIT} per "
                f"{CRASH_DISCORD_GLOBAL_WINDOW_SEC}s). Skipping new Discord ping for crash #{crash_id} (v{version})."
            )
            return False

        sent_msg_id: str | None = None
        if bot_ready and disnake_bot_loop is not None:
            try:
                fut = asyncio.run_coroutine_threadsafe(
                    _send_crash_alert_coro(channel_id, content, embed_dict, file_bytes, admin_url=admin_url),
                    disnake_bot_loop,
                )
                sent_msg_id = fut.result(timeout=6)
            except Exception as bot_send_err:
                log.warning(f"[Discord Alert] Disnake loop send failed for crash alert: {bot_send_err}. Falling back to REST API.")

        if sent_msg_id is None:
            sent_msg_id = _send_crash_alert_http(
                content=content,
                embed_dict=embed_dict,
                file_bytes=file_bytes,
                channel_id=channel_id,
                token=token,
                components=crash_components,
            )

        if sent_msg_id is None:
            return False

        if sent_msg_id:
            with _crash_discord_lock:
                _crash_bundle_messages[effective_bundle_key] = sent_msg_id
            if on_message_id:
                try:
                    on_message_id(sent_msg_id)
                except Exception as cb_err:
                    log.warning(f"[Discord Alert] Failed to persist crash message ID {sent_msg_id}: {cb_err}")
        return True
    except Exception as ex:
        log.error(f"[Discord Alert] Unexpected error in report_crash_to_discord: {ex}", exc_info=True)
        return False

class TicketBridge:
    def __init__(self):
        self.load_suggestions: Callable[[], dict[str, Any]] | None = None
        self.save_suggestions: Callable[[dict[str, Any]], None] | None = None
        self.load_admins: Callable[[], dict[str, Any]] | None = None
        self.is_website_admin: Callable[[str], bool] | None = None
        self.is_any_website_admin: Callable[[str], bool] | None = None
        self.broadcast_dashboard: Callable[[], None] | None = None
        self.broadcast_ticket_update: Callable[..., None] | None = None

    def is_configured(self) -> bool:
        return bool(self.load_suggestions and self.save_suggestions and self.is_website_admin)

ticket_bridge = TicketBridge()

def configure_ticket_bridge(
    load_suggestions: Callable[[], dict[str, Any]] | None = None,
    save_suggestions: Callable[[dict[str, Any]], None] | None = None,
    load_admins: Callable[[], dict[str, Any]] | None = None,
    is_website_admin: Callable[[str], bool] | None = None,
    broadcast_dashboard: Callable[[], None] | None = None,
    broadcast_ticket_update: Callable[..., None] | None = None,
    is_any_website_admin: Callable[[str], bool] | None = None,
):
    ticket_bridge.load_suggestions = load_suggestions
    ticket_bridge.save_suggestions = save_suggestions
    ticket_bridge.load_admins = load_admins
    ticket_bridge.is_website_admin = is_website_admin
    ticket_bridge.is_any_website_admin = is_any_website_admin or is_website_admin
    ticket_bridge.broadcast_dashboard = broadcast_dashboard
    ticket_bridge.broadcast_ticket_update = broadcast_ticket_update

def is_user_in_guild(discord_id: str | int | None) -> bool:
    """
    Checks if a Discord user is currently in the configured guild (GUILD_ID).
    Returns True if present, False otherwise.
    """
    global disnake_bot, disnake_bot_loop
    if not discord_id:
        return False
    try:
        uid = int(str(discord_id).strip())
    except (ValueError, TypeError):
        return False

    if not disnake_bot or not disnake_bot.is_ready() or not disnake_bot_loop or not disnake_bot_loop.is_running():
        return False

    bot_ref = disnake_bot

    async def _check():
        try:
            guild_id = int(GUILD_ID)
            guild = bot_ref.get_guild(guild_id)
            if not guild:
                guild = await bot_ref.fetch_guild(guild_id)
            if not guild:
                return False

            member = guild.get_member(uid)
            if member is not None:
                return True

            try:
                member = await guild.fetch_member(uid)
                return member is not None
            except disnake.NotFound:
                return False
            except Exception as e:
                log.warning(f"[Guild Check] fetch_member failed for {uid}: {e}")
                return False
        except Exception as ex:
            log.warning(f"[Guild Check] Guild check error for {uid}: {ex}")
            return False

    try:
        fut = asyncio.run_coroutine_threadsafe(_check(), disnake_bot_loop)
        return bool(fut.result(timeout=4))
    except Exception as ex:
        log.warning(f"[Guild Check] Guild check execution error: {ex}")
        return False

_TICKET_CLOSED_STATUSES = {"fixed", "resolved", "implemented", "accepted", "invalid", "declined", "closed"}
_bot_deleted_forwarded_msg_ids: set[str] = set()
_ticket_channel_locks: dict[int, asyncio.Lock] = {}


def _get_ticket_channel_lock(ticket_id: int) -> asyncio.Lock:
    lock = _ticket_channel_locks.get(ticket_id)
    if lock is None:
        lock = asyncio.Lock()
        _ticket_channel_locks[ticket_id] = lock
    return lock


def _format_ticket_reply_chunks(
    message_text: str,
    sender_name: str,
    sender_type: str = "author",
    source: str | None = None,
    timestamp: str | None = None,
) -> list[str]:
    is_admin = (sender_type == "admin")
    src = (source or "").strip().lower()
    if src == "discord_dm":
        role_label = "Administrator (via Discord DM)" if is_admin else "Ticket Author (via Discord DM)"
    elif src == "web":
        role_label = "Administrator (via Website)" if is_admin else "Ticket Author (via Website)"
    else:
        role_label = "Administrator" if is_admin else "Ticket Author"

    ts_suffix = ""
    if timestamp:
        try:
            dt = datetime.fromisoformat(str(timestamp).replace("Z", "+00:00"))
            ts_suffix = f" ({dt.strftime('%Y-%m-%d %H:%M UTC')})"
        except Exception:
            pass

    header = f"**[{role_label}] {sender_name}**{ts_suffix}:\n"
    body = (message_text or "").strip() or "(empty)"
    max_body = max(200, 1950 - len(header))
    if len(body) <= max_body:
        return [header + body]

    chunks: list[str] = []
    remaining = body
    first = True
    while remaining:
        limit = max_body if first else 1950
        part = remaining[:limit]
        remaining = remaining[limit:]
        chunks.append((header + part) if first else part)
        first = False
    return chunks


def _ticket_follower_ids(ticket: dict[str, Any]) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for f in ticket.get("followers") or []:
        if isinstance(f, dict):
            fid = str(f.get("discord_id") or "").strip()
            if fid and fid.isdigit() and fid not in seen:
                seen.add(fid)
                out.append(fid)
    return out


def _ticket_recipient_ids(
    ticket: dict[str, Any],
    exclude_id: str | None = None,
    include_followers: bool = True,
    include_upvoters: bool = False,
) -> list[int]:
    ids: list[int] = []
    seen: set[str] = set()
    exclude_str = str(exclude_id or "").strip()
    candidates = [str(ticket.get("discord_id") or "").strip()]
    if include_followers:
        candidates.extend(_ticket_follower_ids(ticket))
    if include_upvoters:
        for u in ticket.get("upvotes") or []:
            if u:
                candidates.append(str(u).strip())
    for raw in candidates:
        if not raw or not raw.isdigit() or raw in seen or (exclude_str and raw == exclude_str):
            continue
        seen.add(raw)
        ids.append(int(raw))
    return ids


def _user_can_reply_to_ticket(ticket: dict[str, Any], user_discord_id: str) -> bool:
    uid = str(user_discord_id or "").strip()
    if not uid:
        return False
    if str(ticket.get("discord_id") or "").strip() == uid:
        return True
    if uid in _ticket_follower_ids(ticket):
        return True
    if ticket_bridge.is_website_admin and ticket_bridge.is_website_admin(uid):
        return True
    return False


def _is_ticket_active(ticket: dict[str, Any]) -> bool:
    if ticket.get("merged_into") or ticket.get("archived"):
        return False
    status = str(ticket.get("status") or ("open" if ticket.get("type") == "bug_report" else "pending")).strip().lower()
    return status not in _TICKET_CLOSED_STATUSES


class TicketDmNotificationView(disnake.ui.View):
    def __init__(self, ticket_id: int):
        super().__init__(timeout=None)
        self.add_item(
            disnake.ui.Button(
                label=f"Reply to Ticket #{ticket_id}",
                style=disnake.ButtonStyle.primary,
                custom_id=f"ticket_dm_reply:{ticket_id}",
            )
        )
        self.add_item(
            disnake.ui.Button(
                label="View Ticket on Website",
                style=disnake.ButtonStyle.link,
                url=f"{DEFAULT_SERVER_BASE_URL}/tickets?ticket={ticket_id}",
            )
        )


class TicketDmPickerView(disnake.ui.View):
    def __init__(self, tickets: list[dict[str, Any]]):
        super().__init__(timeout=None)
        for t in tickets[:5]:
            tid = t.get("id")
            if not tid:
                continue
            raw_title = (t.get("title") or t.get("suggestion") or t.get("description") or f"Ticket #{tid}").strip()
            short_title = raw_title[:45] + ("..." if len(raw_title) > 45 else "")
            self.add_item(
                disnake.ui.Button(
                    label=f"Reply to #{tid}: {short_title}"[:80],
                    style=disnake.ButtonStyle.primary,
                    custom_id=f"ticket_dm_reply:{tid}",
                )
            )


class TicketDmReplyModal(disnake.ui.Modal):
    def __init__(self, ticket_id: int, ticket_title: str = ""):
        self.ticket_id = ticket_id
        components = [
            disnake.ui.TextInput(
                label="Your Reply",
                custom_id="ticket_dm_reply_text",
                style=disnake.TextInputStyle.paragraph,
                placeholder="Type your reply to the developers (sent directly to the ticket thread)...",
                required=True,
                max_length=2000,
            )
        ]
        modal_title = f"Reply to Ticket #{ticket_id}"
        if ticket_title:
            candidate = f"Reply #{ticket_id}: {ticket_title}"
            modal_title = candidate[:45]
        super().__init__(
            title=modal_title,
            custom_id=f"ticket_dm_reply_modal:{ticket_id}",
            components=components,
        )

    async def callback(self, inter: disnake.ModalInteraction, /) -> None:
        await handle_ticket_dm_reply_modal(inter, self.ticket_id)


async def _deliver_user_dm_reply_to_ticket(
    ticket_id: int,
    user: disnake.User | disnake.Member,
    msg_text: str,
    dm_message_id: str | None = None,
) -> tuple[bool, str, dict[str, Any] | None]:
    """Appends a user's Discord DM reply to the ticket, broadcasts live to web, and forwards to Discord channels."""
    if not ticket_bridge.load_suggestions or not ticket_bridge.save_suggestions:
        return False, "Ticket bridge is currently offline. Please reply on the website.", None

    clean_text = (msg_text or "").strip()[:2000]
    if not clean_text:
        return False, "Reply message cannot be empty.", None

    sender_discord_id = str(user.id)
    data = ticket_bridge.load_suggestions()
    suggestions = data.get("suggestions", [])

    ticket = next((s for s in suggestions if s.get("id") == ticket_id), None)
    if not ticket:
        return False, f"Ticket #{ticket_id} could not be found.", None

    if not _user_can_reply_to_ticket(ticket, sender_discord_id):
        return False, f"You do not have permission to reply to Ticket #{ticket_id}.", None

    redirected_from: int | None = None
    seen_ids = {ticket_id}
    while ticket.get("merged_into"):
        next_id = ticket.get("merged_into")
        if next_id in seen_ids:
            break
        seen_ids.add(next_id)
        nxt = next((s for s in suggestions if s.get("id") == next_id), None)
        if not nxt:
            break
        redirected_from = ticket_id
        ticket = nxt

    resolved_id = ticket.get("id")
    messages = ticket.setdefault("messages", [])
    if dm_message_id and any(str(m.get("dm_message_id", "")) == str(dm_message_id) for m in messages):
        return True, f"Reply already delivered to Ticket #{resolved_id}.", ticket

    is_admin_sender = bool(ticket_bridge.is_website_admin and ticket_bridge.is_website_admin(sender_discord_id))
    is_primary_author = str(ticket.get("discord_id") or "").strip() == sender_discord_id
    sender_type = "admin" if (is_admin_sender and not is_primary_author) else "author"
    sender_name = getattr(user, "global_name", None) or user.display_name or user.name or "Discord User"
    sender_avatar = str(user.display_avatar.url) if getattr(user, "display_avatar", None) else ""

    new_msg_id = (max([m.get("id", 0) for m in messages]) if messages else 0) + 1
    new_msg_obj = {
        "id": new_msg_id,
        "sender_type": sender_type,
        "sender_name": sender_name,
        "sender_discord_id": sender_discord_id,
        "sender_avatar": sender_avatar,
        "message": clean_text,
        "source": "discord_dm",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        **({"dm_message_id": str(dm_message_id)} if dm_message_id else {}),
    }
    messages.append(new_msg_obj)
    if ticket.get("archived"):
        ticket["archived"] = False
        ticket["reopened_at"] = datetime.now(timezone.utc).isoformat()
    ticket_bridge.save_suggestions(data)

    if ticket_bridge.broadcast_dashboard:
        ticket_bridge.broadcast_dashboard()

    if ticket_bridge.broadcast_ticket_update:
        try:
            ticket_bridge.broadcast_ticket_update(
                resolved_id,
                new_msg_obj,
                messages,
                ticket.get("discord_id"),
                ticket.get("anonymous"),
                follower_ids=_ticket_follower_ids(ticket),
                is_hidden=bool(ticket.get("hidden")),
            )
        except TypeError:
            ticket_bridge.broadcast_ticket_update(
                resolved_id,
                new_msg_obj,
                messages,
                ticket.get("discord_id"),
                ticket.get("anonymous"),
            )

    if disnake_bot:
        last_discord_msg_id = None
        try:
            ch, recreated = await _ensure_ticket_channel_async(int(resolved_id), replay_if_recreated=True)
            if ch and not recreated:
                chunks = _format_ticket_reply_chunks(
                    clean_text,
                    sender_name=sender_name,
                    sender_type=sender_type,
                    source="discord_dm",
                )
                for chunk in chunks:
                    sent = await ch.send(content=chunk)
                    last_discord_msg_id = str(sent.id)
        except Exception as fwd_err:
            log.warning(f"[DM Reply Forward] Failed to ensure/forward DM reply for ticket #{resolved_id}: {fwd_err}")

        disc_tid = ticket.get("discussion_thread_id")
        if disc_tid:
            try:
                disc_ch = disnake_bot.get_channel(int(disc_tid)) or await disnake_bot.fetch_channel(int(disc_tid))
                if disc_ch and isinstance(disc_ch, (disnake.TextChannel, disnake.Thread)):
                    for chunk in _format_ticket_reply_chunks(
                        clean_text,
                        sender_name=sender_name,
                        sender_type=sender_type,
                        source="discord_dm",
                    ):
                        await disc_ch.send(content=chunk)
            except Exception as disc_err:
                log.warning(f"[DM Reply Forward] Failed to forward DM reply to discussion thread {disc_tid}: {disc_err}")

        if last_discord_msg_id:
            try:
                d2 = ticket_bridge.load_suggestions()
                for s in d2.get("suggestions", []):
                    if s.get("id") == resolved_id:
                        for m in s.get("messages", []):
                            if m.get("id") == new_msg_id:
                                m["discord_message_id"] = last_discord_msg_id
                                break
                        break
                ticket_bridge.save_suggestions(d2)
            except Exception as save_err:
                log.warning(f"[DM Reply Forward] Could not persist discord_message_id: {save_err}")

    log.info(f"[DM Reply] Ingested DM reply from {sender_name} (ID: {sender_discord_id}) into Ticket #{resolved_id}")
    status_str = str(ticket.get("status") or "").strip().upper()
    parts = [f"Reply delivered to Ticket #{resolved_id}."]
    if redirected_from:
        parts.append(f"Note: Ticket #{redirected_from} was merged into #{resolved_id}, so your reply was routed there.")
    if not _is_ticket_active(ticket) and status_str:
        parts.append(f"Note: This ticket is currently marked `{status_str}`, but developers can still see your message.")
    return True, " ".join(parts), ticket


async def handle_ticket_dm_reply_button(inter: disnake.MessageInteraction, ticket_id: int) -> None:
    if _check_and_mark_interaction(inter.id) or inter.response.is_done():
        return
    if not ticket_bridge.load_suggestions:
        await inter.response.send_message("Ticket system is temporarily unavailable. Please reply on the website.", ephemeral=True)
        return
    data = ticket_bridge.load_suggestions()
    ticket = next((s for s in data.get("suggestions", []) if s.get("id") == ticket_id), None)
    if not ticket:
        await inter.response.send_message(f"Ticket #{ticket_id} was not found (it may have been deleted).", ephemeral=True)
        return
    if not _user_can_reply_to_ticket(ticket, str(inter.author.id)):
        await inter.response.send_message(f"You do not have permission to reply to Ticket #{ticket_id}.", ephemeral=True)
        return
    title = (ticket.get("title") or "").strip()
    await inter.response.send_modal(TicketDmReplyModal(ticket_id=ticket_id, ticket_title=title))


async def handle_ticket_dm_reply_modal(inter: disnake.ModalInteraction, ticket_id: int) -> None:
    if _check_and_mark_interaction(inter.id) or inter.response.is_done():
        return
    await inter.response.defer(ephemeral=True)
    reply_text = (inter.text_values.get("ticket_dm_reply_text") or "").strip()
    ok, feedback, resolved = await _deliver_user_dm_reply_to_ticket(ticket_id, inter.author, reply_text)
    if ok and resolved:
        rid = int(resolved.get("id") or ticket_id)
        await inter.followup.send(feedback, view=TicketDmNotificationView(rid), ephemeral=True)
    else:
        await inter.followup.send(feedback, ephemeral=True)


def notify_ticket_author_dm(
    ticket: dict[str, Any],
    event_type: str,
    details: dict[str, Any],
) -> None:
    """
    Sends a direct message to the ticket author, and to merged-ticket followers for root updates ('status' / 'note').
    Private ticket messages ('message') notify only the root ticket author unless explicitly overridden.
    Supports members in the configured guild as well as users without mutual guilds
    who authorized the application via Discord OAuth2 / user-installed app.
    event_type can be: 'message', 'note', or 'status'.
    """
    global disnake_bot, disnake_bot_loop
    if not disnake_bot or not disnake_bot.is_ready() or not disnake_bot_loop or not disnake_bot_loop.is_running():
        return

    include_followers = bool(details.get("include_followers", event_type != "message"))
    status_upper = str(details.get("status") or "").strip().upper()
    include_upvoters = bool(
        event_type == "status"
        and status_upper in ("PLANNED", "CONFIRMED", "IMPLEMENTED", "ACCEPTED", "FIXED", "RESOLVED", "DECLINED", "INVALID")
    )
    recipient_ids = _ticket_recipient_ids(
        ticket,
        exclude_id=details.get("exclude_discord_id"),
        include_followers=include_followers,
        include_upvoters=include_upvoters,
    )
    if not recipient_ids:
        return

    bot_ref = disnake_bot

    async def _resolve_user(uid: int) -> disnake.Member | disnake.User | None:
        recipient: disnake.Member | disnake.User | None = None
        if GUILD_ID and str(GUILD_ID).isdigit():
            try:
                guild_id = int(GUILD_ID)
                guild = bot_ref.get_guild(guild_id)
                if not guild:
                    guild = await bot_ref.fetch_guild(guild_id)
                if guild:
                    recipient = guild.get_member(uid)
                    if not recipient:
                        try:
                            recipient = await guild.fetch_member(uid)
                        except (disnake.NotFound, disnake.HTTPException):
                            recipient = None
            except Exception as g_err:
                log.debug(f"[DM Notify] Guild lookup for user {uid} skipped: {g_err}")

        if not recipient:
            recipient = bot_ref.get_user(uid)
            if not recipient:
                try:
                    recipient = await bot_ref.fetch_user(uid)
                except disnake.NotFound:
                    log.info(f"[DM Notify] User {uid} not found on Discord.")
                    return None
                except Exception as u_err:
                    log.warning(f"[DM Notify] Could not fetch user {uid}: {u_err}")
                    return None
        return recipient

    async def _send_dm_async():
        try:
            ticket_id = ticket.get("id")
            is_bug = (ticket.get("type") == "bug_report")
            type_label = "Bug Report" if is_bug else "Suggestion"
            ticket_title = ticket.get("title") or (ticket.get("suggestion") or ticket.get("description") or f"{type_label} #{ticket_id}")[:60]
            footer_hint = f"Reply to this DM, click Reply, or start with #{ticket_id} to respond • rbwr.hotment.dev/tickets"

            embed = None
            if event_type == "message":
                sender_name = details.get("sender_name", "Administrator")
                msg_content = details.get("message", "")
                embed = disnake.Embed(
                    title=f"New Message: {type_label} #{ticket_id}",
                    description=f"**{sender_name}** sent a message regarding {type_label.lower()} **#{ticket_id}**:\n\n> {msg_content[:1500]}",
                    color=disnake.Color.blurple(),
                    timestamp=datetime.now(timezone.utc)
                )
                embed.add_field(name="Ticket Title", value=ticket_title, inline=False)
                embed.set_footer(text=footer_hint)

            elif event_type == "note":
                comment_by = details.get("comment_by", "Administrator")
                comment_text = details.get("comment", "")
                embed = disnake.Embed(
                    title=f"Developer Note: {type_label} #{ticket_id}",
                    description=f"A developer note was added or edited by **{comment_by}**:\n\n> {comment_text[:1500]}",
                    color=disnake.Color.gold(),
                    timestamp=datetime.now(timezone.utc)
                )
                embed.add_field(name="Ticket Title", value=ticket_title, inline=False)
                embed.set_footer(text=footer_hint)

            elif event_type == "status":
                new_status = str(details.get("status", "updated")).upper()
                changed_by = details.get("changed_by", "Administrator")
                resolved_ver = str(details.get("resolved_version") or ticket.get("resolved_version") or "").strip()
                embed_color = disnake.Color.green() if new_status in ("FIXED", "RESOLVED", "IMPLEMENTED", "ACCEPTED") else (
                    disnake.Color.red() if new_status in ("INVALID", "DECLINED", "CLOSED") else disnake.Color.blue()
                )
                embed = disnake.Embed(
                    title=f"Status Changed: {type_label} #{ticket_id}",
                    description=f"The status of {type_label.lower()} **#{ticket_id}** has been changed to **`{new_status}`** by **{changed_by}**.",
                    color=embed_color,
                    timestamp=datetime.now(timezone.utc)
                )
                embed.add_field(name="Ticket Title", value=ticket_title, inline=False)
                embed.add_field(name="New Status", value=f"`{new_status}`", inline=True)
                if resolved_ver:
                    embed.add_field(name="Release Version", value=f"`{resolved_ver}`", inline=True)
                embed.set_footer(text=footer_hint)

            if not embed:
                return

            dm_view = TicketDmNotificationView(int(ticket_id)) if ticket_id else None
            sent_dm_ids: list[str] = []

            for uid in recipient_ids:
                recipient = await _resolve_user(uid)
                if not recipient:
                    continue
                try:
                    sent_msg = await recipient.send(embed=embed, view=dm_view) if dm_view else await recipient.send(embed=embed)
                    sent_dm_ids.append(str(sent_msg.id))
                    log.info(f"[DM Notify] Successfully sent {event_type} DM to user {recipient} (ID: {uid}) for ticket #{ticket_id}")
                except disnake.Forbidden:
                    log.info(f"[DM Notify] Could not send DM to {recipient}: direct messages disabled by recipient or application not installed for DMs.")
                except Exception as ex:
                    log.warning(f"[DM Notify] Failed to send DM to {recipient}: {ex}")

            if sent_dm_ids and ticket_id and ticket_bridge.load_suggestions and ticket_bridge.save_suggestions:
                try:
                    d = ticket_bridge.load_suggestions()
                    for s in d.get("suggestions", []):
                        if s.get("id") == ticket_id:
                            existing = list(s.get("dm_notification_ids") or [])
                            for mid in sent_dm_ids:
                                if mid not in existing:
                                    existing.append(mid)
                            s["dm_notification_ids"] = existing[-30:]
                            break
                    ticket_bridge.save_suggestions(d)
                except Exception as track_err:
                    log.debug(f"[DM Notify] Could not store dm_notification_ids for ticket #{ticket_id}: {track_err}")

        except Exception as e:
            log.warning(f"[DM Notify] Error in _send_dm_async: {e}")

    try:
        asyncio.run_coroutine_threadsafe(_send_dm_async(), disnake_bot_loop)
    except Exception as ex:
        log.warning(f"[DM Notify] Failed to dispatch DM task: {ex}")

def send_test_notification_dm(
    user_id: str | int,
    message: str | None = None,
) -> tuple[bool, str]:
    global disnake_bot, disnake_bot_loop
    if not disnake_bot or not disnake_bot.is_ready() or not disnake_bot_loop or not disnake_bot_loop.is_running():
        return False, "Discord bot is not currently running or connected."

    raw_id = str(user_id).strip()
    clean_id = re.sub(r"[\"'<@!>]", "", raw_id).strip()
    if not clean_id.isdigit():
        return False, f"Invalid user ID '{raw_id}'. Must be a numeric Discord ID or mention."

    target_uid = int(clean_id)
    bot_ref = disnake_bot

    async def _send_coro():
        recipient: disnake.Member | disnake.User | None = None
        in_guild = False

        if GUILD_ID and str(GUILD_ID).isdigit():
            try:
                guild = bot_ref.get_guild(int(GUILD_ID))
                if not guild:
                    guild = await bot_ref.fetch_guild(int(GUILD_ID))
                if guild:
                    recipient = guild.get_member(target_uid)
                    if not recipient:
                        try:
                            recipient = await guild.fetch_member(target_uid)
                        except (disnake.NotFound, disnake.HTTPException):
                            recipient = None
                    if recipient:
                        in_guild = True
            except Exception as g_err:
                log.debug(f"[Test DM] Guild lookup skipped for {target_uid}: {g_err}")

        if not recipient:
            recipient = bot_ref.get_user(target_uid)
            if not recipient:
                try:
                    recipient = await bot_ref.fetch_user(target_uid)
                except disnake.NotFound:
                    return False, f"Discord user ID {target_uid} does not exist on Discord."
                except Exception as ex:
                    return False, f"Could not fetch user ID {target_uid}: {ex}"

        if not recipient:
            return False, f"Failed to resolve recipient for user ID {target_uid}."

        msg_body = (message or "").strip() or "This is a test notification from the RBWR Utility system verifying that direct message delivery is working properly."

        embed = disnake.Embed(
            title="System Test Notification",
            description=msg_body[:1500],
            color=disnake.Color.blurple(),
            timestamp=datetime.now(timezone.utc)
        )
        embed.add_field(name="Recipient", value=f"{recipient} (`{target_uid}`)", inline=True)
        embed.add_field(name="Mutual Guild", value="Yes (Server Member)" if in_guild else "No (User-Installed App)", inline=True)
        embed.set_footer(text="RBWR Community Portal • rbwr.hotment.dev/tickets")

        try:
            await recipient.send(embed=embed)
            guild_note = "in guild" if in_guild else "no mutual guild (user-installed app)"
            log.info(f"[Test DM] Successfully sent test DM to {recipient} (ID: {target_uid}) [{guild_note}]")
            return True, f"Successfully sent test notification to {recipient} (ID: {target_uid}) [{guild_note}]."
        except disnake.Forbidden:
            log.info(f"[Test DM] Could not send DM to {recipient}: direct messages disabled by recipient or application not installed for DMs.")
            return False, f"Cannot send DM to {recipient} (ID: {target_uid}): direct messages disabled by recipient or application not authorized for DMs."
        except Exception as ex:
            log.warning(f"[Test DM] Failed to send test DM to {recipient}: {ex}")
            return False, f"Failed to send DM to {recipient} (ID: {target_uid}): {ex}"

    try:
        fut = asyncio.run_coroutine_threadsafe(_send_coro(), disnake_bot_loop)
        return fut.result(timeout=10)
    except TimeoutError:
        return False, f"Timed out waiting for Discord API to send DM to user ID {target_uid}."
    except Exception as ex:
        return False, f"Execution error while dispatching test DM: {ex}"

class TicketPanelView(disnake.ui.View):
    def __init__(self, ticket_id: int, ticket_type: str, current_status: str, has_note: bool = False):
        super().__init__(timeout=None)
        self.ticket_id = ticket_id
        self.ticket_type = ticket_type
        self.current_status = (current_status or "open").lower()

        is_bug = (ticket_type == "bug_report")
        if is_bug:
            options = [
                disnake.SelectOption(label="Open", value="open", description="Newly reported bug", default=(self.current_status == "open")),
                disnake.SelectOption(label="Investigating", value="investigating", description="Investigating root cause", default=(self.current_status == "investigating")),
                disnake.SelectOption(label="Confirmed", value="confirmed", description="Bug reproduced and confirmed", default=(self.current_status == "confirmed")),
                disnake.SelectOption(label="Fixed", value="fixed", description="Bug resolved and deployed", default=(self.current_status in ("fixed", "resolved"))),
                disnake.SelectOption(label="Invalid", value="invalid", description="Not a bug or cannot reproduce", default=(self.current_status in ("invalid", "closed"))),
            ]
        else:
            options = [
                disnake.SelectOption(label="Pending", value="pending", description="Awaiting developer review", default=(self.current_status == "pending")),
                disnake.SelectOption(label="Considering", value="considering", description="Under active consideration", default=(self.current_status == "considering")),
                disnake.SelectOption(label="Planned", value="planned", description="Scheduled for implementation", default=(self.current_status == "planned")),
                disnake.SelectOption(label="Implemented", value="implemented", description="Feature is now live", default=(self.current_status in ("implemented", "accepted"))),
                disnake.SelectOption(label="Declined", value="declined", description="Will not be implemented", default=(self.current_status == "declined")),
            ]

        self.select_menu = disnake.ui.StringSelect(
            custom_id=f"ticket_status_select:{ticket_id}",
            placeholder=f"Change State (Current: {self.current_status.upper()})",
            min_values=1,
            max_values=1,
            options=options,
        )
        self.add_item(self.select_menu)

        note_label = "Edit Note" if has_note else "Add Note"
        self.note_button = disnake.ui.Button(
            label=note_label,
            style=disnake.ButtonStyle.secondary,
            custom_id=f"ticket_edit_note:{ticket_id}",
        )
        self.add_item(self.note_button)

        self.discuss_button = disnake.ui.Button(
            label="Open Discussions",
            style=disnake.ButtonStyle.primary,
            custom_id=f"ticket_open_discussions:{ticket_id}",
        )
        self.add_item(self.discuss_button)

        self.close_button = disnake.ui.Button(
            label="Close & Delete Channel",
            style=disnake.ButtonStyle.danger,
            custom_id=f"ticket_close_channel:{ticket_id}",
        )
        self.add_item(self.close_button)

    async def on_error(self, error: Exception, item: disnake.ui.Item, interaction: disnake.MessageInteraction) -> None:
        log.error(f"[TicketPanelView] Interaction error in component {getattr(item, 'custom_id', item)}: {error}", exc_info=error)
        tb_str = "".join(traceback.format_exception(type(error), error, error.__traceback__)) if error and getattr(error, "__traceback__", None) else traceback.format_exc()
        ctx = {
            "View": "TicketPanelView",
            "Ticket ID": str(getattr(self, "ticket_id", "unknown")),
            "Component": str(getattr(item, "custom_id", item)),
            "User": f"{interaction.author.name} (ID: {interaction.author.id})",
            "Channel": f"#{getattr(interaction.channel, 'name', 'unknown')} (ID: {interaction.channel_id})",
        }
        await send_error_alert_async(
            origin="Bot Ticket Panel View",
            error=error,
            traceback_str=tb_str,
            context_info=ctx,
        )
        await send_interaction_error(
            interaction,
            title="Ticket Action Fault",
            description="An unexpected error occurred while processing this ticket panel action.",
            error=error,
            ephemeral=True,
        )

class TicketNoteModal(disnake.ui.Modal):
    def __init__(self, ticket_id: int, current_note: str = ""):
        self.ticket_id = ticket_id
        components = [
            disnake.ui.TextInput(
                label="Admin Note",
                custom_id="ticket_note_text",
                style=disnake.TextInputStyle.paragraph,
                placeholder="Enter official developer / administrator note...",
                value=current_note[:2000] if current_note else None,
                required=False,
                max_length=2000,
            )
        ]
        title = f"Edit Note: Ticket #{ticket_id}" if current_note else f"Add Note: Ticket #{ticket_id}"
        super().__init__(
            title=title[:45],
            custom_id=f"ticket_note_modal:{ticket_id}",
            components=components,
        )

    async def callback(self, inter: disnake.ModalInteraction, /) -> None:
        await handle_ticket_note_submission(inter, self.ticket_id)

    async def on_error(self, error: Exception, interaction: disnake.ModalInteraction) -> None:
        log.error(f"[TicketNoteModal] Modal submission error for ticket #{self.ticket_id}: {error}", exc_info=error)
        tb_str = "".join(traceback.format_exception(type(error), error, error.__traceback__)) if error and getattr(error, "__traceback__", None) else traceback.format_exc()
        ctx = {
            "Modal": "TicketNoteModal",
            "Ticket ID": str(self.ticket_id),
            "User": f"{interaction.author.name} (ID: {interaction.author.id})",
            "Channel": f"#{getattr(interaction.channel, 'name', 'unknown')} (ID: {interaction.channel_id})",
        }
        await send_error_alert_async(
            origin="Bot Ticket Note Modal",
            error=error,
            traceback_str=tb_str,
            context_info=ctx,
        )
        await send_interaction_error(
            interaction,
            title=f"Ticket Note Submission Fault (#{self.ticket_id})",
            description="An unexpected error occurred while saving the administrator note.",
            error=error,
            ephemeral=True,
        )

_handled_interaction_ids: set[int] = set()

def _check_and_mark_interaction(inter_id: int) -> bool:
    """Returns True if this interaction has already been processed, preventing duplicate executions."""
    if inter_id in _handled_interaction_ids:
        return True
    _handled_interaction_ids.add(inter_id)
    if len(_handled_interaction_ids) > 1000:
        excess = len(_handled_interaction_ids) - 500
        for _ in range(excess):
            _handled_interaction_ids.pop()
    return False

def has_ticket_access(inter: disnake.Interaction, command: str = "panel") -> bool:
    sender_discord_id = str(inter.author.id)
    if bot_features.role_allows(inter.author, command):
        return True
    if ticket_bridge.is_any_website_admin and ticket_bridge.is_any_website_admin(sender_discord_id):
        return bool(ticket_bridge.is_website_admin and ticket_bridge.is_website_admin(sender_discord_id))
    return bool(isinstance(inter.author, disnake.Member) and inter.author.guild_permissions.administrator)

def is_inter_admin(inter: disnake.Interaction, section: str, command: str) -> bool:
    """
    Checks if an interaction author may use a staff command: website admins with the panel section,
    Discord administrators, or members with a role that has the command assigned.
    """
    return bot_features.staff_allowed(inter.author, section, "administrator", command)

def parse_embed_color(val: str | None) -> disnake.Color | None:
    if not val:
        return None
    val = val.strip().lower()
    color_map: dict[str, disnake.Color] = {
        "blurple": disnake.Color.blurple(),
        "blue": disnake.Color.blue(),
        "dark_blue": disnake.Color.dark_blue(),
        "red": disnake.Color.red(),
        "dark_red": disnake.Color.dark_red(),
        "green": disnake.Color.green(),
        "dark_green": disnake.Color.dark_green(),
        "gold": disnake.Color.gold(),
        "yellow": disnake.Color.yellow(),
        "orange": disnake.Color.orange(),
        "dark_orange": disnake.Color.dark_orange(),
        "purple": disnake.Color.purple(),
        "dark_purple": disnake.Color.dark_purple(),
        "magenta": disnake.Color.magenta(),
        "dark_theme": disnake.Color.dark_theme(),
        "dark": disnake.Color.dark_theme(),
        "teal": disnake.Color.teal(),
        "dark_teal": disnake.Color.dark_teal(),
        "cyan": disnake.Color.teal(),
        "grey": disnake.Color.greyple(),
        "gray": disnake.Color.greyple(),
    }
    if val in color_map:
        return color_map[val]
    clean_hex = val.lstrip("#").lstrip("0x")
    if len(clean_hex) == 3:
        clean_hex = "".join(c * 2 for c in clean_hex)
    try:
        hex_int = int(clean_hex, 16)
        return disnake.Color(hex_int)
    except ValueError:
        return None

def build_custom_embed(
    title: str | None = None,
    description: str | None = None,
    color: str | None = None,
    image_url: str | None = None,
    thumbnail_url: str | None = None,
    footer: str | None = None,
    footer_icon_url: str | None = None,
    author_name: str | None = None,
    author_icon_url: str | None = None,
    url: str | None = None,
    fields_str: str | None = None,
    json_data: str | None = None,
    include_timestamp: bool = True,
) -> disnake.Embed:
    if json_data:
        try:
            raw = json.loads(json_data.strip())
            if isinstance(raw, dict):
                embed_payload = raw.get("embed") or raw.get("embeds", [None])[0] or raw
                if isinstance(embed_payload, dict):
                    return disnake.Embed.from_dict(embed_payload)  # pyright: ignore[reportArgumentType]
            raise ValueError("JSON data must represent an embed dictionary object.")
        except json.JSONDecodeError as jde:
            raise ValueError(f"Invalid JSON syntax: {jde}")

    parsed_color = parse_embed_color(color) or disnake.Color(0x00D1FF)

    clean_title = title.replace(r"\n", "\n")[:256] if title else None
    clean_desc = description.replace(r"\n", "\n")[:4096] if description else None

    if not any([clean_title, clean_desc, image_url, thumbnail_url, fields_str, footer, author_name]):
        raise ValueError("Embed must contain at least one of: title, description, image, thumbnail, fields, or footer.")

    embed = disnake.Embed(
        title=clean_title,
        description=clean_desc,
        color=parsed_color,
        url=url or None,
    )

    if include_timestamp:
        embed.timestamp = datetime.now(timezone.utc)

    if footer:
        clean_footer = footer.replace(r"\n", "\n")[:2048]
        embed.set_footer(text=clean_footer, icon_url=footer_icon_url or None)

    if image_url:
        embed.set_image(url=image_url.strip())

    if thumbnail_url:
        embed.set_thumbnail(url=thumbnail_url.strip())

    if author_name:
        clean_author = author_name.replace(r"\n", "\n")[:256]
        embed.set_author(name=clean_author, icon_url=author_icon_url or None)

    if fields_str:
        fields_str = fields_str.strip()
        if fields_str.startswith("[") and fields_str.endswith("]"):
            try:
                f_list = json.loads(fields_str)
                if isinstance(f_list, list):
                    for item in f_list:
                        if isinstance(item, dict) and "name" in item and "value" in item:
                            embed.add_field(
                                name=str(item["name"])[:256],
                                value=str(item["value"])[:1024],
                                inline=bool(item.get("inline", False)),
                            )
            except Exception as e:
                log.warning(f"[Embed Build] Failed to parse fields JSON: {e}")
        else:
            parts = fields_str.split("|")
            for part in parts:
                if ":" in part:
                    k, v = part.split(":", 1)
                    k_clean = k.strip().replace(r"\n", "\n")[:256]
                    v_clean = v.strip().replace(r"\n", "\n")[:1024]
                    if k_clean and v_clean:
                        embed.add_field(name=k_clean, value=v_clean, inline=False)

    return embed

class EmbedBuilderModal(disnake.ui.Modal):
    def __init__(self, target_channel_id: int):
        self.target_channel_id = target_channel_id
        components = [
            disnake.ui.TextInput(
                label="Embed Title",
                custom_id="embed_title",
                style=disnake.TextInputStyle.short,
                placeholder="Title text (optional)...",
                required=False,
                max_length=256,
            ),
            disnake.ui.TextInput(
                label="Embed Description",
                custom_id="embed_description",
                style=disnake.TextInputStyle.paragraph,
                placeholder="Enter description / body text...",
                required=True,
                max_length=4000,
            ),
            disnake.ui.TextInput(
                label="Color (Hex or Name)",
                custom_id="embed_color",
                style=disnake.TextInputStyle.short,
                placeholder="#00D1FF, blurple, red, green, gold...",
                required=False,
                max_length=32,
            ),
            disnake.ui.TextInput(
                label="Image URL",
                custom_id="embed_image_url",
                style=disnake.TextInputStyle.short,
                placeholder="https://example.com/image.png (optional)...",
                required=False,
                max_length=1024,
            ),
            disnake.ui.TextInput(
                label="Footer Text",
                custom_id="embed_footer",
                style=disnake.TextInputStyle.short,
                placeholder="Footer text (optional)...",
                required=False,
                max_length=2048,
            ),
        ]
        super().__init__(
            title="Create Custom Embed",
            custom_id=f"embed_builder_modal:{target_channel_id}",
            components=components,
        )

    async def callback(self, inter: disnake.ModalInteraction, /) -> None:
        await handle_embed_modal_submission(inter, self.target_channel_id)

    async def on_error(self, error: Exception, interaction: disnake.ModalInteraction) -> None:
        log.error(f"[EmbedBuilderModal] Modal submission error: {error}", exc_info=error)
        tb_str = "".join(traceback.format_exception(type(error), error, error.__traceback__)) if error and getattr(error, "__traceback__", None) else traceback.format_exc()
        ctx = {
            "Modal": "EmbedBuilderModal",
            "Target Channel ID": str(self.target_channel_id),
            "User": f"{interaction.author.name} (ID: {interaction.author.id})",
        }
        await send_error_alert_async(
            origin="Bot Embed Builder Modal",
            error=error,
            traceback_str=tb_str,
            context_info=ctx,
        )
        await send_interaction_error(
            interaction,
            title="Embed Builder Fault",
            description="An unexpected error occurred while dispatching the custom embed.",
            error=error,
            ephemeral=True,
        )

async def handle_embed_modal_submission(inter: disnake.ModalInteraction, target_channel_id: int):
    if _check_and_mark_interaction(inter.id) or inter.response.is_done():
        return

    if not is_inter_admin(inter, "embeds", "embed"):
        await inter.response.send_message("Only administrators can execute this command.", ephemeral=True)
        return

    await inter.response.defer(ephemeral=True)

    guild = inter.guild
    target_channel = None
    if guild:
        target_channel = guild.get_channel(target_channel_id)
        if not target_channel:
            try:
                target_channel = await guild.fetch_channel(target_channel_id)
            except Exception:
                target_channel = None

    if not target_channel or not hasattr(target_channel, "send") or not isinstance(target_channel, (disnake.TextChannel, disnake.Thread, disnake.VoiceChannel)):
        await inter.followup.send("Could not access target channel to send embed.", ephemeral=True)
        return

    title = inter.text_values.get("embed_title", "").strip() or None
    description = inter.text_values.get("embed_description", "").strip()
    color_str = inter.text_values.get("embed_color", "").strip() or None
    image_url = inter.text_values.get("embed_image_url", "").strip() or None
    footer = inter.text_values.get("embed_footer", "").strip() or None

    try:
        embed = build_custom_embed(
            title=title,
            description=description,
            color=color_str,
            image_url=image_url,
            footer=footer,
            include_timestamp=True,
        )
        sent_msg = await target_channel.send(embed=embed)
        bot_features.add_embed_history({
            "message_id": str(sent_msg.id), "channel_id": str(target_channel.id),
            "channel_name": getattr(target_channel, "name", ""), "jump_url": sent_msg.jump_url,
            "content": "", "embed": embed.to_dict(), "sent_by": inter.author.display_name, "source": "discord",
        })
        log.info(
            f"[Embed Modal] Dispatched embed message {sent_msg.id} to #{getattr(target_channel, 'name', target_channel.id)} "
            f"by admin {inter.author.name} (ID: {inter.author.id})"
        )
        await inter.followup.send(
            f"Embed successfully dispatched to {target_channel.mention} (Message ID: `{sent_msg.id}`).",
            ephemeral=True,
        )
    except Exception as ex:
        log.error(f"[Embed Modal] Failed to send modal embed to channel {target_channel_id}: {ex}", exc_info=ex)
        await inter.followup.send(f"Failed to send embed: `{ex}`", ephemeral=True)

AUTOROLE_CONFIG_FILENAME = "autorole.json"

def get_autorole_config_path() -> str:
    bot_dir = os.path.dirname(os.path.abspath(__file__))
    server_data_dir = os.path.abspath(os.path.join(bot_dir, "..", "server", "data"))
    if os.path.isdir(server_data_dir):
        return os.path.join(server_data_dir, AUTOROLE_CONFIG_FILENAME)
    return os.path.join(bot_dir, AUTOROLE_CONFIG_FILENAME)

def load_autorole_config() -> dict[str, Any]:
    path = get_autorole_config_path()
    if not os.path.exists(path):
        return {"guilds": {}, "default_role_id": None, "default_role_name": None}
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, dict):
                return data
    except Exception as ex:
        log.warning(f"[Autorole] Error loading config from {path}: {ex}")
    return {"guilds": {}, "default_role_id": None, "default_role_name": None}

def save_autorole_config(config: dict[str, Any]) -> bool:
    path = get_autorole_config_path()
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(config, f, indent=4)
        return True
    except Exception as ex:
        log.error(f"[Autorole] Error saving config to {path}: {ex}")
        return False

def resolve_autorole_for_guild(guild: disnake.Guild) -> tuple[disnake.Role | None, str | None, bool]:
    config = load_autorole_config()
    guild_id_str = str(guild.id)
    guild_cfg = config.get("guilds", {}).get(guild_id_str, {})

    is_enabled = bool(guild_cfg.get("enabled", True))
    role_id = guild_cfg.get("role_id") or config.get("default_role_id") or os.getenv("DISCORD_AUTOROLE_ROLE_ID", "").strip() or None
    role_name = guild_cfg.get("role_name") or config.get("default_role_name") or os.getenv("DISCORD_AUTOROLE_ROLE_NAME", "").strip() or None

    role: disnake.Role | None = None
    source: str | None = None

    if role_id:
        try:
            role = guild.get_role(int(role_id))
            if role:
                source = f"Configured Role ID ({role_id})"
        except (ValueError, TypeError):
            pass

    if not role and role_name:
        role = disnake.utils.get(guild.roles, name=str(role_name))
        if role:
            source = f"Configured Role Name ('{role_name}')"

    if not role and not role_id and not role_name:
        for fallback_name in ("Member", "Members", "User", "Verified"):
            found = disnake.utils.get(guild.roles, name=fallback_name)
            if found:
                role = found
                source = f"Default Server Role ('{fallback_name}')"
                break

    return role, source, is_enabled

async def assign_autorole_to_member(member: disnake.Member) -> bool:
    if not member.guild:
        return False

    config = load_autorole_config()
    guild_cfg = config.get("guilds", {}).get(str(member.guild.id), {})
    include_bots = bool(guild_cfg.get("include_bots", False))

    if member.bot and not include_bots:
        log.info(f"[Autorole] Skipping bot member join: {member.name} (ID: {member.id}) in guild {member.guild.name}")
        return False

    target_role, source_desc, is_enabled = resolve_autorole_for_guild(member.guild)

    if not is_enabled:
        log.info(f"[Autorole] Autorole is currently disabled for guild {member.guild.name} ({member.guild.id})")
        return False

    if not target_role:
        log.info(f"[Autorole] No autorole configured or matched for guild {member.guild.name} ({member.guild.id})")
        return False

    if target_role in member.roles:
        log.debug(f"[Autorole] Member {member.name} ({member.id}) already possesses role '{target_role.name}'")
        return True

    me = member.guild.me
    if not me:
        try:
            me = await member.guild.fetch_member(member.guild.me.id if member.guild.me else member._state.self_id)  # pyright: ignore[reportArgumentType]
        except Exception:
            pass

    if me:
        if not me.guild_permissions.manage_roles:
            log.warning(f"[Autorole] Bot lacks 'Manage Roles' permission in guild {member.guild.name} ({member.guild.id})")
            await send_error_alert_async(
                origin="Bot Autorole (assign_autorole_to_member)",
                error=RuntimeError("Bot lacks Manage Roles permission"),
                context_info={
                    "Guild": f"{member.guild.name} ({member.guild.id})",
                    "Member": f"{member.name} ({member.id})",
                    "Target Role": f"{target_role.name} ({target_role.id})",
                    "Issue": "Manage Roles permission not granted to bot in Discord",
                },
            )
            return False

        if target_role >= me.top_role:
            log.warning(f"[Autorole] Target role '{target_role.name}' ({target_role.id}) is higher than or equal to bot's top role '{me.top_role.name}' ({me.top_role.id})")
            await send_error_alert_async(
                origin="Bot Autorole (assign_autorole_to_member)",
                error=RuntimeError("Role hierarchy conflict"),
                context_info={
                    "Guild": f"{member.guild.name} ({member.guild.id})",
                    "Member": f"{member.name} ({member.id})",
                    "Target Role": f"{target_role.name} ({target_role.id})",
                    "Bot Top Role": f"{me.top_role.name} ({me.top_role.id})",
                    "Issue": "Target role position must be below the bot role",
                },
            )
            return False

    try:
        await member.add_roles(target_role, reason="Autorole assignment on join")
        log.info(f"[Autorole] Assigned role '{target_role.name}' ({target_role.id}) to {member.name} ({member.id}) in {member.guild.name}")
        return True
    except disnake.Forbidden as fb:
        log.error(f"[Autorole] Forbidden: Failed to assign role '{target_role.name}' to {member.name}: {fb}")
        return False
    except Exception as ex:
        log.error(f"[Autorole] Unexpected error assigning role '{target_role.name}' to {member.name}: {ex}", exc_info=ex)
        await send_error_alert_async(
            origin="Bot Autorole (assign_autorole_to_member)",
            error=ex,
            context_info={
                "Guild": f"{member.guild.name} ({member.guild.id})",
                "Member": f"{member.name} ({member.id})",
                "Target Role": f"{target_role.name} ({target_role.id})",
            },
        )
        return False

def build_ticket_panel(
    ticket_id: int,
    ticket_type: str,
    current_status: str,
    admin_comment: str | None = None,
) -> tuple[disnake.Embed, disnake.ui.View]:
    is_bug = (ticket_type == "bug_report")
    status_clean = (current_status or ("open" if is_bug else "pending")).lower()

    panel_embed = disnake.Embed(
        title=f"Ticket Panel — {'Bug Report' if is_bug else 'Suggestion'} #{ticket_id}",
        description=(
            "**Admin Management Controls**\n"
            "- Use the dropdown menu below to change ticket state.\n"
            "- Click **Add Note** / **Edit Note** to attach an official administrator note.\n"
            "- Click **Open Discussions** to create a community thread and ping the author.\n"
            "- Click **Close & Delete Channel** to archive this ticket and delete its Discord channel (recreated with full history if a new message arrives)."
        ),
        color=disnake.Color.dark_theme() if hasattr(disnake.Color, "dark_theme") else disnake.Color.blurple(),
        timestamp=datetime.now(timezone.utc)
    )
    panel_embed.add_field(name="Current State", value=f"`{status_clean.upper()}`", inline=True)
    panel_embed.add_field(name="Ticket Type", value="Bug Report" if is_bug else "Feature Suggestion", inline=True)
    if admin_comment and admin_comment.strip():
        panel_embed.add_field(name="Admin Note", value=admin_comment.strip()[:1000], inline=False)
    panel_embed.set_footer(text=f"RBWR Utility • Admin Ticket Panel #{ticket_id}")

    has_note = bool(admin_comment and admin_comment.strip())
    view = TicketPanelView(ticket_id=ticket_id, ticket_type=ticket_type, current_status=status_clean, has_note=has_note)
    return panel_embed, view

def update_discussion_thread_status(
    ticket: dict[str, Any],
    new_status: str,
    changed_by: str | None = None,
    prev_status: str | None = None
) -> None:
    """
    Updates the embed in the discussion thread to reflect the new ticket status.
    Can be safely called from both the bot event loop and web server threads.
    """
    global disnake_bot, disnake_bot_loop
    if not disnake_bot or not disnake_bot.is_ready() or not disnake_bot_loop or not disnake_bot_loop.is_running():
        return

    thread_id_val = ticket.get("discussion_thread_id")
    if not thread_id_val:
        return

    bot_ref = disnake_bot

    async def _update_async():
        try:
            tid = int(thread_id_val)
            ch = bot_ref.get_channel(tid)
            if not ch or not isinstance(ch, disnake.Thread):
                try:
                    ch = await bot_ref.fetch_channel(tid)
                except Exception as ex:
                    log.warning(f"[Discussion Status Update] Could not fetch thread {tid}: {ex}")
                    return

            if not ch or not isinstance(ch, disnake.Thread):
                return

            msg = None
            msg_id_val = ticket.get("discussion_message_id")
            if msg_id_val:
                try:
                    msg = await ch.fetch_message(int(msg_id_val))
                except Exception:
                    msg = None

            if not msg:
                try:
                    msg = await ch.fetch_message(tid)
                except Exception:
                    msg = None

            if not msg and hasattr(ch, "history"):
                try:
                    async for m in ch.history(oldest_first=True, limit=5):
                        if bot_ref.user and m.author.id == bot_ref.user.id and m.embeds:
                            msg = m
                            break
                except Exception:
                    msg = None

            if not msg or not msg.embeds:
                return

            old_embed = msg.embeds[0]
            new_embed = disnake.Embed.from_dict(old_embed.to_dict())

            status_upper = str(new_status).upper()
            found_field = False
            for idx, field in enumerate(new_embed.fields):
                if field.name and field.name.strip().lower() == "status":
                    new_embed.set_field_at(idx, name="Status", value=f"`{status_upper}`", inline=True)
                    found_field = True
                    break

            if not found_field:
                new_embed.add_field(name="Status", value=f"`{status_upper}`", inline=True)

            if status_upper in ("FIXED", "RESOLVED", "IMPLEMENTED", "ACCEPTED"):
                new_embed.color = disnake.Color.green()
            elif status_upper in ("PLANNED", "CONFIRMED"):
                new_embed.color = disnake.Color.teal()
            elif status_upper in ("INVESTIGATING", "CONSIDERING"):
                new_embed.color = disnake.Color.blue()
            elif status_upper in ("INVALID", "DECLINED", "CLOSED"):
                new_embed.color = disnake.Color.red()

            admin_comment = (ticket.get("admin_comment") or "").strip()
            comment_by = ticket.get("comment_by") or "Administrator"
            note_idx = None
            for idx, field in enumerate(new_embed.fields):
                if field.name and field.name.strip().lower() in ("admin note", "developer note", "note"):
                    note_idx = idx
                    break

            if admin_comment:
                note_val = f"**[{comment_by}]**:\n{admin_comment}"
                if note_idx is not None:
                    new_embed.set_field_at(note_idx, name="Admin Note", value=note_val[:1024], inline=False)
                else:
                    new_embed.add_field(name="Admin Note", value=note_val[:1024], inline=False)
            elif note_idx is not None:
                new_embed.remove_field(note_idx)

            await msg.edit(embed=new_embed)
            log.info(f"[Discussion Status Update] Updated discussion embed for ticket #{ticket.get('id')} to {status_upper}")

            if prev_status and str(prev_status).strip().lower() != str(new_status).strip().lower():
                actor_str = changed_by or "Administrator"
                try:
                    await ch.send(f"Ticket #{ticket.get('id')} status updated to **`{status_upper}`** by {actor_str}.")
                except Exception as ex_post:
                    log.warning(f"[Discussion Status Update] Failed to post status message to thread: {ex_post}")
        except Exception as e:
            log.warning(f"[Discussion Status Update] Failed to update discussion thread message: {e}")

    try:
        asyncio.run_coroutine_threadsafe(_update_async(), disnake_bot_loop)
    except Exception as ex:
        log.warning(f"[Discussion Status Update] Failed to dispatch update task: {ex}")

def update_ticket_channel_message(
    ticket: dict[str, Any],
    changed_by: str | None = None,
    prev_status: str | None = None
) -> None:
    """
    Updates the Discord ticket channel messages (overview embed and panel view)
    to reflect changes in ticket state or admin note, and sends a status update
    notification message in the ticket channel when the state changes.
    Can be safely invoked from web server worker threads or the bot event loop.
    """
    global disnake_bot, disnake_bot_loop
    if not disnake_bot or not disnake_bot.is_ready() or not disnake_bot_loop or not disnake_bot_loop.is_running():
        return

    ticket_id = ticket.get("id")
    if not ticket_id:
        return

    channel_id_val = ticket.get("discord_channel_id")
    bot_ref = disnake_bot

    async def _update_async():
        ch = None
        if channel_id_val:
            try:
                ch = bot_ref.get_channel(int(channel_id_val))
                if not ch:
                    ch = await bot_ref.fetch_channel(int(channel_id_val))
            except Exception as ex:
                log.warning(f"[Ticket Channel Update] Could not fetch channel {channel_id_val}: {ex}")

        if not ch:
            cat_id = int(TICKETS_CATEGORY_ID) if TICKETS_CATEGORY_ID.isdigit() else None
            for g in bot_ref.guilds:
                for c in g.text_channels:
                    if cat_id and c.category_id != cat_id:
                        continue
                    name_lower = c.name.lower()
                    if (
                        name_lower == f"ticket-{ticket_id}"
                        or name_lower.startswith(f"ticket-{ticket_id}-")
                        or name_lower == f"suggestion-{ticket_id}"
                        or name_lower.startswith(f"suggestion-{ticket_id}-")
                        or name_lower == f"bug-{ticket_id}"
                        or name_lower.startswith(f"bug-{ticket_id}-")
                    ):
                        ch = c
                        break
                if ch:
                    break

        if not ch or not isinstance(ch, disnake.TextChannel):
            log.warning(f"[Ticket Channel Update] Text channel for ticket #{ticket_id} not found.")
            return

        is_bug = (ticket.get("type") == "bug_report")
        current_status = str(ticket.get("status") or ("open" if is_bug else "pending")).lower()
        admin_comment = (ticket.get("admin_comment") or "").strip()
        comment_by = ticket.get("comment_by") or "Administrator"

        overview_msg = None
        panel_msg = None

        overview_msg_id = ticket.get("discord_message_id")
        if overview_msg_id:
            try:
                overview_msg = await ch.fetch_message(int(overview_msg_id))
            except Exception:
                overview_msg = None

        panel_msg_id = ticket.get("panel_message_id")
        if panel_msg_id:
            try:
                panel_msg = await ch.fetch_message(int(panel_msg_id))
            except Exception:
                panel_msg = None

        if not overview_msg or not panel_msg:
            try:
                async for m in ch.history(oldest_first=True, limit=20):
                    if bot_ref.user and m.author.id == bot_ref.user.id and m.embeds:
                        emb = m.embeds[0]
                        title = emb.title or ""
                        if not overview_msg and ("Bug Report #" in title or "Feature Suggestion #" in title or f"#{ticket_id}" in title) and "Ticket Panel" not in title:
                            overview_msg = m
                        elif not panel_msg and ("Ticket Panel" in title or f"Admin Ticket Panel #{ticket_id}" in (getattr(emb.footer, "text", "") or "")):
                            panel_msg = m
            except Exception as h_err:
                log.warning(f"[Ticket Channel Update] Error scanning history: {h_err}")

        new_disc_id = str(overview_msg.id) if overview_msg else None
        new_panel_id = str(panel_msg.id) if panel_msg else None
        if (new_disc_id and new_disc_id != ticket.get("discord_message_id")) or (new_panel_id and new_panel_id != ticket.get("panel_message_id")):
            if ticket_bridge.load_suggestions and ticket_bridge.save_suggestions:
                try:
                    data = ticket_bridge.load_suggestions()
                    for s in data.get("suggestions", []):
                        if s.get("id") == ticket_id:
                            if new_disc_id:
                                s["discord_message_id"] = new_disc_id
                            if new_panel_id:
                                s["panel_message_id"] = new_panel_id
                            break
                    ticket_bridge.save_suggestions(data)
                except Exception as save_err:
                    log.warning(f"[Ticket Channel Update] Error saving message IDs: {save_err}")

        if overview_msg and overview_msg.embeds:
            try:
                old_emb = overview_msg.embeds[0]
                new_emb = disnake.Embed.from_dict(old_emb.to_dict())

                status_upper = current_status.upper()
                found_status = False
                for idx, fld in enumerate(new_emb.fields):
                    if fld.name and fld.name.strip().lower() == "status":
                        new_emb.set_field_at(idx, name="Status", value=f"`{status_upper}`", inline=True)
                        found_status = True
                        break
                if not found_status:
                    new_emb.add_field(name="Status", value=f"`{status_upper}`", inline=True)

                note_field_idx = None
                admin_replies_idx = None
                for idx, fld in enumerate(new_emb.fields):
                    if fld.name and fld.name.strip().lower() in ("admin note", "developer note", "note"):
                        note_field_idx = idx
                    elif fld.name and fld.name.strip().lower() == "admin replies":
                        admin_replies_idx = idx

                if admin_comment:
                    note_val = f"**[{comment_by}]**:\n{admin_comment}"
                    if note_field_idx is not None:
                        new_emb.set_field_at(note_field_idx, name="Admin Note", value=note_val[:1024], inline=False)
                    else:
                        if admin_replies_idx is not None:
                            new_emb.insert_field_at(admin_replies_idx, name="Admin Note", value=note_val[:1024], inline=False)
                        else:
                            new_emb.add_field(name="Admin Note", value=note_val[:1024], inline=False)
                else:
                    if note_field_idx is not None:
                        new_emb.remove_field(note_field_idx)

                if status_upper in ("FIXED", "RESOLVED", "IMPLEMENTED", "ACCEPTED"):
                    new_emb.color = disnake.Color.green()
                elif status_upper in ("PLANNED", "CONFIRMED"):
                    new_emb.color = disnake.Color.teal()
                elif status_upper in ("INVESTIGATING", "CONSIDERING"):
                    new_emb.color = disnake.Color.blue()
                elif status_upper in ("INVALID", "DECLINED", "CLOSED"):
                    new_emb.color = disnake.Color.red()
                else:
                    new_emb.color = disnake.Color.red() if is_bug else disnake.Color.blurple()

                await overview_msg.edit(embed=new_emb)
                log.info(f"[Ticket Channel Update] Updated overview message for ticket #{ticket_id}")
            except Exception as e:
                log.warning(f"[Ticket Channel Update] Failed to update overview message: {e}")

        panel_embed, panel_view = build_ticket_panel(
            ticket_id=ticket_id,
            ticket_type=ticket.get("type", "suggestion"),
            current_status=current_status,
            admin_comment=admin_comment
        )

        if panel_msg:
            try:
                await panel_msg.edit(embed=panel_embed, view=panel_view)
                log.info(f"[Ticket Channel Update] Updated panel message for ticket #{ticket_id}")
            except Exception as e:
                log.warning(f"[Ticket Channel Update] Failed to update panel message: {e}")
        else:
            try:
                sent_panel = await ch.send(embed=panel_embed, view=panel_view)
                if ticket_bridge.load_suggestions and ticket_bridge.save_suggestions:
                    try:
                        d = ticket_bridge.load_suggestions()
                        for s in d.get("suggestions", []):
                            if s.get("id") == ticket_id:
                                s["panel_message_id"] = str(sent_panel.id)
                                break
                        ticket_bridge.save_suggestions(d)
                    except Exception:
                        pass
                log.info(f"[Ticket Channel Update] Created panel message for ticket #{ticket_id}")
            except Exception as e:
                log.warning(f"[Ticket Channel Update] Failed to send new panel message: {e}")

        if prev_status and str(prev_status).strip().lower() != current_status.strip().lower():
            actor_str = changed_by or "Administrator"
            status_color = disnake.Color.gold()
            status_upper = current_status.upper()
            if status_upper in ("FIXED", "RESOLVED", "IMPLEMENTED", "ACCEPTED"):
                status_color = disnake.Color.green()
            elif status_upper in ("PLANNED", "CONFIRMED"):
                status_color = disnake.Color.teal()
            elif status_upper in ("INVESTIGATING", "CONSIDERING"):
                status_color = disnake.Color.blue()
            elif status_upper in ("INVALID", "DECLINED", "CLOSED"):
                status_color = disnake.Color.red()

            status_embed = disnake.Embed(
                title=f"Ticket #{ticket_id} State Updated",
                description=f"Status was changed from `{str(prev_status).upper()}` to **`{status_upper}`** by {actor_str}.",
                color=status_color,
                timestamp=datetime.now(timezone.utc)
            )
            status_embed.set_footer(text=f"RBWR Utility • Ticket #{ticket_id}")
            try:
                await ch.send(
                    content=f"Ticket #{ticket_id} status updated to **`{status_upper}`** by {actor_str}.",
                    embed=status_embed
                )
                log.info(f"[Ticket Channel Update] Sent status update message in #{getattr(ch, 'name', ch.id)} for ticket #{ticket_id}")
            except Exception as send_err:
                log.warning(f"[Ticket Channel Update] Failed to send status message in #{getattr(ch, 'name', ch.id)}: {send_err}")

    try:
        asyncio.run_coroutine_threadsafe(_update_async(), disnake_bot_loop)
    except Exception as ex:
        log.warning(f"[Ticket Channel Update] Failed to dispatch update task: {ex}")

def notify_ticket_deleted(ticket: dict[str, Any], deleted_by: str = "Administrator") -> None:
    """
    Sends a message in the ticket's Discord admin channel (and discussion thread if active)
    indicating that the ticket has been deleted.
    """
    global disnake_bot, disnake_bot_loop
    if not disnake_bot or not disnake_bot.is_ready() or not disnake_bot_loop or not disnake_bot_loop.is_running():
        return

    ticket_id = ticket.get("id")
    channel_id_val = ticket.get("discord_channel_id")
    discussion_thread_id_val = ticket.get("discussion_thread_id")

    bot_ref = disnake_bot

    async def _notify_async():
        ch = None
        if channel_id_val:
            try:
                ch = bot_ref.get_channel(int(channel_id_val))
                if not ch:
                    ch = await bot_ref.fetch_channel(int(channel_id_val))
            except Exception as ex:
                log.warning(f"[Ticket Deletion Notification] Could not fetch channel {channel_id_val}: {ex}")

        if not ch and ticket_id:
            try:
                cat_id = int(TICKETS_CATEGORY_ID) if TICKETS_CATEGORY_ID.isdigit() else None
                for g in bot_ref.guilds:
                    for c in g.text_channels:
                        if cat_id and c.category_id != cat_id:
                            continue
                        name_lower = c.name.lower()
                        if (
                            name_lower == f"ticket-{ticket_id}"
                            or name_lower.startswith(f"ticket-{ticket_id}-")
                            or name_lower == f"suggestion-{ticket_id}"
                            or name_lower.startswith(f"suggestion-{ticket_id}-")
                            or name_lower == f"bug-{ticket_id}"
                            or name_lower.startswith(f"bug-{ticket_id}-")
                        ):
                            ch = c
                            break
                    if ch:
                        break
            except Exception as ex:
                log.warning(f"[Ticket Deletion Notification] Fallback channel lookup failed: {ex}")

        if ch and hasattr(ch, "send") and isinstance(ch, disnake.TextChannel):
            try:
                title_txt = ticket.get("title") or (ticket.get("suggestion") or ticket.get("description") or "")[:80] or "No Title"
                t_type = str(ticket.get("type", "suggestion")).replace("_", " ").title()

                embed = disnake.Embed(
                    title=f"Ticket #{ticket_id} Deleted",
                    description=f"This ticket has been permanently deleted from the website by **{deleted_by}**.",
                    color=disnake.Color.red(),
                    timestamp=datetime.now(timezone.utc)
                )
                embed.add_field(name="Title", value=title_txt[:250], inline=False)
                embed.add_field(name="Type", value=t_type, inline=True)
                embed.add_field(name="Author", value=ticket.get("name") or "Anonymous", inline=True)
                embed.add_field(name="Deleted By", value=deleted_by, inline=True)
                embed.set_footer(text=f"RBWR Utility • Ticket #{ticket_id} Deleted")

                await ch.send(content=f"**Ticket #{ticket_id} was deleted by {deleted_by}.**", embed=embed)
                log.info(f"[Ticket Deletion Notification] Successfully notified #{getattr(ch, 'name', ch.id)} of deletion of Ticket #{ticket_id}")
            except Exception as e:
                log.warning(f"[Ticket Deletion Notification] Failed to post deletion in ticket channel: {e}")

        if discussion_thread_id_val:
            try:
                dt_id = int(discussion_thread_id_val)
                dt_ch = bot_ref.get_channel(dt_id)
                if not dt_ch:
                    dt_ch = await bot_ref.fetch_channel(dt_id)
                if dt_ch and hasattr(dt_ch, "send") and isinstance(dt_ch, disnake.Thread):
                    await dt_ch.send(
                        content=f"**Notice:** The ticket for this discussion (#{ticket_id}) was deleted from the website by **{deleted_by}**."
                    )
            except Exception as e:
                log.warning(f"[Ticket Deletion Notification] Failed to notify discussion thread: {e}")

    try:
        asyncio.run_coroutine_threadsafe(_notify_async(), disnake_bot_loop)
    except Exception as ex:
        log.warning(f"[Ticket Deletion Notification] Failed to dispatch task: {ex}")

async def handle_ticket_close_channel(inter: disnake.MessageInteraction, ticket_id: int):
    if _check_and_mark_interaction(inter.id) or inter.response.is_done():
        return
    if not has_ticket_access(inter):
        await inter.response.send_message("Only administrators can close ticket channels.", ephemeral=True)
        return
    if not ticket_bridge.load_suggestions or not ticket_bridge.save_suggestions:
        await inter.response.send_message("Ticket bridge is not configured.", ephemeral=True)
        return

    await inter.response.send_message(
        f"Closing Ticket #{ticket_id} and deleting this channel. If a new reply arrives later, the channel will be recreated with full message history.",
        ephemeral=True,
    )
    ok, msg = await _close_ticket_channel_async(
        ticket_id=ticket_id,
        closed_by=f"{inter.author.display_name} (via Discord)",
        archive=True,
    )
    if not ok:
        try:
            await inter.followup.send(f"Could not close Ticket #{ticket_id}: {msg}", ephemeral=True)
        except Exception:
            pass


async def handle_ticket_edit_note_button(inter: disnake.MessageInteraction, ticket_id: int):
    sender_discord_id = str(inter.author.id)
    is_admin = has_ticket_access(inter)

    if not is_admin:
        await inter.response.send_message("Only website administrators can edit ticket notes.", ephemeral=True)
        return

    if not ticket_bridge.load_suggestions:
        await inter.response.send_message("Ticket bridge is not configured.", ephemeral=True)
        return

    data = ticket_bridge.load_suggestions()
    suggestions = data.get("suggestions", [])
    target = next((s for s in suggestions if s.get("id") == ticket_id), None)
    if not target:
        await inter.response.send_message(f"Ticket #{ticket_id} not found in database.", ephemeral=True)
        return

    current_note = target.get("admin_comment") or ""
    await inter.response.send_modal(TicketNoteModal(ticket_id=ticket_id, current_note=current_note))

async def handle_ticket_note_submission(inter: disnake.ModalInteraction, ticket_id: int):
    if _check_and_mark_interaction(inter.id) or inter.response.is_done():
        return

    sender_discord_id = str(inter.author.id)
    is_admin = has_ticket_access(inter)

    if not is_admin:
        await inter.response.send_message("Only website administrators can edit ticket notes.", ephemeral=True)
        return

    note_text = inter.text_values.get("ticket_note_text", "").strip()

    if not ticket_bridge.load_suggestions or not ticket_bridge.save_suggestions:
        await inter.response.send_message("Ticket bridge is not configured.", ephemeral=True)
        return

    data = ticket_bridge.load_suggestions()
    suggestions = data.get("suggestions", [])
    target = next((s for s in suggestions if s.get("id") == ticket_id), None)
    if not target:
        await inter.response.send_message(f"Ticket #{ticket_id} not found in database.", ephemeral=True)
        return

    prev_note = target.get("admin_comment") or ""
    author_name = inter.author.display_name

    target["admin_comment"] = note_text
    target["comment_by"] = author_name
    target["comment_timestamp"] = datetime.now(timezone.utc).isoformat()

    ticket_bridge.save_suggestions(data)

    if ticket_bridge.broadcast_dashboard:
        ticket_bridge.broadcast_dashboard()

    if ticket_bridge.broadcast_ticket_update:
        ticket_bridge.broadcast_ticket_update(
            ticket_id,
            None,
            target.get("messages", []),
            target.get("discord_id"),
            target.get("anonymous")
        )

    if note_text:
        notify_ticket_author_dm(
            ticket=target,
            event_type="note",
            details={
                "comment_by": author_name,
                "comment": note_text
            }
        )

    update_ticket_channel_message(target)
    update_discussion_thread_status(target, target.get("status") or "open")

    action_word = "updated" if prev_note else "added"
    if not note_text:
        action_word = "cleared"

    await inter.response.send_message(
        f"Admin note for Ticket #{ticket_id} has been {action_word} by {inter.author.mention}."
    )

async def handle_ticket_status_select(inter: disnake.MessageInteraction, ticket_id: int):
    if _check_and_mark_interaction(inter.id) or inter.response.is_done():
        return

    sender_discord_id = str(inter.author.id)
    is_admin = has_ticket_access(inter)

    if not is_admin:
        await inter.response.send_message("Only website administrators can change ticket status.", ephemeral=True)
        return

    new_status = inter.values[0] if inter.values else None
    if not new_status:
        return

    if not ticket_bridge.load_suggestions or not ticket_bridge.save_suggestions:
        await inter.response.send_message("Ticket bridge is not configured.", ephemeral=True)
        return

    data = ticket_bridge.load_suggestions()
    suggestions = data.get("suggestions", [])
    target = next((s for s in suggestions if s.get("id") == ticket_id), None)
    if not target:
        await inter.response.send_message(f"Ticket #{ticket_id} not found in database.", ephemeral=True)
        return

    prev_status = str(target.get("status") or "pending").upper()
    target["status"] = new_status
    target["status_updated_at"] = datetime.now(timezone.utc).isoformat()
    ticket_bridge.save_suggestions(data)

    if ticket_bridge.broadcast_dashboard:
        ticket_bridge.broadcast_dashboard()

    if ticket_bridge.broadcast_ticket_update:
        try:
            ticket_bridge.broadcast_ticket_update(
                ticket_id,
                None,
                target.get("messages", []),
                target.get("discord_id"),
                target.get("anonymous"),
                is_hidden=bool(target.get("hidden")),
            )
        except TypeError:
            ticket_bridge.broadcast_ticket_update(
                ticket_id,
                None,
                target.get("messages", []),
                target.get("discord_id"),
                target.get("anonymous")
            )

    notify_ticket_author_dm(
        ticket=target,
        event_type="status",
        details={
            "changed_by": inter.author.display_name,
            "status": new_status,
            "resolved_version": target.get("resolved_version") or "",
        }
    )

    update_discussion_thread_status(
        ticket=target,
        new_status=new_status,
        changed_by=inter.author.mention,
        prev_status=prev_status
    )

    update_ticket_channel_message(
        ticket=target,
        changed_by=inter.author.mention,
        prev_status=prev_status
    )

    if not inter.response.is_done():
        await inter.response.send_message(
            f"Ticket #{ticket_id} status updated from `{prev_status}` to **`{new_status.upper()}`**.",
            ephemeral=True
        )

async def handle_ticket_open_discussions(inter: disnake.MessageInteraction, ticket_id: int):
    if _check_and_mark_interaction(inter.id) or inter.response.is_done():
        return

    sender_discord_id = str(inter.author.id)
    is_admin = has_ticket_access(inter)

    if not is_admin:
        await inter.response.send_message("Only administrators can open discussion threads.", ephemeral=True)
        return

    if not ticket_bridge.load_suggestions:
        await inter.response.send_message("Ticket bridge is not configured.", ephemeral=True)
        return

    data = ticket_bridge.load_suggestions()
    suggestions = data.get("suggestions", [])
    target = next((s for s in suggestions if s.get("id") == ticket_id), None)
    if not target:
        await inter.response.send_message(f"Ticket #{ticket_id} not found in database.", ephemeral=True)
        return

    existing_thread_id = target.get("discussion_thread_id")
    if existing_thread_id:
        await inter.response.send_message(
            f"A discussion thread has already been created for Ticket #{ticket_id}: <#{existing_thread_id}>",
            ephemeral=True
        )
        return

    await inter.response.defer(ephemeral=False)

    is_bug = (target.get("type") == "bug_report")
    target_channel_id = BUGS_DISCUSSION_CHANNEL_ID if is_bug else SUGGESTIONS_DISCUSSION_CHANNEL_ID

    bot_ref = inter.bot
    dest_ch = bot_ref.get_channel(target_channel_id)
    if not dest_ch:
        try:
            dest_ch = await bot_ref.fetch_channel(target_channel_id)
        except Exception as e:
            await inter.followup.send(f"Failed to access discussion channel <#{target_channel_id}>: `{e}`", ephemeral=True)
            return

    raw_title = target.get("title") or (target.get("suggestion") or target.get("description") or f"Ticket #{ticket_id}")[:60]
    thread_name = f"[{'Bug' if is_bug else 'Suggestion'} #{ticket_id}] {raw_title}"[:95]
    desc_content = target.get("suggestion") or target.get("description") or "No description provided."

    author_discord_id = target.get("discord_id")
    if author_discord_id and str(author_discord_id).isdigit():
        author_ping = f"<@{author_discord_id}>"
    else:
        author_ping = f"**{target.get('name', 'Anonymous')}**"

    embed = disnake.Embed(
        title=f"{'Bug Report' if is_bug else 'Feature Suggestion'} #{ticket_id}: {raw_title}",
        description=desc_content[:3500],
        color=disnake.Color.red() if is_bug else disnake.Color.blurple(),
        timestamp=datetime.now(timezone.utc)
    )
    embed.add_field(name="Author", value=author_ping, inline=True)
    embed.add_field(name="Type", value="Bug Report" if is_bug else "Feature Suggestion", inline=True)
    embed.add_field(name="Status", value=(target.get("status") or ("open" if is_bug else "pending")).upper(), inline=True)
    embed.set_footer(text=f"RBWR Community Discussion • Ticket #{ticket_id}")

    init_msg = f"{author_ping} — Discussion thread opened for Ticket #{ticket_id}!"

    created_thread = None
    starter_msg = None
    try:
        if isinstance(dest_ch, disnake.ForumChannel):
            forum_post = await dest_ch.create_thread(
                name=thread_name,
                content=init_msg,
                embed=embed,
                allowed_mentions=disnake.AllowedMentions(users=True)
            )
            created_thread = forum_post.thread
            starter_msg = getattr(forum_post, "message", None)
        elif isinstance(dest_ch, disnake.TextChannel):
            created_thread = await dest_ch.create_thread(
                name=thread_name,
                type=disnake.ChannelType.public_thread
            )
            starter_msg = await created_thread.send(
                content=init_msg,
                embed=embed,
                allowed_mentions=disnake.AllowedMentions(users=True)
            )
        elif isinstance(dest_ch, disnake.Thread):
            starter_msg = await dest_ch.send(
                content=init_msg,
                embed=embed,
                allowed_mentions=disnake.AllowedMentions(users=True)
            )
            created_thread = dest_ch
        elif hasattr(dest_ch, "create_thread"):
            created_thread = await dest_ch.create_thread(name=thread_name)
            starter_msg = await created_thread.send(
                content=init_msg,
                embed=embed,
                allowed_mentions=disnake.AllowedMentions(users=True)
            )
    except Exception as ex:
        log.error(f"[Discussion Thread] Error creating thread in {dest_ch}: {ex}", exc_info=True)
        await inter.followup.send(f"Failed to create thread in {dest_ch.mention}: `{ex}`", ephemeral=True)
        return

    if created_thread:
        target["discussion_thread_id"] = str(created_thread.id)
        target["discussion_channel_id"] = str(target_channel_id)
        if starter_msg:
            target["discussion_message_id"] = str(starter_msg.id)
        if ticket_bridge.save_suggestions:
            ticket_bridge.save_suggestions(data)
        if ticket_bridge.broadcast_dashboard:
            ticket_bridge.broadcast_dashboard()

        await inter.followup.send(
            f"Discussion thread created for **Ticket #{ticket_id}** in {dest_ch.mention}: {created_thread.mention}!"
        )
    else:
        await inter.followup.send(
            f"Unable to create discussion thread in {dest_ch.mention}.",
            ephemeral=True
        )

ROBLOX_PLACE_ID = "11765852158"

def get_server_points_rate(server: dict[str, Any]) -> float | None:
    if not isinstance(server, dict):
        return None
    if "points_rate" in server and server["points_rate"] is not None:
        try:
            return float(server["points_rate"])
        except (ValueError, TypeError):
            pass
    st = server.get("state")
    if isinstance(st, dict):
        misc = st.get("Misc")
        if isinstance(misc, dict) and "Total points/second" in misc:
            val = misc.get("Total points/second")
            if val is not None:
                try:
                    return float(val)
                except (ValueError, TypeError):
                    pass
    return None

def get_server_top_score(server: dict[str, Any]) -> float:
    if not isinstance(server, dict):
        return 0.0
    for key in ("top_score", "topScore", "score", "TopScore"):
        val = server.get(key)
        if val is not None:
            try:
                return float(val)
            except (ValueError, TypeError):
                pass
    st = server.get("state")
    if isinstance(st, dict):
        for key in ("top_score", "topScore", "score"):
            val = st.get(key)
            if val is not None:
                try:
                    return float(st[key])
                except (ValueError, TypeError):
                    pass
    if calculate_server_top_score and "snapshots" in server and isinstance(server["snapshots"], dict):
        try:
            return float(calculate_server_top_score(server["snapshots"]))
        except Exception:
            pass
    pts = get_server_points_rate(server)
    if pts is not None and pts > 0.0:
        return round(min(100.0, (pts / 2.9) * 100.0), 1)
    return 0.0

def format_top_score(val: float | int | None) -> str:
    if val is None:
        return "0"
    try:
        s = f"{float(val):.1f}"
        return s[:-2] if s.endswith(".0") else s
    except (ValueError, TypeError):
        return "0"

def get_unit_state(server: dict[str, Any], unit: int) -> dict[str, Any]:
    if not isinstance(server, dict):
        return {}
    st = server.get("state")
    if isinstance(st, dict):
        u = st.get(f"Unit{unit}")
        if isinstance(u, dict):
            return u
    return {}

def get_unit_aprm(u_state: dict[str, Any]) -> float:
    aprm = u_state.get("APRM")
    if aprm is not None:
        try:
            return float(aprm)
        except (ValueError, TypeError):
            pass
    return 0.0

def is_unit_running(u_state: dict[str, Any]) -> bool:
    return get_unit_aprm(u_state) > 5.0

def get_unit_status_badge(u_state: dict[str, Any]) -> str:
    aprm = get_unit_aprm(u_state)
    if aprm > 5.0:
        return f"Running ({aprm:.1f}% APRM)"
    return f"Offline ({aprm:.1f}% APRM)"

def get_unit_output_mw(u_dict: dict[str, Any] | None) -> float:
    if not isinstance(u_dict, dict):
        return 0.0
    for k in ("Output (MW)", "PradDoSieci", "Output", "Power", "megawatts", "output_mw"):
        val = u_dict.get(k)
        if val is not None:
            try:
                return float(val)
            except (ValueError, TypeError):
                continue
    return 0.0

def get_unit_demand(u_state: dict[str, Any] | None, s_state: dict[str, Any] | None = None, unit: int = 1) -> float | None:
    if isinstance(u_state, dict):
        for k in ("Demand", "Demand (MW)", "TargetDemand", "demand_mw"):
            v = u_state.get(k)
            if v is not None:
                try:
                    val = float(v)
                    if val > 0:
                        return val
                except (ValueError, TypeError):
                    pass
    if isinstance(s_state, dict):
        for k in (f"DemandU{unit}", f"NextDemandU{unit}", f"Demand{unit}", f"TargetDemand{unit}"):
            v = s_state.get(k)
            if v is not None:
                try:
                    val = float(v)
                    if val > 0:
                        return val
                except (ValueError, TypeError):
                    pass
    return None

def make_roblox_join_url(job_id: str) -> str:
    return f"https://www.roblox.com/games/start?placeId={ROBLOX_PLACE_ID}&gameInstanceId={job_id}"

def make_disabled_join_button(label: str = "Join in Roblox", row: Optional[int] = None, custom_id: str = "rbwr_join_disabled") -> disnake.ui.Button:
    kwargs: dict[str, Any] = {
        "label": label,
        "style": disnake.ButtonStyle.secondary,
        "disabled": True,
        "custom_id": custom_id,
    }
    if row is not None:
        kwargs["row"] = row
    return disnake.ui.Button(**kwargs)

def make_web_server_url(job_id: str) -> str:
    return f"{DEFAULT_SERVER_BASE_URL}/servers/{job_id}"

class ServerBrowserView(disnake.ui.View):
    PAGE_SIZE = 5

    def __init__(
        self,
        client: RBWRClient,
        author_id: int,
        all_servers: list[dict[str, Any]],
        query: str = "",
        sort_by: str = "points",
        filter_status: str = "all",
    ):
        super().__init__(timeout=300)
        self.client = client
        self.author_id = author_id
        self.raw_servers = all_servers
        self.query = (query or "").strip().lower()
        self.sort_by = sort_by
        self.filter_status = filter_status
        self.page = 0
        self.selected_server_job_id: str | None = None

        self.filtered_servers: list[dict[str, Any]] = []
        self._apply_filtering_and_sorting()
        self.rebuild_components()

    def _apply_filtering_and_sorting(self):
        max_public_score = 0.0
        best_server_tuple = None
        if self.filter_status in ("top_server", "top_servers", "top"):
            for s in self.raw_servers:
                if not is_server_public(s):
                    continue
                sc = get_server_top_score(s)
                if sc > max_public_score:
                    max_public_score = sc
                u1 = get_unit_state(s, 1)
                u2 = get_unit_state(s, 2)
                p = get_server_points_rate(s) or 0.0
                run_c = int(is_unit_running(u1)) + int(is_unit_running(u2))
                cand_tuple = (sc, p, run_c)
                if best_server_tuple is None or cand_tuple > best_server_tuple:
                    best_server_tuple = cand_tuple

        matched = []
        for s in self.raw_servers:
            if not is_server_public(s):
                continue

            jid = str(s.get("jobId", ""))
            short = self.client.short_id(jid).lower()
            u1 = get_unit_state(s, 1)
            u2 = get_unit_state(s, 2)
            u1_running = is_unit_running(u1)
            u2_running = is_unit_running(u2)
            pts = get_server_points_rate(s)
            top_score = get_server_top_score(s)

            if self.query:
                q = self.query.replace("-", "")
                norm_jid = jid.lower().replace("-", "")
                norm_short = short.replace("-", "")
                if (q not in norm_jid) and (q not in norm_short):
                    continue

            if self.filter_status == "top_server":
                cand_tuple = (top_score, pts or 0.0, int(u1_running) + int(u2_running))
                if best_server_tuple and cand_tuple < best_server_tuple:
                    continue
            elif self.filter_status in ("top_servers", "top"):
                if max_public_score >= 70.0:
                    if top_score < 70.0:
                        continue
                elif max_public_score >= 50.0:
                    if top_score < 50.0:
                        continue
                elif max_public_score > 0.0:
                    if top_score < max_public_score * 0.8:
                        continue
                else:
                    if (not (u1_running or u2_running)) or (pts is None or pts <= 0):
                        continue
            elif self.filter_status == "running":
                if not (u1_running or u2_running):
                    continue
            elif self.filter_status == "both":
                if not (u1_running and u2_running):
                    continue
            elif self.filter_status == "points":
                if pts is None or pts <= 0:
                    continue

            matched.append(s)

        def sort_key_fn(s: dict[str, Any]):
            u1 = get_unit_state(s, 1)
            u2 = get_unit_state(s, 2)
            pts = get_server_points_rate(s)
            pts_val = pts if pts is not None else -1.0
            u1_aprm = get_unit_aprm(u1)
            u2_aprm = get_unit_aprm(u2)
            run_count = int(is_unit_running(u1)) + int(is_unit_running(u2))
            top_score = get_server_top_score(s)

            if self.sort_by in ("top_servers", "top", "top_score", "top_server"):
                return (top_score, pts_val, run_count, u1_aprm + u2_aprm)
            elif self.sort_by == "points":
                return (pts_val, top_score, run_count, u1_aprm + u2_aprm)
            elif self.sort_by == "active_reactors":
                return (run_count, top_score, u1_aprm + u2_aprm, pts_val)
            elif self.sort_by == "aprm_u1":
                return (u1_aprm, u2_aprm, top_score)
            elif self.sort_by == "aprm_u2":
                return (u2_aprm, u1_aprm, top_score)
            elif self.sort_by == "players":
                p_str = get_player_count(s)
                try:
                    p_num = int(p_str)
                except ValueError:
                    p_num = -1
                return (p_num, top_score, pts_val)
            elif self.sort_by == "id":
                return self.client.short_id(str(s.get("jobId", "")))
            return (top_score, pts_val)

        reverse = (self.sort_by != "id")
        matched.sort(key=sort_key_fn, reverse=reverse)
        self.filtered_servers = matched

        max_page = max(0, (len(self.filtered_servers) - 1) // self.PAGE_SIZE)
        if self.page > max_page:
            self.page = max_page

    def build_embed(self) -> disnake.Embed:
        if self.selected_server_job_id:
            selected = next((s for s in self.filtered_servers if str(s.get("jobId")) == self.selected_server_job_id), None)
            if not selected:
                selected = next((s for s in self.raw_servers if str(s.get("jobId")) == self.selected_server_job_id), None)
            if selected:
                return self._build_detail_embed(selected)

        total_matched = len(self.filtered_servers)
        total_pages = max(1, (total_matched + self.PAGE_SIZE - 1) // self.PAGE_SIZE)
        start_idx = self.page * self.PAGE_SIZE
        page_servers = self.filtered_servers[start_idx : start_idx + self.PAGE_SIZE]

        active_reactors = sum(
            int(is_unit_running(get_unit_state(s, 1))) + int(is_unit_running(get_unit_state(s, 2)))
            for s in self.filtered_servers
        )
        total_gen = sum(
            (get_server_points_rate(s) or 0.0)
            for s in self.filtered_servers
        )

        embed = disnake.Embed(
            title="RBWR Live Server Browser",
            color=disnake.Color.teal() if total_matched > 0 else disnake.Color.dark_grey(),
            timestamp=datetime.now(timezone.utc),
        )

        filter_names = {
            "all": "All Public",
            "top_servers": "Top Servers",
            "top_server": "Top Server",
            "top": "Top Servers",
            "running": "Running (≥ 1 Unit)",
            "both": "Dual Running",
            "points": "Points (> 0/s)",
        }
        sort_names = {
            "top_servers": "Top Servers",
            "top": "Top Servers",
            "top_server": "Top Server",
            "points": "Points / sec",
            "active_reactors": "Active Units",
            "aprm_u1": "U1 APRM",
            "aprm_u2": "U2 APRM",
            "players": "Players",
            "id": "Server ID",
        }

        desc_lines = [
            f"**Filter:** `{filter_names.get(self.filter_status, self.filter_status)}` | **Sort:** `{sort_names.get(self.sort_by, self.sort_by)}`"
        ]
        if self.query:
            desc_lines.append(f"**Search Query:** `{self.query}`")

        desc_lines.append(
            f"**Matching:** `{total_matched}` | **Active Units:** `{active_reactors}` | **Total Gen:** `{total_gen:.2f} pts/s`\n"
        )

        if not page_servers:
            desc_lines.append("*No public servers matched your search / filter criteria.*")
            desc_lines.append("Try adjusting your filter or search query above.")
        else:
            for s in page_servers:
                jid = str(s.get("jobId", "unknown"))
                short = self.client.short_id(jid)
                u1 = get_unit_state(s, 1)
                u2 = get_unit_state(s, 2)
                u1_badge = get_unit_status_badge(u1)
                u2_badge = get_unit_status_badge(u2)
                pts = get_server_points_rate(s)
                pts_str = f"{pts:.2f} pts/s" if pts is not None else "N/A"
                top_score = get_server_top_score(s)
                score_str = format_top_score(top_score) if top_score > 0 else "0"
                players = get_player_count(s)
                p_display = f"{players}/12" if players != "?" else "?"
                web_url = make_web_server_url(jid)
                join_url = make_roblox_join_url(jid)

                desc_lines.append(
                    f"**[`{short}`]({web_url})** | [`Join Game`]({join_url})\n"
                    f"`Job ID:` `{jid}`\n"
                    f"- **Score:** `{score_str}/100` | **Points:** `{pts_str}` | **Players:** `{p_display}`\n"
                    f"- **U1:** {u1_badge} | **U2:** {u2_badge}\n"
                )

        embed.description = "\n".join(desc_lines)
        embed.set_footer(
            text=f"Page {self.page + 1}/{total_pages} • Total Public: {len(self.raw_servers)} • User App Ready"
        )
        return embed

    def _build_detail_embed(self, server: dict[str, Any]) -> disnake.Embed:
        jid = str(server.get("jobId", "unknown"))
        short = self.client.short_id(jid)
        u1 = get_unit_state(server, 1)
        u2 = get_unit_state(server, 2)
        pts = get_server_points_rate(server)
        pts_str = f"{pts:.4f}".rstrip("0").rstrip(".") + " pts/s" if pts is not None else "N/A"
        top_score = get_server_top_score(server)
        score_str = f"{format_top_score(top_score)}/100" if top_score > 0 else "0/100"
        is_pub = is_server_public(server)
        vis_label = "Public" if is_pub else "Private"
        players = get_player_count(server)
        p_display = f"{players}/12" if (is_pub and players != "?") else ("Private" if not is_pub else "?")

        u1_running = is_unit_running(u1)
        u2_running = is_unit_running(u2)
        if u1_running and u2_running:
            color = disnake.Color.green()
        elif u1_running or u2_running:
            color = disnake.Color.gold()
        else:
            color = disnake.Color.dark_theme() if hasattr(disnake.Color, "dark_theme") else disnake.Color.greyple()

        embed = disnake.Embed(
            title=f"RBWR Server Metrics — {short}",
            description=(
                f"**Job ID:** `{jid}`\n"
                f"**Top Score:** `{score_str}`\n"
                f"**Points Generation:** `{pts_str}`\n"
                f"**Active Players:** `{p_display}`\n"
                f"**Visibility:** `{vis_label}`"
            ),
            color=color,
            timestamp=datetime.now(timezone.utc),
        )

        def unit_field(u_num: int, u_data: dict[str, Any]) -> str:
            dem_key = "DemandU1" if u_num == 1 else "DemandU2"
            dem_val = u_data.get(dem_key)
            dem_text = f"**Demand:** `{fmt(dem_val)} MW`\n" if dem_val is not None else ""
            return (
                f"{dem_text}"
                f"**APRM:** `{fmt(u_data.get('APRM'))}%`\n"
                f"**RTP:** `{fmt(u_data.get('RTP'))}%`\n"
                f"**Reactor Temp:** `{fmt(u_data.get('Reactor Temp'))} °C`\n"
                f"**Output:** `{fmt(u_data.get('Output (MW)'))} MW`\n"
                f"**Points / sec:** `{fmt(u_data.get('PointsPerSecond'))}`\n"
                f"**Xenon:** `{fmt(u_data.get('Xenon'))}`\n"
            )

        embed.add_field(name=f"Unit 1 ({get_unit_status_badge(u1)})", value=unit_field(1, u1), inline=True)
        embed.add_field(name=f"Unit 2 ({get_unit_status_badge(u2)})", value=unit_field(2, u2), inline=True)

        st = server.get("state") if isinstance(server, dict) else None
        misc = st.get("Misc") if isinstance(st, dict) else None
        if isinstance(misc, dict) and misc:
            misc_lines = []
            for k in ("Outside Temperature", "EDG Diesel Storage", "FSS Smoke Detected", "Evacuation Cooldown"):
                if k in misc:
                    misc_lines.append(f"**{k}:** `{misc[k]}`")
            if misc_lines:
                embed.add_field(name="Environmental / Facility", value="\n".join(misc_lines), inline=False)

        footer_vis = f" • {vis_label}" if not is_pub else ""
        embed.set_footer(text=f"RBWR Utility • Server ID: {short}{footer_vis}")
        return embed

    def rebuild_components(self):
        self.clear_items()

        if self.selected_server_job_id:
            jid = self.selected_server_job_id
            selected_server = next((s for s in self.raw_servers if str(s.get("jobId", "")) == jid), None)
            is_pub = is_server_public(selected_server) if selected_server else True
            if is_pub:
                self.add_item(make_disabled_join_button(
                    label="Join in Roblox",
                    row=0,
                    custom_id=f"rbwr_join_disabled_browser_{jid[:16]}",
                ))
            self.add_item(disnake.ui.Button(
                label="Open Web View",
                url=make_web_server_url(jid),
                row=0,
            ))
            back_btn = disnake.ui.Button(
                label="Back to Server List",
                style=disnake.ButtonStyle.secondary,
                row=0,
            )
            back_btn.callback = self.on_back_to_list
            self.add_item(back_btn)
            return

        filter_options = [
            disnake.SelectOption(label="All Public Servers", value="all", description="Show all online public servers", default=(self.filter_status == "all")),
            disnake.SelectOption(label="Top Servers", value="top_servers", description="Highest scoring operational servers", default=(self.filter_status in ("top", "top_servers"))),
            disnake.SelectOption(label="Top Server", value="top_server", description="Show only the single #1 ranked server", default=(self.filter_status == "top_server")),
            disnake.SelectOption(label="Running Reactors", value="running", description="At least 1 unit running (>5% APRM)", default=(self.filter_status == "running")),
            disnake.SelectOption(label="Dual Running Reactors", value="both", description="Both units actively running", default=(self.filter_status == "both")),
            disnake.SelectOption(label="Earning Points", value="points", description="Points rate > 0 pts/sec", default=(self.filter_status == "points")),
        ]
        filter_select = disnake.ui.StringSelect(
            custom_id="browser_filter_select",
            placeholder="Filter servers...",
            options=filter_options,
            row=0,
        )
        filter_select.callback = self.on_filter_change
        self.add_item(filter_select)

        sort_options = [
            disnake.SelectOption(label="Top Servers", value="top_servers", description="Sort by Top Score and points rate", default=(self.sort_by in ("top", "top_servers"))),
            disnake.SelectOption(label="Highest Points / sec", value="points", description="Sort by highest points generation rate", default=(self.sort_by == "points")),
            disnake.SelectOption(label="Most Running Reactors", value="active_reactors", description="Dual running > single running > offline", default=(self.sort_by == "active_reactors")),
            disnake.SelectOption(label="Highest Unit 1 APRM", value="aprm_u1", description="Sort by Unit 1 core power", default=(self.sort_by == "aprm_u1")),
            disnake.SelectOption(label="Highest Unit 2 APRM", value="aprm_u2", description="Sort by Unit 2 core power", default=(self.sort_by == "aprm_u2")),
            disnake.SelectOption(label="Most Players", value="players", description="Sort by player population", default=(self.sort_by == "players")),
            disnake.SelectOption(label="Server ID (A-Z)", value="id", description="Alphabetical sort by short ID", default=(self.sort_by == "id")),
        ]
        sort_select = disnake.ui.StringSelect(
            custom_id="browser_sort_select",
            placeholder="Sort by...",
            options=sort_options,
            row=1,
        )
        sort_select.callback = self.on_sort_change
        self.add_item(sort_select)

        start_idx = self.page * self.PAGE_SIZE
        page_servers = self.filtered_servers[start_idx : start_idx + self.PAGE_SIZE]
        if page_servers:
            inspect_options = []
            for s in page_servers:
                jid = str(s.get("jobId", ""))
                short = self.client.short_id(jid)
                u1 = get_unit_state(s, 1)
                u2 = get_unit_state(s, 2)
                pts = get_server_points_rate(s)
                pts_str = f"{pts:.2f} pts/s" if pts is not None else "N/A"
                top_score = get_server_top_score(s)
                score_badge = f"Score: {format_top_score(top_score)}" if top_score > 0 else "Score: 0"
                label = f"{short} | {pts_str}"
                desc = f"{score_badge} | U1: {get_unit_aprm(u1):.0f}% | U2: {get_unit_aprm(u2):.0f}%"
                inspect_options.append(disnake.SelectOption(
                    label=label[:100],
                    value=jid,
                    description=desc[:100],
                ))
            inspect_select = disnake.ui.StringSelect(
                custom_id="browser_inspect_select",
                placeholder="Select a server to inspect full operational stats...",
                options=inspect_options,
                row=2,
            )
            inspect_select.callback = self.on_inspect_select
            self.add_item(inspect_select)

        total_matched = len(self.filtered_servers)
        total_pages = max(1, (total_matched + self.PAGE_SIZE - 1) // self.PAGE_SIZE)

        prev_btn = disnake.ui.Button(
            label="[<] Prev",
            style=disnake.ButtonStyle.primary,
            disabled=(self.page <= 0),
            row=3,
        )
        prev_btn.callback = self.on_prev
        self.add_item(prev_btn)

        page_indicator = disnake.ui.Button(
            label=f"Page {self.page + 1} / {total_pages}",
            style=disnake.ButtonStyle.secondary,
            disabled=True,
            row=3,
        )
        self.add_item(page_indicator)

        next_btn = disnake.ui.Button(
            label="Next [>]",
            style=disnake.ButtonStyle.primary,
            disabled=(self.page >= total_pages - 1),
            row=3,
        )
        next_btn.callback = self.on_next
        self.add_item(next_btn)

        refresh_btn = disnake.ui.Button(
            label="Refresh",
            style=disnake.ButtonStyle.success,
            row=3,
        )
        refresh_btn.callback = self.on_refresh
        self.add_item(refresh_btn)

    async def interaction_check(self, interaction: disnake.MessageInteraction) -> bool:
        if self.author_id and interaction.author.id != self.author_id:
            await interaction.response.send_message(
                "This server browser belongs to another session. Use `/servers` to open your own interactive browser!",
                ephemeral=True
            )
            return False
        return True

    async def on_prev(self, inter: disnake.MessageInteraction):
        if self.page > 0:
            self.page -= 1
        self.rebuild_components()
        await inter.response.edit_message(embed=self.build_embed(), view=self)

    async def on_next(self, inter: disnake.MessageInteraction):
        total_pages = max(1, (len(self.filtered_servers) + self.PAGE_SIZE - 1) // self.PAGE_SIZE)
        if self.page < total_pages - 1:
            self.page += 1
        self.rebuild_components()
        await inter.response.edit_message(embed=self.build_embed(), view=self)

    async def on_filter_change(self, inter: disnake.MessageInteraction):
        self.filter_status = inter.values[0]  # pyright: ignore[reportOptionalSubscript]
        self.page = 0
        self.selected_server_job_id = None
        self._apply_filtering_and_sorting()
        self.rebuild_components()
        await inter.response.edit_message(embed=self.build_embed(), view=self)

    async def on_sort_change(self, inter: disnake.MessageInteraction):
        self.sort_by = inter.values[0]  # pyright: ignore[reportOptionalSubscript]
        self.page = 0
        self.selected_server_job_id = None
        self._apply_filtering_and_sorting()
        self.rebuild_components()
        await inter.response.edit_message(embed=self.build_embed(), view=self)

    async def on_inspect_select(self, inter: disnake.MessageInteraction):
        self.selected_server_job_id = inter.values[0]  # pyright: ignore[reportOptionalSubscript]
        self.rebuild_components()
        await inter.response.edit_message(embed=self.build_embed(), view=self)

    async def on_back_to_list(self, inter: disnake.MessageInteraction):
        self.selected_server_job_id = None
        self.rebuild_components()
        await inter.response.edit_message(embed=self.build_embed(), view=self)

    async def on_refresh(self, inter: disnake.MessageInteraction):
        await inter.response.defer()
        try:
            payload = await self.client.fetch(public_only=True)
            self.raw_servers = payload.get("data", {}).get("servers", [])
        except Exception:
            pass
        self._apply_filtering_and_sorting()
        self.rebuild_components()
        await inter.edit_original_response(embed=self.build_embed(), view=self)

    async def on_error(self, error: Exception, item: disnake.ui.Item, interaction: disnake.MessageInteraction) -> None:
        log.error(f"[ServerBrowserView] Interaction error on item {getattr(item, 'custom_id', item)}: {error}", exc_info=error)
        tb_str = "".join(traceback.format_exception(type(error), error, error.__traceback__)) if error and getattr(error, "__traceback__", None) else traceback.format_exc()
        ctx = {
            "View": "ServerBrowserView",
            "Component": str(getattr(item, "custom_id", item)),
            "User": f"{interaction.author.name} (ID: {interaction.author.id})",
            "Channel": f"#{getattr(interaction.channel, 'name', 'unknown')} (ID: {interaction.channel_id})",
        }
        await send_error_alert_async(
            origin="Bot Server Browser View",
            error=error,
            traceback_str=tb_str,
            context_info=ctx,
        )
        await send_interaction_error(
            interaction,
            title="Server Browser Fault",
            description="An error occurred while interacting with the server browser view.",
            error=error,
            ephemeral=True,
        )

def create_bot_instance(data_supplier: Callable[[bool], dict[str, Any]] | None = None) -> commands.InteractionBot:
    global disnake_bot
    intents = disnake.Intents.default()
    intents.message_content = True
    intents.guilds = True
    intents.members = True

    new_bot = commands.InteractionBot(
        intents=intents,
        test_guilds=None,
        default_install_types=disnake.ApplicationInstallTypes.all(),
        default_contexts=disnake.InteractionContextTypes.all(),
    )
    new_bot.rbwr = RBWRClient(data_supplier=data_supplier)  # pyright: ignore[reportAttributeAccessIssue]

    register_bot_events_and_commands(new_bot)
    disnake_bot = new_bot
    return new_bot

def fmt(value: Any) -> str:
    if value is None:
        return "N/A"
    if isinstance(value, float):
        return f"{value:.4f}".rstrip("0").rstrip(".")
    return str(value)

def get_player_count(server: dict[str, Any]) -> str:
    if not is_server_public(server):
        return "?"
    for key in ("playerCount", "PlayerCount", "players", "Players", "player_count"):
        if key in server and server[key] is not None:
            return str(server[key])
    return "?"

def state_for(server: dict[str, Any], unit: int) -> dict[str, Any]:
    if not isinstance(server, dict):
        return {}
    st_root = server.get("state")
    st = st_root.get(f"Unit{unit}") if isinstance(st_root, dict) else None
    st = st if isinstance(st, dict) else {}
    if st.get("Output (MW)") is None:
        p_val = st.get("PradDoSieci")
        if p_val is None:
            p_val = st.get("Output") or st.get("Power") or st.get("megawatts")
        if p_val is not None:
            st["Output (MW)"] = p_val
    return st

def add_info(embed: disnake.Embed, server: dict[str, Any], unit: int, info: str):
    st = state_for(server, unit)

    if info == "all":
        dem_key = "DemandU1" if unit == 1 else "DemandU2"
        lines = [
            f"**APRM:** {fmt(st.get('APRM'))}",
            f"**RTP:** {fmt(st.get('RTP'))}",
            f"**Xenon:** {fmt(st.get('Xenon'))}",
            f"**Reactor Temp:** {fmt(st.get('Reactor Temp'))}",
            f"**Output:** {fmt(st.get('Output (MW)'))} MW",
            f"**Demand:** {fmt(st.get(dem_key))}",
            f"**Points/s:** {fmt(st.get('PointsPerSecond'))}",
        ]
        embed.add_field(name=f"Unit {unit}", value="\n".join(lines), inline=True)
        return

    if info == "demand":
        key = "DemandU1" if unit == 1 else "DemandU2"
        label, value = "Demand", st.get(key)
    else:
        key = INFO_ALIASES.get(info, info)
        label, value = key, st.get(key)

    embed.add_field(name=f"U{unit} — {label}", value=fmt(value), inline=True)

SORT_CHOICES = [
    disnake.OptionChoice(name="Top Servers (Top Score)", value="top_servers"),
    disnake.OptionChoice(name="Highest Points / sec", value="points"),
    disnake.OptionChoice(name="Most Running Reactors", value="active_reactors"),
    disnake.OptionChoice(name="Highest Unit 1 APRM", value="aprm_u1"),
    disnake.OptionChoice(name="Highest Unit 2 APRM", value="aprm_u2"),
    disnake.OptionChoice(name="Most Players", value="players"),
    disnake.OptionChoice(name="Server ID (A-Z)", value="id"),
]

FILTER_CHOICES = [
    disnake.OptionChoice(name="All Public Servers", value="all"),
    disnake.OptionChoice(name="Top Servers (High Score & Performance)", value="top_servers"),
    disnake.OptionChoice(name="Top Server (#1 Ranked Server)", value="top_server"),
    disnake.OptionChoice(name="Running Reactors (≥ 1 Unit)", value="running"),
    disnake.OptionChoice(name="Dual Running Reactors (Both Units)", value="both"),
    disnake.OptionChoice(name="Earning Points (> 0 pts/s)", value="points"),
]

def register_bot_events_and_commands(b: commands.InteractionBot):
    # moderation, automod, DMs, welcome/goodbye, FAQ and custom commands managed in the admin panel
    bot_features.register(
        b,
        guild_id=GUILD_ID,
        autorole_load=load_autorole_config,
        autorole_save=save_autorole_config,
        autorole_resolve=resolve_autorole_for_guild,
    )
    import bot_community  # pyright: ignore[reportMissingImports]
    bot_community.configure(load_tickets=lambda: ticket_bridge.load_suggestions() if ticket_bridge.load_suggestions else {})

    @b.event
    async def on_ready():
        global disnake_bot, disnake_bot_loop
        disnake_bot = b
        try:
            disnake_bot_loop = asyncio.get_running_loop()
        except RuntimeError:
            pass
        log.info(f"[Disnake Bot] Connected and active as {b.user} (ID: {b.user.id if b.user else 'N/A'})")

    @b.event
    async def on_slash_command_error(inter: disnake.ApplicationCommandInteraction, error: Exception):
        log.error(f"[Disnake Bot] Slash command error in /{getattr(inter.data, 'name', 'unknown')}: {error}", exc_info=error)
        orig_err = getattr(error, "original", error)
        tb_str = "".join(traceback.format_exception(type(orig_err), orig_err, orig_err.__traceback__)) if orig_err and getattr(orig_err, "__traceback__", None) else traceback.format_exc()

        cmd_name = getattr(inter.data, "name", "unknown") if hasattr(inter, "data") else "unknown"
        ctx = {
            "Command": f"/{cmd_name}",
            "User": f"{inter.author.name} (ID: {inter.author.id})",
            "Channel": f"#{getattr(inter.channel, 'name', 'unknown')} (ID: {inter.channel_id})",
            "Guild": f"{inter.guild.name} (ID: {inter.guild.id})" if inter.guild else "Direct Message",
        }
        if hasattr(inter, "filled_options") and inter.filled_options:
            ctx["Options"] = str(inter.filled_options)[:500]

        await send_error_alert_async(
            origin=f"Bot Slash Command (/{cmd_name})",
            error=orig_err,
            traceback_str=tb_str,
            context_info=ctx,
        )

        if isinstance(orig_err, commands.CommandOnCooldown):
            title = f"Rate Limit Active — /{cmd_name}"
            desc = f"Command cooldown active. Please wait **{round(orig_err.retry_after, 1)}s** before executing this command again."
            err_for_ui = None
        elif isinstance(orig_err, (commands.MissingPermissions, commands.CheckFailure)):
            title = f"Access Denied — /{cmd_name}"
            desc = "You lack the necessary permissions or prerequisites to execute this command."
            err_for_ui = None
        elif isinstance(orig_err, commands.BotMissingPermissions):
            title = f"Bot Permission Deficit — /{cmd_name}"
            missing = ", ".join(orig_err.missing_permissions) if hasattr(orig_err, "missing_permissions") else "Required permissions"
            desc = f"The bot lacks the following Discord permissions to execute this command: {missing}."
            err_for_ui = None
        elif isinstance(orig_err, commands.CommandNotFound):
            title = f"Command Not Found — /{cmd_name}"
            desc = "The requested application command could not be located in the active bot registry."
            err_for_ui = None
        else:
            title = f"Command Execution Fault — /{cmd_name}"
            desc = "An unexpected exception occurred while executing this command. An incident report has been dispatched to engineering."
            err_for_ui = orig_err

        await send_interaction_error(inter, title=title, description=desc, error=err_for_ui, ephemeral=True)

    @b.event
    async def on_user_command_error(inter: disnake.ApplicationCommandInteraction, error: Exception):
        log.error(f"[Disnake Bot] User command error: {error}", exc_info=error)
        orig_err = getattr(error, "original", error)
        tb_str = "".join(traceback.format_exception(type(orig_err), orig_err, orig_err.__traceback__)) if orig_err and getattr(orig_err, "__traceback__", None) else traceback.format_exc()
        cmd_name = getattr(inter.data, "name", "unknown") if hasattr(inter, "data") else "unknown"
        ctx = {
            "Command": f"User Command: {cmd_name}",
            "User": f"{inter.author.name} (ID: {inter.author.id})",
            "Channel": f"#{getattr(inter.channel, 'name', 'unknown')} (ID: {inter.channel_id})",
        }
        await send_error_alert_async(
            origin="Bot User Command",
            error=orig_err,
            traceback_str=tb_str,
            context_info=ctx,
        )
        await send_interaction_error(
            inter,
            title=f"User Context Command Fault — {cmd_name}",
            description="An unexpected error occurred while executing this user context action. An incident report has been logged.",
            error=orig_err,
            ephemeral=True,
        )

    @b.event
    async def on_message_command_error(inter: disnake.ApplicationCommandInteraction, error: Exception):
        log.error(f"[Disnake Bot] Message command error: {error}", exc_info=error)
        orig_err = getattr(error, "original", error)
        tb_str = "".join(traceback.format_exception(type(orig_err), orig_err, orig_err.__traceback__)) if orig_err and getattr(orig_err, "__traceback__", None) else traceback.format_exc()
        cmd_name = getattr(inter.data, "name", "unknown") if hasattr(inter, "data") else "unknown"
        ctx = {
            "Command": f"Message Command: {cmd_name}",
            "User": f"{inter.author.name} (ID: {inter.author.id})",
            "Channel": f"#{getattr(inter.channel, 'name', 'unknown')} (ID: {inter.channel_id})",
        }
        await send_error_alert_async(
            origin="Bot Message Command",
            error=orig_err,
            traceback_str=tb_str,
            context_info=ctx,
        )
        await send_interaction_error(
            inter,
            title=f"Message Context Command Fault — {cmd_name}",
            description="An unexpected error occurred while processing this message context action. An incident report has been logged.",
            error=orig_err,
            ephemeral=True,
        )

    @b.event
    async def on_error(event_method: str, *args, **kwargs):
        log.error(f"[Disnake Bot] Unhandled event error in {event_method}", exc_info=True)
        exc_type, exc_val, exc_tb = sys.exc_info()
        tb_str = "".join(traceback.format_exception(exc_type, exc_val, exc_tb)) if exc_val else traceback.format_exc()

        ctx = {"Event": event_method}
        if args and isinstance(args[0], disnake.Message):
            msg = args[0]
            ctx["Author"] = f"{msg.author.name} (ID: {msg.author.id})"
            ctx["Channel"] = f"#{getattr(msg.channel, 'name', 'unknown')} (ID: {msg.channel.id})"
            if msg.guild:
                ctx["Guild"] = f"{msg.guild.name} (ID: {msg.guild.id})"
            if msg.content:
                ctx["Message Preview"] = msg.content[:200]
        elif args and isinstance(args[0], disnake.Interaction):
            it = args[0]
            ctx["User"] = f"{it.author.name} (ID: {it.author.id})"
            ctx["Interaction Type"] = str(it.type)

        await send_error_alert_async(
            origin=f"Bot Event ({event_method})",
            error=exc_val or f"Error in event {event_method}",
            traceback_str=tb_str,
            context_info=ctx,
        )

    @b.slash_command(
        name="server",
        description="View real-time metrics and operational stats for an RBWR server",
        install_types=disnake.ApplicationInstallTypes.all(),
        contexts=disnake.InteractionContextTypes.all(),
    )
    async def server_command(
        inter: disnake.ApplicationCommandInteraction,
        id: str = commands.Param(description="Job ID or Server ID (e.g. 191f-49d5)"),
        info: str = commands.Param(
            default="all",
            description="Specific metric or ALL for complete inspection",
            choices=INFO_CHOICES,
        ),
        ephemeral: bool = commands.Param(default=False, description="Whether the response should be hidden from other users"),
    ):
        await inter.response.defer(ephemeral=ephemeral)

        client: RBWRClient = getattr(b, "rbwr", None) or RBWRClient()
        try:
            server = await client.find_server(id, allow_exact_private=True)
        except Exception as e:
            log.exception("RBWR API error")
            await send_interaction_error(inter, title="Server Snapshot Fault", description=f"Failed to fetch operational metrics for server `{id}` from central API.", error=e, ephemeral=ephemeral)
            return

        if not server:
            await send_interaction_error(inter, title="Server Offline / Unregistered", description=f"Server `{id}` was not found in the active registry or is currently offline.", ephemeral=ephemeral)
            return

        job_id = str(server.get("jobId", id))
        short = client.short_id(job_id)
        info_val = getattr(info, "value", info)
        is_pub = is_server_public(server)

        view = disnake.ui.View(timeout=180)
        if is_pub:
            view.add_item(make_disabled_join_button(
                label="Join in Roblox",
                custom_id=f"rbwr_join_disabled_srv_{job_id[:16]}",
            ))
        view.add_item(disnake.ui.Button(
            label="Open Web View",
            url=make_web_server_url(job_id),
        ))

        if info_val == "all":
            browser_view = ServerBrowserView(
                client=client,
                author_id=inter.author.id,
                all_servers=[server],
            )
            embed = browser_view._build_detail_embed(server)
            await inter.followup.send(embed=embed, view=view, ephemeral=ephemeral)
        else:
            players = get_player_count(server)
            vis_label = "Public" if is_pub else "Private"
            embed = disnake.Embed(
                title=f"RBWR Server — {short}",
                description=f"**Server ID:** `{short}`\n**Job ID:** `{job_id}`\n**Visibility:** `{vis_label}`",
                color=disnake.Color.teal(),
                timestamp=datetime.now(timezone.utc),
            )
            footer_text = f"Players: {players} • RBWR Metrics" if is_pub else "Private Server • RBWR Metrics"
            embed.set_footer(text=footer_text)
            add_info(embed, server, 1, info_val)
            add_info(embed, server, 2, info_val)
            await inter.followup.send(embed=embed, view=view, ephemeral=ephemeral)

    @server_command.autocomplete("id")
    async def server_id_autocomplete(inter: disnake.ApplicationCommandInteraction, user_input: str):
        client: RBWRClient = getattr(b, "rbwr", None) or RBWRClient()
        try:
            payload = await client.fetch(public_only=True)
            servers = payload.get("data", {}).get("servers", [])
        except Exception:
            return []

        clean_input = (user_input or "").strip().lower().replace("-", "")
        choices = []

        for s in servers:
            if not is_server_public(s):
                continue
            jid = str(s.get("jobId", ""))
            short = client.short_id(jid)
            u1 = get_unit_state(s, 1)
            u2 = get_unit_state(s, 2)
            pts = get_server_points_rate(s)
            pts_str = f"{pts:.2f} pts/s" if pts is not None else "N/A"
            u1_aprm = get_unit_aprm(u1)
            u2_aprm = get_unit_aprm(u2)

            norm_jid = jid.lower().replace("-", "")
            norm_short = short.lower().replace("-", "")

            if not clean_input or clean_input in norm_jid or clean_input in norm_short:
                label = f"{short} | U1: {u1_aprm:.0f}% | U2: {u2_aprm:.0f}% | {pts_str}"
                choices.append(disnake.OptionChoice(name=label[:100], value=short))
                if len(choices) >= 25:
                    break

        return choices

    @b.slash_command(
        name="servers",
        description="Interactive browser & search for active RBWR servers",
        install_types=disnake.ApplicationInstallTypes.all(),
        contexts=disnake.InteractionContextTypes.all(),
    )
    async def servers_command(
        inter: disnake.ApplicationCommandInteraction,
        query: str = commands.Param(default="", description="Search by Job ID or short ID"),
        sort_by: str = commands.Param(default="top_servers", description="Sorting criteria", choices=SORT_CHOICES),
        filter: str = commands.Param(default="all", description="Filter criteria", choices=FILTER_CHOICES),
        ephemeral: bool = commands.Param(default=False, description="Whether the response should be hidden from other users"),
    ):
        await inter.response.defer(ephemeral=ephemeral)
        client: RBWRClient = getattr(b, "rbwr", None) or RBWRClient()
        try:
            payload = await client.fetch(public_only=True)
            servers = payload.get("data", {}).get("servers", [])
        except Exception as e:
            await send_interaction_error(inter, title="Server Registry Fault", description="Failed to retrieve active server list from central API.", error=e, ephemeral=ephemeral)
            return

        browser_view = ServerBrowserView(
            client=client,
            author_id=inter.author.id,
            all_servers=servers,
            query=query,
            sort_by=sort_by,
            filter_status=filter,
        )
        await inter.followup.send(embed=browser_view.build_embed(), view=browser_view, ephemeral=ephemeral)

    @b.slash_command(
        name="serverlist",
        description="Interactive browser & search for active RBWR servers",
        install_types=disnake.ApplicationInstallTypes.all(),
        contexts=disnake.InteractionContextTypes.all(),
    )
    async def serverlist_command(
        inter: disnake.ApplicationCommandInteraction,
        query: str = commands.Param(default="", description="Search by Job ID or short ID"),
        sort_by: str = commands.Param(default="top_servers", description="Sorting criteria", choices=SORT_CHOICES),
        filter: str = commands.Param(default="all", description="Filter criteria", choices=FILTER_CHOICES),
        ephemeral: bool = commands.Param(default=False, description="Whether the response should be hidden from other users"),
    ):
        await servers_command(inter, query=query, sort_by=sort_by, filter=filter, ephemeral=ephemeral)

    @b.slash_command(
        name="score",
        description="Inspect 60-minute performance score breakdown for an RBWR server",
        install_types=disnake.ApplicationInstallTypes.all(),
        contexts=disnake.InteractionContextTypes.all(),
    )
    async def score_command(
        inter: disnake.ApplicationCommandInteraction,
        id: str = commands.Param(description="Job ID or Server ID (e.g. 191f-49d5)"),
        ephemeral: bool = commands.Param(default=False, description="Whether the response should be hidden from other users"),
    ):
        await inter.response.defer(ephemeral=ephemeral)
        client: RBWRClient = getattr(b, "rbwr", None) or RBWRClient()
        server = None
        try:
            server = await client.find_server(id, allow_exact_private=True)
        except Exception as ex:
            log.warning(f"[Score Command] find_server failed: {ex}")

        job_id = str(server.get("jobId", id)) if server else id
        short = client.short_id(job_id)

        score_res = None
        try:
            score_res = await client.fetch_score_breakdown(job_id)
        except Exception as ex:
            log.error(f"[Score Command] fetch_score_breakdown failed: {ex}", exc_info=True)

        if not score_res or not score_res.get("success"):
            if not server:
                await inter.followup.send(f"Server `{id}` not found in active or archived records.", ephemeral=ephemeral)
                return
            await inter.followup.send(f"Score breakdown data is currently unavailable for server `{short}` (`{job_id}`).", ephemeral=ephemeral)
            return

        breakdown = score_res.get("breakdown", {})
        final_score = float(score_res.get("score", breakdown.get("top_score", 0.0)))
        raw_score = float(breakdown.get("raw_score", 0.0))
        pre_penalty = float(breakdown.get("score_before_penalties", 0.0))
        eval_count = breakdown.get("evaluated_snapshots_count", 0)
        tot_count = breakdown.get("total_snapshots_count", 0)
        win_mins = breakdown.get("time_window_minutes", 60.0)

        point_gen = breakdown.get("point_generation", {})
        efficiency_pct = point_gen.get("efficiency_percent", 0.0)
        pps_weight = point_gen.get("point_generation_weight", 1.0)
        weighted_pps = point_gen.get("weighted_avg_pps", 0.0)
        pps_loss = point_gen.get("points_score_loss", 0.0)
        is_sustaining = point_gen.get("is_sustaining_max", False)

        synergy = breakdown.get("synergy", {})
        dual_active = synergy.get("dual_active_count", 0)
        single_active = synergy.get("single_active_count", 0)
        inactive_cnt = synergy.get("inactive_count", 0)
        avg_synergy = synergy.get("avg_synergy_multiplier", 1.0)

        penalties = breakdown.get("penalties", {})
        total_deduction = penalties.get("total_penalty_deduction", 0.0)
        u1_scrams = penalties.get("u1_scrams", 0)
        u2_scrams = penalties.get("u2_scrams", 0)
        u1_trips = penalties.get("u1_trips", 0)
        u2_trips = penalties.get("u2_trips", 0)

        u1 = breakdown.get("unit1_summary", {})
        u2 = breakdown.get("unit2_summary", {})

        is_pub = is_server_public(server) if server else True
        players = get_player_count(server) if server else "?"

        if final_score >= 80.0:
            score_color = disnake.Color.teal()
            grade_badge = "Exemplary"
        elif final_score >= 50.0:
            score_color = disnake.Color.gold()
            grade_badge = "Competent"
        else:
            score_color = disnake.Color.red()
            grade_badge = "Low"

        color = score_color

        pps_status = "Sustaining Maximum (2.90 pts/s)" if is_sustaining else f"Sub-optimal (-{pps_loss:.1f} pts)"
        u2_refuel_min = u2.get("refuel_minutes_latest")
        refuel_state = f"`Refueling ({u2_refuel_min:.1f}m)`" if u2_refuel_min is not None else "`Online / Nominal`"
        footer_text = f"Players: {players} • RBWR Performance Scoring Engine" if is_pub else "Private Server • RBWR Performance Scoring Engine"

        c_items = [
            disnake.ui.TextDisplay(
                f"## RBWR Performance Score — {short}\n"
                f"**Server ID:** `{short}` | **Job ID:** `{job_id}`\n"
                f"**Window:** Rolling {win_mins:.0f} Minutes | **Half-Life:** 600s\n"
                f"**Overall Classification:** `{grade_badge}`"
            ),
            disnake.ui.Separator(divider=True),
            disnake.ui.TextDisplay(
                f"### Performance Rating\n"
                f"**Top Score:** `{format_top_score(final_score)}` / 100\n"
                f"**Raw Score:** `{format_top_score(raw_score)}` | **Pre-Penalty:** `{format_top_score(pre_penalty)}`\n"
                f"**Evaluated Snapshots:** `{eval_count}` of `{tot_count}` in window"
            ),
            disnake.ui.Separator(divider=True),
            disnake.ui.TextDisplay(
                f"### Point Generation Weight (PPS)\n"
                f"**Efficiency:** `{efficiency_pct:.1f}%` (Multiplier: `{pps_weight:.4f}`)\n"
                f"**Average PPS:** `{weighted_pps:.2f} pts/s` (Plant Max: `2.90 pts/s`)\n"
                f"**Status:** `{pps_status}`"
            ),
            disnake.ui.Separator(divider=True),
            disnake.ui.TextDisplay(
                f"### Multi-Unit Synergy & Incident Deductions\n"
                f"**Dual Unit Active:** `{dual_active}` snapshots (+25%) | **Average Synergy:** `{avg_synergy:.2f}x`\n"
                f"**Total Deduction:** `-{total_deduction:.1f} pts` (Cap: `-25.0 pts`)\n"
                f"**SCRAMs:** `U1: {u1_scrams}` | `U2: {u2_scrams}` | **Trips:** `U1: {u1_trips}` | `U2: {u2_trips}`"
            ),
            disnake.ui.Separator(divider=True),
            disnake.ui.TextDisplay(
                f"### Unit Performance\n"
                f"**Unit 1:** Score `{u1.get('avg_score', 0.0):.1f} pts` (Active: `{u1.get('active_pct', 0.0):.1f}%`)\n"
                f"Avg Output: `{u1.get('avg_output_mw', 0.0):.1f} MW` (Latest: `{u1.get('latest_output_mw', 0.0):.1f} MW`)\n"
                f"Deadband: Normal `{u1.get('demand_tolerance_count', 0)}` | Deviation `{u1.get('demand_extreme_count', 0)}` | Downtime: Unexcused `{u1.get('downtime_demand_count', 0)}` | LOOP `{u1.get('loop_count', 0)}`\n\n"
                f"**Unit 2:** Score `{u2.get('avg_score', 0.0):.1f} pts` (Active: `{u2.get('active_pct', 0.0):.1f}%`)\n"
                f"Avg Output: `{u2.get('avg_output_mw', 0.0):.1f} MW` (Latest: `{u2.get('latest_output_mw', 0.0):.1f} MW`)\n"
                f"Refuel: {refuel_state} | Deadband: Normal `{u2.get('demand_tolerance_count', 0)}` | Deviation `{u2.get('demand_extreme_count', 0)}`"
            ),
            disnake.ui.Separator(divider=False),
            disnake.ui.TextDisplay(f"-# {footer_text}"),
        ]

        buttons = []
        if is_pub:
            buttons.append(make_disabled_join_button(
                label="Join in Roblox",
                custom_id=f"rbwr_join_disabled_score_{job_id[:16]}",
            ))
        buttons.append(disnake.ui.Button(label="Open Score Breakdown", url=make_web_server_url(job_id)))
        c_items.append(disnake.ui.ActionRow(*buttons))

        container = disnake.ui.Container(*c_items, accent_colour=color)
        await inter.followup.send(components=[container], ephemeral=ephemeral)

    @score_command.autocomplete("id")
    async def score_id_autocomplete(inter: disnake.ApplicationCommandInteraction, user_input: str):
        return await server_id_autocomplete(inter, user_input)

    @b.slash_command(
        name="calc",
        description="Calculate RBWR reactor thermal power (APRM %), steam flow, and electrical generation",
        install_types=disnake.ApplicationInstallTypes.all(),
        contexts=disnake.InteractionContextTypes.all(),
    )
    async def calc_command(
        inter: disnake.ApplicationCommandInteraction,
        unit: int = commands.Param(description="Reactor Unit (1 or 2)", choices=[
            disnake.OptionChoice(name="Unit 1", value=1),
            disnake.OptionChoice(name="Unit 2", value=2),
        ]),
        demand: float | None = commands.Param(default=None, description="Target electrical generation demand in MWe (e.g. 1000)"),
        aprm: float | None = commands.Param(default=None, description="Reactor thermal power / APRM percentage (e.g. 100)"),
        recirc_override: float | None = commands.Param(default=None, description="Manual recirculation pump speed % (0-100)"),
        server: str | None = commands.Param(default=None, description="Optional active server to sync current live demand from"),
        ephemeral: bool = commands.Param(default=False, description="Whether the response should be hidden from other users"),
    ):
        await inter.response.defer(ephemeral=ephemeral)
        client: RBWRClient = getattr(b, "rbwr", None) or RBWRClient()

        synced_server = None
        synced_note = ""
        if server:
            try:
                synced_server = await client.find_server(server, allow_exact_private=True)
                if synced_server:
                    s_jid = str(synced_server.get("jobId", server))
                    short = client.short_id(s_jid)
                    u_state = get_unit_state(synced_server, unit)
                    s_state = synced_server.get("state", {})
                    if demand is None and aprm is None:
                        live_demand = get_unit_demand(u_state, s_state, unit)
                        if live_demand is not None and live_demand > 0:
                            demand = live_demand
                            synced_note = f"Synced with live server `{short}` (Demand: `{live_demand:.0f} MWe`)."
                        else:
                            live_aprm = get_unit_aprm(u_state)
                            if live_aprm > 0:
                                aprm = live_aprm
                                synced_note = f"Synced with live server `{short}` (APRM: `{live_aprm:.1f}%`)."
            except Exception as ex:
                log.warning(f"[Calc Command] Server sync error: {ex}")

        if demand is None and aprm is None:
            demand = 1000.0

        try:
            res = await client.calculate(
                unit=unit,
                demand=demand,
                thermal=aprm,
                recirc_override=recirc_override,
            )
        except Exception as ex:
            log.error(f"[Calc Command] Calculation failed: {ex}", exc_info=True)
            await send_interaction_error(inter, title="Reactor Calculation Fault", description="Failed to compute reactor operational parameters for the requested setpoint.", error=ex, ephemeral=ephemeral)
            return

        if not res:
            await send_interaction_error(inter, title="Calculation Engine Fault", description="Calculation engine returned empty results for the requested parameters.", ephemeral=ephemeral)
            return

        thermal = float(res.get("thermal_percent", 0.0))
        flow = float(res.get("flow_kg_s", 0.0))
        gen_load = float(res.get("gen_load_mwe", 0.0))
        usage = float(res.get("station_usage_mwe", 0.0))
        net_demand = float(res.get("demand_mwe", 0.0))
        scram_risk = bool(res.get("scram_risk", False))
        scram_limit = float(res.get("scram_limit_percent", 108.0))

        color = disnake.Color.red() if scram_risk else disnake.Color.teal()

        c_items = []
        header_text = f"## RBWR Thermal Power Solver — Unit {unit}"
        if synced_note:
            header_text += f"\n{synced_note}"
        c_items.append(disnake.ui.TextDisplay(header_text))
        c_items.append(disnake.ui.Separator(divider=True))

        metrics_text = (
            f"**Generator Demand:** `{net_demand:.1f} MWe` | **Target APRM / RTP:** `{thermal:.2f}%`\n"
            f"**Gross Output:** `{gen_load:.1f} MWe` | **Station Usage:** `{usage:.1f} MWe`\n"
            f"**Steam Flow:** `{flow:.1f} kg/s`"
        )
        c_items.append(disnake.ui.TextDisplay(metrics_text))

        reg_params = res.get("parameters", {})
        if reg_params:
            c_items.append(disnake.ui.Separator(divider=True))
            param_lines = ["### Estimated Plant Parameters (Regression)"]
            if unit == 1:
                tcv = reg_params.get("TCV")
                crp = reg_params.get("CRP")
                dio_in = reg_params.get("DIO Intake")
                dio_out = reg_params.get("DIO Output")
                if tcv is not None:
                    param_lines.append(f"**Turbine Control Valve:** `{tcv:.2f}%`")
                if crp is not None:
                    param_lines.append(f"**Condenser Recirc Pump:** `{crp:.2f}%`")
                if dio_in is not None and dio_out is not None:
                    param_lines.append(f"**Deaerator In / Out:** `{dio_in:.2f}%` / `{dio_out:.2f}%`")
            else:
                tcv = reg_params.get("TCV")
                crp = reg_params.get("CRP")
                sjae = reg_params.get("SJAE")
                dio_in = reg_params.get("DIO Intake")
                dio_out = reg_params.get("DIO Output")
                mss = reg_params.get("MSS")
                ocl = reg_params.get("OCL")
                ocv = reg_params.get("OCV")
                mcv = reg_params.get("MCV")
                if tcv is not None:
                    param_lines.append(f"**Turbine Control Valve:** `{tcv:.2f}%`")
                if crp is not None and sjae is not None:
                    param_lines.append(f"**Condenser Recirc:** `{crp:.2f}%` | **SJAE:** `{sjae:.2f}%`")
                elif crp is not None:
                    param_lines.append(f"**Condenser Recirc:** `{crp:.2f}%`")
                elif sjae is not None:
                    param_lines.append(f"**SJAE:** `{sjae:.2f}%`")

                if dio_in is not None and dio_out is not None:
                    param_lines.append(f"**Deaerator In / Out:** `{dio_in:.2f}%` / `{dio_out:.2f}%`")

                if ocl is not None and mss is not None:
                    param_lines.append(f"**Oil Cooling:** `{ocl:.2f}%` | **Steam Sealing:** `{mss:.2f}%`")
                elif ocl is not None:
                    param_lines.append(f"**Oil Cooling:** `{ocl:.2f}%`")
                elif mss is not None:
                    param_lines.append(f"**Steam Sealing:** `{mss:.2f}%`")

                if ocv is not None and mcv is not None:
                    param_lines.append(f"**Coolant Valves:** `{ocv:.2f}%` / `{mcv:.2f}%`")
                elif ocv is not None:
                    param_lines.append(f"**Oil Cooler Valve:** `{ocv:.2f}%`")
                elif mcv is not None:
                    param_lines.append(f"**Motor Coolant Valve:** `{mcv:.2f}%`")
            c_items.append(disnake.ui.TextDisplay("\n".join(param_lines)))

        if scram_risk:
            c_items.append(disnake.ui.Separator(divider=True))
            c_items.append(disnake.ui.TextDisplay(
                f"**Warning: Overpower SCRAM Threshold Exceeded**\n"
                f"Calculated thermal output `{thermal:.2f}%` exceeds the reactor protection trip limit of `{scram_limit:.1f}%` APRM."
            ))

        c_items.append(disnake.ui.Separator(divider=False))
        c_items.append(disnake.ui.TextDisplay("-# RBWR Reactor Physics Solver"))

        buttons = [disnake.ui.Button(label="Open Web Calculator", url=f"{DEFAULT_SERVER_BASE_URL}/calculator")]
        if synced_server and is_server_public(synced_server):
            s_jid = str(synced_server.get("jobId", ""))
            buttons.append(make_disabled_join_button(
                label="Join Synced Server",
                custom_id=f"rbwr_join_disabled_calc_{s_jid[:16]}",
            ))
        c_items.append(disnake.ui.ActionRow(*buttons))

        container = disnake.ui.Container(*c_items, accent_colour=color)
        await inter.followup.send(components=[container], ephemeral=ephemeral)

    @calc_command.autocomplete("server")
    async def calc_server_autocomplete(inter: disnake.ApplicationCommandInteraction, user_input: str):
        return await server_id_autocomplete(inter, user_input)

    @b.slash_command(
        name="download",
        description="Get download links and latest release information for RBWR APR Overlay",
        install_types=disnake.ApplicationInstallTypes.all(),
        contexts=disnake.InteractionContextTypes.all(),
    )
    async def download_command(
        inter: disnake.ApplicationCommandInteraction,
        ephemeral: bool = commands.Param(default=False, description="Whether the response should be hidden from other users"),
    ):
        await inter.response.defer(ephemeral=ephemeral)
        client: RBWRClient = getattr(b, "rbwr", None) or RBWRClient()

        rel = None
        try:
            rel = await client.fetch_latest_version()
        except Exception as ex:
            log.warning(f"[Download Command] Failed to fetch version info: {ex}")

        if not rel:
            await send_interaction_error(
                inter,
                title="Version Registry Fault",
                description="Failed to retrieve latest release information from the version API service.",
                ephemeral=ephemeral,
            )
            return

        version = rel.get("version", "unknown")
        tag_name = rel.get("tag_name", f"v{version}")
        name = rel.get("name", f"Release {version}")
        rel_date = rel.get("release_date", "")
        html_url = rel.get("html_url", "https://github.com/Hotment/RBWR-Utility/releases/latest")
        download_url = rel.get("download_url", html_url)
        notes = rel.get("notes", "") or "No release notes available."

        if len(notes) > 850:
            notes = notes[:850].rsplit("\n", 1)[0] + "\n..."

        c_items = [
            disnake.ui.TextDisplay(
                f"## RBWR APR Overlay — {name}\n"
                "Official real-time reactor monitoring overlay client for RBWR.\n"
                "Engineered with Avalonia UI (.NET 8) for low-latency operational metrics and cross-platform desktop integration."
            ),
            disnake.ui.Separator(divider=True),
            disnake.ui.TextDisplay(
                f"**Version:** `{tag_name}`" + (f" | **Release Date:** `{rel_date}`" if rel_date else "") +
                " | **Platforms:** `Windows x64` / `Linux x64` / `macOS`"
            ),
            disnake.ui.Separator(divider=True),
            disnake.ui.TextDisplay(f"### Release Notes\n```markdown\n{notes}\n```"),
        ]

        def _release_asset_priority_key(asset: dict[str, Any]) -> tuple:
            a_low = (asset.get("name") or "").lower()
            if any(a_low.endswith(ext) for ext in [".sha256", ".sha512", ".md5", ".txt", ".sig"]):
                return (99, a_low)

            if "win-x64" in a_low and a_low.endswith(".exe"):
                return (1, a_low)

            if "linux-x64" in a_low and a_low.endswith(".appimage"):
                return (2, a_low)

            if "linux-x64" in a_low and not any(a_low.endswith(ext) for ext in [".zip", ".tar.gz", ".tgz", ".tar"]):
                return (3, a_low)

            if ("x64" in a_low or "amd64" in a_low or "x86_64" in a_low) and (a_low.endswith(".exe") or a_low.endswith(".appimage")):
                return (4, a_low)

            if "win-x64" in a_low and (a_low.endswith(".zip") or a_low.endswith(".tar.gz")):
                return (5, a_low)

            if "linux-x64" in a_low and (a_low.endswith(".zip") or a_low.endswith(".tar.gz")):
                return (6, a_low)

            if ("osx-x64" in a_low or "macos_osx-x64" in a_low) and (a_low.endswith(".zip") or a_low.endswith(".tar.gz")):
                return (7, a_low)

            if "x64" in a_low or "amd64" in a_low or "x86_64" in a_low:
                return (8, a_low)

            if ("arm64" in a_low or "aarch64" in a_low) and (a_low.endswith(".exe") or a_low.endswith(".appimage")):
                return (15, a_low)

            if ("arm64" in a_low or "aarch64" in a_low) and not any(a_low.endswith(ext) for ext in [".zip", ".tar.gz", ".tgz", ".tar"]):
                return (16, a_low)
                
            if "arm64" in a_low or "aarch64" in a_low:
                return (20, a_low)
            return (50, a_low)

        assets = rel.get("assets", [])
        sorted_assets = sorted(assets, key=_release_asset_priority_key)
        if sorted_assets:
            pkg_assets = [
                a for a in sorted_assets
                if not any((a.get("name") or "").lower().endswith(ext) for ext in [".sha256", ".sha512", ".md5", ".txt", ".sig"])
            ]

            asset_lines = ["### Package Downloads"]
            for a in pkg_assets[:6]:
                a_name = a.get("name", "Asset")
                a_url = a.get("download_url") or html_url
                a_size = a.get("size")
                size_str = f" ({a_size // 1048576} MB)" if isinstance(a_size, int) and a_size > 0 else ""

                low_name = a_name.lower()
                badge = ""
                if "win-x64" in low_name and low_name.endswith(".exe"):
                    badge = " `[Windows Standalone x64]`"
                elif "linux-x64" in low_name and low_name.endswith(".appimage"):
                    badge = " `[Linux AppImage x64]`"
                elif "linux-x64" in low_name and not any(low_name.endswith(e) for e in [".zip", ".tar.gz", ".tgz"]):
                    badge = " `[Linux Binary x64]`"
                elif "win-x64" in low_name:
                    badge = " `[Windows Bundle x64]`"
                elif "linux-x64" in low_name:
                    badge = " `[Linux Bundle x64]`"
                elif "osx-x64" in low_name:
                    badge = " `[macOS Bundle x64]`"

                asset_lines.append(f"- [{a_name}]({a_url}){size_str}{badge}")

            c_items.append(disnake.ui.Separator(divider=True))
            c_items.append(disnake.ui.TextDisplay("\n".join(asset_lines)))

        c_items.append(disnake.ui.Separator(divider=False))
        c_items.append(disnake.ui.TextDisplay("-# RBWR APR Overlay Client • Verified Release Build"))

        win_x64_asset = next(
            (a for a in sorted_assets if "win-x64" in (a.get("name") or "").lower() and (a.get("name") or "").lower().endswith(".exe")),
            None,
        )
        primary_download_url = (win_x64_asset.get("download_url") if win_x64_asset else None) or download_url

        c_items.append(disnake.ui.ActionRow(
            disnake.ui.Button(label="Download Standalone (x64)", url=primary_download_url),
            disnake.ui.Button(label="All Releases (GitHub)", url=html_url),
            disnake.ui.Button(label="Web Portal", url=DEFAULT_SERVER_BASE_URL),
        ))

        container = disnake.ui.Container(*c_items, accent_colour=disnake.Color.blurple())
        await inter.followup.send(components=[container], ephemeral=ephemeral)

    @b.slash_command(
        name="fleet",
        description="View fleet-wide power generation, active reactor units, and network stats",
        install_types=disnake.ApplicationInstallTypes.all(),
        contexts=disnake.InteractionContextTypes.all(),
    )
    async def fleet_command(
        inter: disnake.ApplicationCommandInteraction,
        ephemeral: bool = commands.Param(default=False, description="Whether the response should be hidden from other users"),
    ):
        await inter.response.defer(ephemeral=ephemeral)
        client: RBWRClient = getattr(b, "rbwr", None) or RBWRClient()

        try:
            payload = await client.fetch(public_only=True)
            servers = payload.get("data", {}).get("servers", [])
        except Exception as ex:
            await send_interaction_error(inter, title="Fleet Registry Fault", description="Failed to retrieve fleet operational snapshot data from the central API service.", error=ex, ephemeral=ephemeral)
            return

        total_public = len(servers)
        if total_public == 0:
            container = disnake.ui.Container(
                disnake.ui.TextDisplay("## RBWR Reactor Fleet Overview\nNo public reactor instances are currently online or reporting snapshot data."),
                disnake.ui.Separator(divider=False),
                disnake.ui.TextDisplay("-# RBWR Fleet Network • All Cores Inactive"),
                accent_colour=disnake.Color.dark_grey(),
            )
            await inter.followup.send(components=[container], ephemeral=ephemeral)
            return

        total_mw = 0.0
        total_pps = 0.0
        u1_running = 0
        u2_running = 0
        total_players = 0
        incident_count = 0

        top_server = None
        top_score = -1.0
        top_mw = -1.0

        for s in servers:
            u1 = get_unit_state(s, 1)
            u2 = get_unit_state(s, 2)

            u1_mw = get_unit_output_mw(u1)
            u2_mw = get_unit_output_mw(u2)
            s_mw = u1_mw + u2_mw
            total_mw += s_mw

            s_pps = get_server_points_rate(s) or 0.0
            total_pps += s_pps

            if is_unit_running(u1):
                u1_running += 1
            if is_unit_running(u2):
                u2_running += 1

            p_cnt = get_player_count(s)
            if isinstance(p_cnt, int):
                total_players += p_cnt

            for idx, u in enumerate((u1, u2), start=1):
                dem = u.get(f"DemandU{idx}") if u.get(f"DemandU{idx}") is not None else u.get("Demand")
                offsite = u.get("Offsite Power")
                if offsite is False or dem == -2:
                    incident_count += 1

            s_score = get_server_top_score(s)
            if s_score > top_score or (abs(s_score - top_score) < 0.1 and s_mw > top_mw):
                top_score = s_score
                top_mw = s_mw
                top_server = s

        total_reactors = u1_running + u2_running
        total_possible_reactors = total_public * 2
        capacity_pct = (total_reactors / total_possible_reactors * 100.0) if total_possible_reactors > 0 else 0.0

        incident_status = f"`{incident_count}` active alerts" if incident_count > 0 else "`Nominal (No Trips)`"

        c_items = [
            disnake.ui.TextDisplay(
                f"## RBWR Reactor Fleet Overview\n"
                f"**Active Public Instances:** `{total_public}` | "
                f"**Core Utilization:** `{total_reactors}/{total_possible_reactors}` Cores Online (`{capacity_pct:.1f}%`)"
            ),
            disnake.ui.Separator(divider=True),
            disnake.ui.TextDisplay(
                f"**Fleet Generation:** `{total_mw:,.1f} MWe` | **Fleet PPS Rate:** `{total_pps:.2f} pts/s`\n"
                f"**Active Operators:** `{total_players}` players online | **Fleet Status:** {incident_status}\n"
                f"**Operational Units:** Unit 1 Active: `{u1_running}` | Unit 2 Active: `{u2_running}`"
            ),
        ]

        if top_server:
            c_items.append(disnake.ui.Separator(divider=True))
            top_jid = str(top_server.get("jobId", "unknown"))
            top_short = client.short_id(top_jid)
            top_u1 = get_unit_state(top_server, 1)
            top_u2 = get_unit_state(top_server, 2)
            top_pps = get_server_points_rate(top_server) or 0.0
            top_summary = (
                f"### Flagship Server: `{top_short}`\n"
                f"**Performance Rating:** Top Score `{format_top_score(top_score)}`\n"
                f"**Output:** `{top_mw:.1f} MWe` | **Rate:** `{top_pps:.2f} pts/s`\n"
                f"**Cores:** U1: `{get_unit_aprm(top_u1):.0f}% APRM` | U2: `{get_unit_aprm(top_u2):.0f}% APRM`\n"
                f"**Job ID:** `{top_jid}`"
            )
            c_items.append(disnake.ui.TextDisplay(top_summary))

        c_items.append(disnake.ui.Separator(divider=False))
        c_items.append(disnake.ui.TextDisplay("-# RBWR Fleet Operations • Real-time Public Network Status"))

        buttons = [
            disnake.ui.Button(label="Open Server Browser", url=f"{DEFAULT_SERVER_BASE_URL}/servers"),
        ]
        if top_server and is_server_public(top_server):
            top_jid = str(top_server.get("jobId", ""))
            if top_jid:
                buttons.append(make_disabled_join_button(
                    label="Join Flagship Server",
                    custom_id=f"rbwr_join_disabled_top_{top_jid[:16]}",
                ))
        c_items.append(disnake.ui.ActionRow(*buttons))

        container = disnake.ui.Container(*c_items, accent_colour=disnake.Color.teal())
        await inter.followup.send(components=[container], ephemeral=ephemeral)

    @b.slash_command(
        name="help",
        description="View guidance, syntax, and operational references for all RBWR Utility commands",
        install_types=disnake.ApplicationInstallTypes.all(),
        contexts=disnake.InteractionContextTypes.all(),
    )
    async def help_command(
        inter: disnake.ApplicationCommandInteraction,
        command: str = commands.Param(
            default="all",
            description="Specific command to inspect",
            choices=[
                disnake.OptionChoice(name="All Commands (Reference Manual)", value="all"),
                disnake.OptionChoice(name="/calc — Core Thermal & Parameter Solver", value="calc"),
                disnake.OptionChoice(name="/score — Performance Scoring Engine", value="score"),
                disnake.OptionChoice(name="/fleet — Fleet Overview & Capacity", value="fleet"),
                disnake.OptionChoice(name="/servers — Interactive Server Browser", value="servers"),
                disnake.OptionChoice(name="/server — Server Detail Deep-Dive", value="server"),
                disnake.OptionChoice(name="/download — Overlay Client & Releases", value="download"),
            ],
        ),
        ephemeral: bool = commands.Param(default=False, description="Whether the response should be hidden from other users"),
    ):
        await inter.response.defer(ephemeral=ephemeral)

        choice = (command or "all").strip().lower()
        c_items = []

        if choice == "calc":
            c_items = [
                disnake.ui.TextDisplay("## Command Reference — `/calc`\nReactor Core Thermodynamic & Electrical Solver"),
                disnake.ui.Separator(divider=True),
                disnake.ui.TextDisplay(
                    "**Syntax:** `/calc [unit: 1|2] [demand: MWe] [aprm: %] [recirc_override: %] [server: ID]`\n\n"
                    "**Operational Features:**\n"
                    "- **Bidirectional Solving:** Pass `demand` (MWe) to compute required APRM % and steam flow, or pass `aprm` (%) to compute expected generator load and net output.\n"
                    "- **Live Server Sync:** Autocomplete and specify `server` to sync target electrical demand directly from a live Roblox server.\n"
                    "- **Recirculation Pump:** Automatically calculates pump speed from APRM or accepts manual override (0-100%).\n"
                    "- **Empirical Regression:** Evaluates Turbine Control Valve (TCV), Condenser Recirc (CRP), Steam Jet Air Ejector (SJAE), Deaerator In/Out (DIO), Oil Cooling (OCL), Main Steam Sealing (MSS), and Coolant Valves (OCV/MCV).\n"
                    "- **Trip Limit Warning:** Flags overpower trip danger when APRM exceeds 108.0%."
                ),
                disnake.ui.Separator(divider=False),
                disnake.ui.TextDisplay("-# RBWR Reactor Physics Solver • API: /api/calculate"),
                disnake.ui.ActionRow(
                    disnake.ui.Button(label="Open Web Calculator", url=f"{DEFAULT_SERVER_BASE_URL}/calculator"),
                    disnake.ui.Button(label="Server Browser", url=f"{DEFAULT_SERVER_BASE_URL}/servers"),
                ),
            ]
        elif choice == "score":
            c_items = [
                disnake.ui.TextDisplay("## Command Reference — `/score`\n60-Minute Rolling Window Server Performance Rating"),
                disnake.ui.Separator(divider=True),
                disnake.ui.TextDisplay(
                    "**Syntax:** `/score <id: Job ID or 4-digit Server ID>`\n\n"
                    "**Scoring Engine Metrics:**\n"
                    "- **Exponential Half-Life Decay:** Snapshots decay with a 600s (10-minute) half-life. Current snapshot receives a 1.50x priority multiplier, previous receives 1.25x.\n"
                    "- **Point Generation Sustainability:** Evaluates actual points/sec sustained against maximum plant threshold of 2.90 pts/s (1.20 U1 + 1.70 U2). Sub-optimal generation proportionally scales down the score.\n"
                    "- **Deadband Compliance:** Generation within ±40 MW of demand setpoint receives full credit. Unexcused downtime outside 60s demand grace period incurs severe penalties.\n"
                    "- **Multi-Unit Synergy:** +25% synergy bonus when both units generate simultaneously.\n"
                    "- **Incident Deductions:** -5.0 pts per SCRAM or Turbine Trip in the rolling window (capped at -25.0 pts max)."
                ),
                disnake.ui.Separator(divider=False),
                disnake.ui.TextDisplay("-# RBWR Performance Engine • Rolling 60-Minute Window"),
                disnake.ui.ActionRow(
                    disnake.ui.Button(label="Server Browser", url=f"{DEFAULT_SERVER_BASE_URL}/servers"),
                    disnake.ui.Button(label="Points Graph", url=f"{DEFAULT_SERVER_BASE_URL}/points-graph"),
                ),
            ]
        elif choice == "fleet":
            c_items = [
                disnake.ui.TextDisplay("## Command Reference — `/fleet`\nNetwork-Wide Generation & Reactor Core Overview"),
                disnake.ui.Separator(divider=True),
                disnake.ui.TextDisplay(
                    "**Syntax:** `/fleet`\n\n"
                    "**Monitored Fleet Metrics:**\n"
                    "- **Core Capacity:** Active operational reactor cores vs total network capacity.\n"
                    "- **Grid Output:** Summed real-time power generation (MWe) across all public instances.\n"
                    "- **Fleet Generation Rate:** Aggregate points generated per second across all reactors.\n"
                    "- **Flagship Server:** Top-rated reactor server instance by Top Score and output."
                ),
                disnake.ui.Separator(divider=False),
                disnake.ui.TextDisplay("-# RBWR Fleet Operations • Real-time Network Analytics"),
                disnake.ui.ActionRow(
                    disnake.ui.Button(label="Fleet Overview", url=f"{DEFAULT_SERVER_BASE_URL}/fleet"),
                    disnake.ui.Button(label="Server Browser", url=f"{DEFAULT_SERVER_BASE_URL}/servers"),
                ),
            ]
        elif choice == "servers":
            c_items = [
                disnake.ui.TextDisplay("## Command Reference — `/servers`\nInteractive Real-Time Server Browser"),
                disnake.ui.Separator(divider=True),
                disnake.ui.TextDisplay(
                    "**Syntax:** `/servers [search: query] [sort_by: points|score|players|id] [filter: all|top|running|both|points]`\n\n"
                    "**Browser Features:**\n"
                    "- **Search & Query:** Search by short 4-digit Server ID or Job ID.\n"
                    "- **Sorting Modes:** Sort instances by points per second, Top Score, online players, or ID.\n"
                    "- **Filter Options:** Narrow down to running cores, dual running cores, or top performing flagship servers.\n"
                    "- **Interactive Navigation:** Page through servers, expand detailed instance views, and launch directly into Roblox."
                ),
                disnake.ui.Separator(divider=False),
                disnake.ui.TextDisplay("-# RBWR Server Browser • Live Grid Tracking"),
                disnake.ui.ActionRow(
                    disnake.ui.Button(label="Open Web Browser", url=f"{DEFAULT_SERVER_BASE_URL}/servers"),
                    disnake.ui.Button(label="Web Dashboard", url=DEFAULT_SERVER_BASE_URL),
                ),
            ]
        elif choice == "server":
            c_items = [
                disnake.ui.TextDisplay("## Command Reference — `/server`\nSingle Server Instance Deep-Dive"),
                disnake.ui.Separator(divider=True),
                disnake.ui.TextDisplay(
                    "**Syntax:** `/server <id: Server ID or Job ID> [info: metric_choice]`\n\n"
                    "**Inspection Features:**\n"
                    "- **Direct Lookup:** Enter short ID (e.g. `1234`) or full Roblox Job ID.\n"
                    "- **Specific Metric Query:** Query specific operational values (`APRM`, `RTP`, `Xenon`, `Reactor Temp`, `Output (MW)`, `Recirc1/2`, `Points / sec`).\n"
                    "- **Join Action:** Includes direct launch URL to join the Roblox instance."
                ),
                disnake.ui.Separator(divider=False),
                disnake.ui.TextDisplay("-# RBWR Reactor Inspection"),
                disnake.ui.ActionRow(
                    disnake.ui.Button(label="Server Browser", url=f"{DEFAULT_SERVER_BASE_URL}/servers"),
                ),
            ]
        elif choice == "download":
            c_items = [
                disnake.ui.TextDisplay("## Command Reference — `/download`\nRBWR APR Overlay Desktop Client"),
                disnake.ui.Separator(divider=True),
                disnake.ui.TextDisplay(
                    "**Syntax:** `/download`\n\n"
                    "**Desktop Application Overview:**\n"
                    "- **Client Technology:** Built with Avalonia UI (.NET 8) for hardware-accelerated, transparent overlay performance.\n"
                    "- **Cross-Platform:** Binaries available for Windows x64 and Linux.\n"
                    "- **Automated Release Tracking:** Fetches latest version and release notes directly from GitHub Releases."
                ),
                disnake.ui.Separator(divider=False),
                disnake.ui.TextDisplay("-# RBWR Desktop Client Distribution"),
                disnake.ui.ActionRow(
                    disnake.ui.Button(label="GitHub Releases", url="https://github.com/Hotment/RBWR-Utility/releases/latest"),
                    disnake.ui.Button(label="Web Portal", url=DEFAULT_SERVER_BASE_URL),
                ),
            ]
        else:
            c_items = [
                disnake.ui.TextDisplay("## RBWR Utility — Command Reference Manual\nReal-time reactor monitoring, physics solving, and fleet scoring platform."),
                disnake.ui.Separator(divider=True),
                disnake.ui.TextDisplay(
                    "### Reactor Physics & Calculations\n"
                    "- `/calc [unit] [demand] [aprm] [recirc_override] [server]`\n"
                    "  Calculates thermal power (APRM %), steam flow, station load, and empirical plant parameters.\n\n"
                    "- `/score <id>`\n"
                    "  Evaluates 60-minute rolling window performance rating, point generation weight (PPS), and synergy."
                ),
                disnake.ui.Separator(divider=True),
                disnake.ui.TextDisplay(
                    "### Fleet & Instance Monitoring\n"
                    "- `/fleet`\n"
                    "  Overview of network-wide public reactors, total generation (MWe), core utilization, and flagship server.\n\n"
                    "- `/servers [search] [sort_by] [filter]`\n"
                    "  Interactive server browser with live pagination, sorting, and direct Roblox launch links.\n\n"
                    "- `/server <id>`\n"
                    "  Detailed inspection of a specific reactor server instance.\n\n"
                    "- `/serverlist [filter]`\n"
                    "  Compact tabular view of active public servers."
                ),
                disnake.ui.Separator(divider=True),
                disnake.ui.TextDisplay(
                    "### Client & Platform\n"
                    "- `/download`\n"
                    "  Get latest version, installer packages (Windows/Linux), and release notes for RBWR APR Overlay.\n\n"
                    "- `/help [command]`\n"
                    "  Display this command reference manual or detailed parameter syntax for a specific command."
                ),
                disnake.ui.Separator(divider=False),
                disnake.ui.TextDisplay("-# RBWR Utility • Nuclear Instrumentation & Grid Analytics"),
                disnake.ui.ActionRow(
                    disnake.ui.Button(label="Web Dashboard", url=DEFAULT_SERVER_BASE_URL),
                    disnake.ui.Button(label="Server Browser", url=f"{DEFAULT_SERVER_BASE_URL}/servers"),
                    disnake.ui.Button(label="Web Calculator", url=f"{DEFAULT_SERVER_BASE_URL}/calculator"),
                ),
            ]

        container = disnake.ui.Container(*c_items, accent_colour=disnake.Color.teal())
        await inter.followup.send(components=[container], ephemeral=ephemeral)

    @b.listen("on_interaction")
    async def global_ticket_interaction_listener(inter: disnake.Interaction):
        t_id: int | None = None
        if isinstance(inter, disnake.MessageInteraction):
            cid = str(getattr(inter.data, "custom_id", "") or "")
            if cid.startswith("ticket_status_select:"):
                try:
                    t_id = int(cid.split(":")[1])
                    await handle_ticket_status_select(inter, t_id)
                except Exception as ex:
                    log.error(f"[Component Handler] Status select error: {ex}", exc_info=True)
                    await send_error_alert_async(
                        origin="Bot Component Interaction (ticket_status_select)",
                        error=ex,
                        context_info={
                            "Ticket ID": t_id or "unknown",
                            "User": f"{inter.author.name} (ID: {inter.author.id})",
                            "Channel": f"#{getattr(inter.channel, 'name', 'unknown')} (ID: {inter.channel_id})",
                        },
                    )
            elif cid.startswith("ticket_edit_note:"):
                try:
                    t_id = int(cid.split(":")[1])
                    await handle_ticket_edit_note_button(inter, t_id)
                except Exception as ex:
                    log.error(f"[Component Handler] Edit note button error: {ex}", exc_info=True)
                    await send_error_alert_async(
                        origin="Bot Component Interaction (ticket_edit_note)",
                        error=ex,
                        context_info={
                            "Ticket ID": t_id or "unknown",
                            "User": f"{inter.author.name} (ID: {inter.author.id})",
                            "Channel": f"#{getattr(inter.channel, 'name', 'unknown')} (ID: {inter.channel_id})",
                        },
                    )
            elif cid.startswith("ticket_open_discussions:"):
                try:
                    t_id = int(cid.split(":")[1])
                    await handle_ticket_open_discussions(inter, t_id)
                except Exception as ex:
                    log.error(f"[Component Handler] Open discussions error: {ex}", exc_info=True)
                    await send_error_alert_async(
                        origin="Bot Component Interaction (ticket_open_discussions)",
                        error=ex,
                        context_info={
                            "Ticket ID": t_id or "unknown",
                            "User": f"{inter.author.name} (ID: {inter.author.id})",
                            "Channel": f"#{getattr(inter.channel, 'name', 'unknown')} (ID: {inter.channel_id})",
                        },
                    )
            elif cid.startswith("ticket_close_channel:"):
                try:
                    t_id = int(cid.split(":")[1])
                    await handle_ticket_close_channel(inter, t_id)
                except Exception as ex:
                    log.error(f"[Component Handler] Close channel error: {ex}", exc_info=True)
                    await send_error_alert_async(
                        origin="Bot Component Interaction (ticket_close_channel)",
                        error=ex,
                        context_info={
                            "Ticket ID": t_id or "unknown",
                            "User": f"{inter.author.name} (ID: {inter.author.id})",
                            "Channel": f"#{getattr(inter.channel, 'name', 'unknown')} (ID: {inter.channel_id})",
                        },
                    )
            elif cid.startswith("ticket_dm_reply:"):
                try:
                    t_id = int(cid.split(":")[1])
                    await handle_ticket_dm_reply_button(inter, t_id)
                except Exception as ex:
                    log.error(f"[Component Handler] DM reply button error: {ex}", exc_info=True)
                    await send_interaction_error(
                        inter,
                        title="Reply Action Fault",
                        description="Could not open the ticket reply dialog.",
                        error=ex,
                        ephemeral=True,
                    )
        elif isinstance(inter, disnake.ModalInteraction):
            cid = str(getattr(inter.data, "custom_id", "") or "")
            if cid.startswith("ticket_dm_reply_modal:"):
                try:
                    t_id = int(cid.split(":")[1])
                    await handle_ticket_dm_reply_modal(inter, t_id)
                except Exception as ex:
                    log.error(f"[Component Handler] DM reply modal error: {ex}", exc_info=True)
            elif cid.startswith("ticket_note_modal:"):
                try:
                    t_id = int(cid.split(":")[1])
                    await handle_ticket_note_submission(inter, t_id)
                except Exception as ex:
                    log.error(f"[Component Handler] Modal note error: {ex}", exc_info=True)
                    await send_error_alert_async(
                        origin="Bot Modal Interaction (ticket_note_modal)",
                        error=ex,
                        context_info={
                            "Ticket ID": t_id or "unknown",
                            "User": f"{inter.author.name} (ID: {inter.author.id})",
                            "Channel": f"#{getattr(inter.channel, 'name', 'unknown')} (ID: {inter.channel_id})",
                        },
                    )
            elif cid.startswith("embed_builder_modal:"):
                try:
                    ch_id = int(cid.split(":")[1])
                    await handle_embed_modal_submission(inter, ch_id)
                except Exception as ex:
                    log.error(f"[Component Handler] Embed modal error: {ex}", exc_info=True)
                    await send_error_alert_async(
                        origin="Bot Modal Interaction (embed_builder_modal)",
                        error=ex,
                        context_info={
                            "Channel ID": cid.split(":")[1] if ":" in cid else "unknown",
                            "User": f"{inter.author.name} (ID: {inter.author.id})",
                        },
                    )

    async def _show_panel_interactive(
        inter: disnake.ApplicationCommandInteraction,
        id: int | None = None
    ):
        await inter.response.defer(ephemeral=True)
        sender_discord_id = str(inter.author.id)
        is_admin = has_ticket_access(inter)
        if not is_admin:
            await inter.followup.send("Only administrators can spawn ticket panels.", ephemeral=True)
            return

        if not ticket_bridge.load_suggestions:
            await inter.followup.send("Ticket bridge is not configured.", ephemeral=True)
            return

        data = ticket_bridge.load_suggestions()
        suggestions = data.get("suggestions", [])
        ch_id = str(inter.channel.id)

        target = None
        if id is not None:
            target = next((s for s in suggestions if s.get("id") == id), None)
        else:
            target = next((s for s in suggestions if str(s.get("discord_channel_id", "")) == ch_id), None)
            if not target:
                ch_name = getattr(inter.channel, "name", "")
                for s in suggestions:
                    if f"ticket-{s.get('id')}" in ch_name or f"bug-{s.get('id')}" in ch_name:
                        target = s
                        break

        if not target:
            await inter.followup.send("Could not match this channel to an active ticket. Please specify a ticket ID.", ephemeral=True)
            return

        t_id = target.get("id")
        t_type = target.get("type", "suggestion")
        st = target.get("status") or ("open" if t_type == "bug_report" else "pending")

        panel_embed, panel_view = build_ticket_panel(
            ticket_id=t_id,
            ticket_type=t_type,
            current_status=st,
            admin_comment=target.get("admin_comment")
        )
        sent_panel = await inter.channel.send(embed=panel_embed, view=panel_view)
        target["panel_message_id"] = str(sent_panel.id)
        if ticket_bridge.save_suggestions:
            ticket_bridge.save_suggestions(data)
        await inter.followup.send(f"Spawned Ticket Admin Panel for Ticket #{t_id}!", ephemeral=True)

    admin_guild_ids = [int(GUILD_ID)] if GUILD_ID.isdigit() else None
    guild_only_install = disnake.ApplicationInstallTypes(guild=True, user=False)
    guild_only_contexts = disnake.InteractionContextTypes(guild=True, bot_dm=False, private_channel=False)

    @b.slash_command(
        name="panel",
        description="Show the ticket admin panel here without needing to scroll up",
        guild_ids=admin_guild_ids,
        install_types=guild_only_install,
        contexts=guild_only_contexts,
    )
    async def panel_command(
        inter: disnake.ApplicationCommandInteraction,
        id: int | None = commands.Param(default=None, description="Optional ticket ID (defaults to current channel's ticket)"),
    ):
        await _show_panel_interactive(inter, id)

    @b.slash_command(
        name="ticket_panel",
        description="Display or refresh the Ticket Admin Panel in this channel",
        guild_ids=admin_guild_ids,
        install_types=guild_only_install,
        contexts=guild_only_contexts,
    )
    async def ticket_panel_command(
        inter: disnake.ApplicationCommandInteraction,
        id: int | None = commands.Param(default=None, description="Optional ticket ID (defaults to current channel's ticket)"),
    ):
        await _show_panel_interactive(inter, id)

    @b.slash_command(
        name="merge",
        description="Merge a ticket into another one about the same thing (you decide, nothing is detected)",
        guild_ids=admin_guild_ids,
        install_types=guild_only_install,
        contexts=guild_only_contexts,
    )
    async def merge_command(
        inter: disnake.ApplicationCommandInteraction,
        into: int = commands.Param(ge=1, description="Ticket number to merge into (the one that stays open)"),
        ticket: int | None = commands.Param(default=None, ge=1, description="Ticket to merge (defaults to this channel's ticket)"),
    ):
        if not has_ticket_access(inter, "merge"):
            await inter.response.send_message("You need the Tickets permission to merge tickets.", ephemeral=True)
            return
        if not ticket_bridge.is_configured():
            await inter.response.send_message("Ticket bridge is not configured.", ephemeral=True)
            return
        if ticket is None:
            assert ticket_bridge.load_suggestions is not None
            ch_id = str(inter.channel.id)
            here = next((s for s in ticket_bridge.load_suggestions().get("suggestions", [])
                         if str(s.get("discord_channel_id", "")) == ch_id), None)
            if not here:
                await inter.response.send_message("This isn't a ticket channel. Pass the `ticket` number to merge.", ephemeral=True)
                return
            ticket = int(here["id"])
        await inter.response.defer(ephemeral=True)
        try:
            _source, target = await asyncio.to_thread(apply_ticket_merge, ticket, into, f"{inter.author.display_name} (via Discord)")
        except ticket_merge.MergeError as exc:
            await inter.followup.send(str(exc), ephemeral=True)
            return
        await inter.followup.send(f"Ticket #{ticket} was merged into #{target['id']}.", ephemeral=True)

    @b.slash_command(
        name="close",
        description="Close a ticket, archive it, and delete its Discord channel (recreates automatically on new replies)",
        guild_ids=admin_guild_ids,
        install_types=guild_only_install,
        contexts=guild_only_contexts,
    )
    async def close_ticket_command(
        inter: disnake.ApplicationCommandInteraction,
        ticket: int | None = commands.Param(default=None, ge=1, description="Ticket number to close (defaults to this channel's ticket)"),
        archive: bool = commands.Param(default=True, description="Also move the ticket into the website Ticket Archive"),
        version: str | None = commands.Param(default=None, description="Optional release version tag (e.g. v2.3.3)"),
    ):
        if not has_ticket_access(inter):
            await inter.response.send_message("You need the Tickets permission to close ticket channels.", ephemeral=True)
            return
        if not ticket_bridge.is_configured() or not ticket_bridge.load_suggestions:
            await inter.response.send_message("Ticket bridge is not configured.", ephemeral=True)
            return
        if ticket is None:
            ch_id = str(inter.channel.id)
            here = next(
                (s for s in ticket_bridge.load_suggestions().get("suggestions", []) if str(s.get("discord_channel_id", "")) == ch_id),
                None,
            )
            if not here:
                await inter.response.send_message("This is not a ticket channel. Pass the `ticket` number to close.", ephemeral=True)
                return
            ticket = int(here["id"])

        await inter.response.send_message(
            f"Closing Ticket #{ticket} and deleting its Discord channel. A transcript will be sent to the author if reachable, and the channel will recreate with all messages if a new reply arrives.",
            ephemeral=True,
        )
        ok, msg = await _close_ticket_channel_async(
            ticket_id=ticket,
            closed_by=f"{inter.author.display_name} (via Discord)",
            archive=archive,
            resolved_version=version,
        )
        if not ok:
            try:
                await inter.followup.send(f"Failed to close Ticket #{ticket}: {msg}", ephemeral=True)
            except Exception:
                pass

    @b.slash_command(
        name="version",
        description="Tag a ticket with the release version that fixed or shipped it",
        guild_ids=admin_guild_ids,
        install_types=guild_only_install,
        contexts=guild_only_contexts,
    )
    async def set_ticket_version_command(
        inter: disnake.ApplicationCommandInteraction,
        version: str = commands.Param(default="", description="Release version tag (e.g. v2.3.3), or leave empty to clear"),
        ticket: int | None = commands.Param(default=None, ge=1, description="Ticket number (defaults to this channel's ticket)"),
    ):
        if not has_ticket_access(inter):
            await inter.response.send_message("You need the Tickets permission to tag release versions.", ephemeral=True)
            return
        if not ticket_bridge.is_configured() or not ticket_bridge.load_suggestions or not ticket_bridge.save_suggestions:
            await inter.response.send_message("Ticket bridge is not configured.", ephemeral=True)
            return
        data = ticket_bridge.load_suggestions()
        suggestions = data.get("suggestions", [])
        target = None
        if ticket is None:
            ch_id = str(inter.channel.id)
            target = next((s for s in suggestions if str(s.get("discord_channel_id", "")) == ch_id), None)
            if not target:
                await inter.response.send_message("This is not a ticket channel. Pass the `ticket` number.", ephemeral=True)
                return
        else:
            target = next((s for s in suggestions if s.get("id") == ticket), None)
            if not target:
                await inter.response.send_message(f"Ticket #{ticket} not found.", ephemeral=True)
                return

        clean_ver = (version or "").strip()[:64]
        target["resolved_version"] = clean_ver
        ticket_bridge.save_suggestions(data)
        if ticket_bridge.broadcast_dashboard:
            ticket_bridge.broadcast_dashboard()
        update_ticket_channel_message(target, changed_by=f"{inter.author.display_name} (via Discord)")
        if clean_ver:
            await inter.response.send_message(f"Tagged Ticket #{target['id']} with release version **`{clean_ver}`**.", ephemeral=True)
        else:
            await inter.response.send_message(f"Cleared release version tag on Ticket #{target['id']}.", ephemeral=True)

    @b.event
    async def on_member_join(member: disnake.Member):
        # automod join checks (raid / new accounts), then the autorole, then the welcome message
        try:
            await bot_features.on_member_join(member, assign_autorole_to_member)
        except Exception as ex:
            log.error(f"[Disnake Bot] Error in on_member_join event for {member}: {ex}", exc_info=ex)

    @b.slash_command(
        name="embed",
        description="Force the bot to send an embed into a channel",
        default_member_permissions=disnake.Permissions(administrator=True),
        install_types=guild_only_install,
        contexts=guild_only_contexts,
    )
    async def embed_command(
        inter: disnake.ApplicationCommandInteraction,
        description: str | None = commands.Param(default=None, description="Body description text of the embed"),
        title: str | None = commands.Param(default=None, description="Title of the embed"),
        channel: disnake.TextChannel | None = commands.Param(default=None, description="Target channel to send the embed (defaults to current channel)"),
        color: str | None = commands.Param(default=None, description="Hex color (e.g. #00D1FF) or color name (e.g. blurple, red, green, gold)"),
        content: str | None = commands.Param(default=None, description="Optional text content outside the embed (e.g. mentions)"),
        image_url: str | None = commands.Param(default=None, description="Image URL to display inside the embed"),
        thumbnail_url: str | None = commands.Param(default=None, description="Thumbnail URL to display in upper-right corner"),
        footer: str | None = commands.Param(default=None, description="Footer text for the embed"),
        footer_icon_url: str | None = commands.Param(default=None, description="Footer icon URL"),
        author_name: str | None = commands.Param(default=None, description="Author header text"),
        author_icon_url: str | None = commands.Param(default=None, description="Author header icon URL"),
        url: str | None = commands.Param(default=None, description="Clickable URL link for the title"),
        fields: str | None = commands.Param(default=None, description="Custom fields ('Name: Value | Name2: Value2' or JSON array)"),
        json_data: str | None = commands.Param(default=None, description="Raw embed JSON dictionary"),
        timestamp: bool = commands.Param(default=True, description="Whether to include current timestamp on embed"),
        template: str | None = commands.Param(default=None, description="Post a template saved in the admin panel's Embed Builder"),
    ):
        if not is_inter_admin(inter, "embeds", "embed"):
            await inter.response.send_message("Only administrators can execute this command.", ephemeral=True)
            return

        target_channel = channel or inter.channel
        if not target_channel or not hasattr(target_channel, "send") or not isinstance(target_channel, (disnake.TextChannel, disnake.Thread, disnake.VoiceChannel)):
            await inter.response.send_message("The specified or current channel does not support sending messages.", ephemeral=True)
            return

        if template:
            saved = bot_features.template_message(template.strip())
            if not saved:
                await inter.response.send_message(f"There's no embed template `{template}`. Save one in the admin panel's Embed Builder.", ephemeral=True)
                return
            tpl_content, tpl_embed, tpl_mentions = saved
            await inter.response.defer(ephemeral=True)
            try:
                send_kwargs: dict[str, Any] = {
                    "allowed_mentions": disnake.AllowedMentions.all() if tpl_mentions else disnake.AllowedMentions.none(),
                }
                if tpl_content:
                    send_kwargs["content"] = tpl_content
                if tpl_embed:
                    send_kwargs["embed"] = disnake.Embed.from_dict(tpl_embed)
                sent_msg = await target_channel.send(**send_kwargs)
            except Exception as send_err:
                log.error(f"[Embed Command] Error sending template '{template}' to {target_channel.id}: {send_err}", exc_info=send_err)
                await inter.followup.send(f"Failed to send the template: `{send_err}`", ephemeral=True)
                return
            bot_features.add_embed_history({
                "message_id": str(sent_msg.id), "channel_id": str(target_channel.id),
                "channel_name": getattr(target_channel, "name", ""), "jump_url": sent_msg.jump_url,
                "content": tpl_content, "embed": tpl_embed, "sent_by": inter.author.display_name,
                "source": "discord", "template": template.strip(),
            })
            await inter.followup.send(f"Template `{template}` posted in {target_channel.mention}: {sent_msg.jump_url}", ephemeral=True)
            return

        has_any_content = any([description, title, image_url, thumbnail_url, json_data, fields, footer, author_name])
        if not has_any_content:
            await inter.response.send_modal(EmbedBuilderModal(target_channel_id=target_channel.id))
            return

        await inter.response.defer(ephemeral=True)

        try:
            embed = build_custom_embed(
                title=title,
                description=description,
                color=color,
                image_url=image_url,
                thumbnail_url=thumbnail_url,
                footer=footer,
                footer_icon_url=footer_icon_url,
                author_name=author_name,
                author_icon_url=author_icon_url,
                url=url,
                fields_str=fields,
                json_data=json_data,
                include_timestamp=timestamp,
            )
        except Exception as build_err:
            await inter.followup.send(f"Invalid embed specification: `{build_err}`", ephemeral=True)
            return

        if inter.guild and inter.guild.me:
            perms = target_channel.permissions_for(inter.guild.me)
            if not perms.send_messages or not perms.embed_links:
                await inter.followup.send(
                    f"Bot lacks permissions to send messages or embeds in {target_channel.mention}.",
                    ephemeral=True,
                )
                return

        try:
            sent_msg = await target_channel.send(content=content, embed=embed)
            log.info(
                f"[Embed Command] Sent embed message {sent_msg.id} in #{getattr(target_channel, 'name', target_channel.id)} "
                f"by admin {inter.author.name} (ID: {inter.author.id})"
            )
            bot_features.add_embed_history({
                "message_id": str(sent_msg.id), "channel_id": str(target_channel.id),
                "channel_name": getattr(target_channel, "name", ""), "jump_url": sent_msg.jump_url,
                "content": content or "", "embed": embed.to_dict(), "sent_by": inter.author.display_name,
                "source": "discord",
            })
            await inter.followup.send(
                f"Embed successfully dispatched to {target_channel.mention} (Message ID: `{sent_msg.id}`).",
                ephemeral=True,
            )
        except Exception as send_err:
            log.error(f"[Embed Command] Error sending embed to {target_channel.id}: {send_err}", exc_info=send_err)
            await inter.followup.send(f"Failed to send embed: `{send_err}`", ephemeral=True)

    @embed_command.autocomplete("template")
    async def embed_template_autocomplete(inter: disnake.ApplicationCommandInteraction, string: str):
        q = (string or "").lower()
        return [name for name in sorted(bot_features.embed_templates()) if q in name.lower()][:25]

    @b.slash_command(
        name="autorole",
        description="Manage automatic role assignment for new server members",
        default_member_permissions=disnake.Permissions(administrator=True),
        install_types=guild_only_install,
        contexts=guild_only_contexts,
    )
    async def autorole_group(inter: disnake.ApplicationCommandInteraction):
        pass

    @autorole_group.sub_command(
        name="set",
        description="Configure the role to automatically assign to new members upon joining",
    )
    async def autorole_set(
        inter: disnake.ApplicationCommandInteraction,
        role: disnake.Role = commands.Param(description="Role to automatically assign to joining members"),
        enabled: bool = commands.Param(default=True, description="Enable autorole assignment immediately"),
        include_bots: bool = commands.Param(default=False, description="Whether to also assign role to newly added bots"),
    ):
        if not is_inter_admin(inter, "autorole", "autorole"):
            await inter.response.send_message("Only administrators can execute this command.", ephemeral=True)
            return

        if not inter.guild:
            await inter.response.send_message("This command must be run within a server.", ephemeral=True)
            return

        if role.is_default():
            await inter.response.send_message("Cannot use @everyone as an autorole.", ephemeral=True)
            return

        if role.managed:
            await inter.response.send_message("Cannot use a managed integration/bot role as an autorole.", ephemeral=True)
            return

        guild_id_str = str(inter.guild.id)
        config = load_autorole_config()
        if "guilds" not in config or not isinstance(config["guilds"], dict):
            config["guilds"] = {}

        config["guilds"][guild_id_str] = {
            "role_id": role.id,
            "role_name": role.name,
            "enabled": enabled,
            "include_bots": include_bots,
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "updated_by": str(inter.author.id),
        }
        save_autorole_config(config)

        warnings = []
        me = inter.guild.me
        if me:
            if not me.guild_permissions.manage_roles:
                warnings.append("Warning: Bot lacks 'Manage Roles' permission in this server.")
            if role >= me.top_role:
                warnings.append(f"Warning: Role '{role.name}' is higher than or equal to bot's highest role '{me.top_role.name}'. Move the bot's role above this role in Server Settings > Roles.")

        embed = disnake.Embed(
            title="Autorole Configuration Updated",
            color=disnake.Color.teal(),
            timestamp=datetime.now(timezone.utc),
        )
        embed.add_field(name="Target Role", value=f"{role.mention} (`{role.id}`)", inline=True)
        embed.add_field(name="Status", value="Enabled" if enabled else "Disabled", inline=True)
        embed.add_field(name="Include Bots", value="Yes" if include_bots else "No", inline=True)
        if warnings:
            embed.add_field(name="Advisory Warnings", value="\n".join(warnings), inline=False)
        else:
            embed.add_field(name="Verification", value="Role hierarchy and bot permissions verified. Ready for incoming members.", inline=False)
        embed.set_footer(text=f"Guild: {inter.guild.name} ({inter.guild.id})")

        await inter.response.send_message(embed=embed, ephemeral=True)

    @autorole_group.sub_command(
        name="view",
        description="View current autorole configuration and permissions for this server",
    )
    async def autorole_view(inter: disnake.ApplicationCommandInteraction):
        if not is_inter_admin(inter, "autorole", "autorole"):
            await inter.response.send_message("Only administrators can execute this command.", ephemeral=True)
            return

        if not inter.guild:
            await inter.response.send_message("This command must be run within a server.", ephemeral=True)
            return

        target_role, source_desc, is_enabled = resolve_autorole_for_guild(inter.guild)
        config = load_autorole_config()
        guild_cfg = config.get("guilds", {}).get(str(inter.guild.id), {})

        embed = disnake.Embed(
            title="Autorole System Status",
            color=disnake.Color.teal() if is_enabled else disnake.Color.orange(),
            timestamp=datetime.now(timezone.utc),
        )
        status_str = "Enabled" if is_enabled else "Disabled"
        if not target_role:
            status_str = "Not Configured"
        embed.add_field(name="Status", value=status_str, inline=True)

        if target_role:
            embed.add_field(name="Target Role", value=f"{target_role.mention} (`{target_role.id}`)", inline=True)
            embed.add_field(name="Source", value=source_desc or "Configured", inline=True)
            embed.add_field(name="Include Bots", value="Yes" if guild_cfg.get("include_bots") else "No", inline=True)

            me = inter.guild.me
            can_assign = True
            hierarchy_msg = "Valid (Role is below bot role)"
            perm_msg = "Granted (Manage Roles)"

            if me:
                if not me.guild_permissions.manage_roles:
                    can_assign = False
                    perm_msg = "Bot lacks 'Manage Roles' permission"
                if target_role >= me.top_role:
                    can_assign = False
                    hierarchy_msg = f"Role hierarchy conflict: Target role >= Bot top role ({me.top_role.name})"

            embed.add_field(name="Bot Permission", value=perm_msg, inline=False)
            embed.add_field(name="Role Hierarchy", value=hierarchy_msg, inline=False)
            embed.add_field(name="Operational Ready", value="Yes" if (can_assign and is_enabled) else "No", inline=False)
        else:
            embed.add_field(name="Target Role", value="None configured", inline=True)
            embed.add_field(name="Configuration Help", value="Use `/autorole set role:@YourRole` to configure automatic role assignment for incoming members.", inline=False)

        embed.set_footer(text=f"Guild: {inter.guild.name} ({inter.guild.id})")
        await inter.response.send_message(embed=embed, ephemeral=True)

    @autorole_group.sub_command(
        name="disable",
        description="Disable automatic role assignment for this server",
    )
    async def autorole_disable(inter: disnake.ApplicationCommandInteraction):
        if not is_inter_admin(inter, "autorole", "autorole"):
            await inter.response.send_message("Only administrators can execute this command.", ephemeral=True)
            return

        if not inter.guild:
            await inter.response.send_message("This command must be run within a server.", ephemeral=True)
            return

        config = load_autorole_config()
        if "guilds" not in config or not isinstance(config["guilds"], dict):
            config["guilds"] = {}

        guild_id_str = str(inter.guild.id)
        if guild_id_str not in config["guilds"]:
            config["guilds"][guild_id_str] = {}

        config["guilds"][guild_id_str]["enabled"] = False
        config["guilds"][guild_id_str]["updated_at"] = datetime.now(timezone.utc).isoformat()
        config["guilds"][guild_id_str]["updated_by"] = str(inter.author.id)
        save_autorole_config(config)

        await inter.response.send_message("Autorole assignment has been disabled for this server.", ephemeral=True)

    @autorole_group.sub_command(
        name="enable",
        description="Enable automatic role assignment for this server",
    )
    async def autorole_enable(inter: disnake.ApplicationCommandInteraction):
        if not is_inter_admin(inter, "autorole", "autorole"):
            await inter.response.send_message("Only administrators can execute this command.", ephemeral=True)
            return

        if not inter.guild:
            await inter.response.send_message("This command must be run within a server.", ephemeral=True)
            return

        config = load_autorole_config()
        if "guilds" not in config or not isinstance(config["guilds"], dict):
            config["guilds"] = {}

        guild_id_str = str(inter.guild.id)
        if guild_id_str not in config["guilds"]:
            config["guilds"][guild_id_str] = {}

        config["guilds"][guild_id_str]["enabled"] = True
        config["guilds"][guild_id_str]["updated_at"] = datetime.now(timezone.utc).isoformat()
        config["guilds"][guild_id_str]["updated_by"] = str(inter.author.id)
        save_autorole_config(config)

        await inter.response.send_message("Autorole assignment has been enabled for this server.", ephemeral=True)

    @autorole_group.sub_command(
        name="sync",
        description="Backfill autorole to existing members who do not currently have the role",
    )
    async def autorole_sync(
        inter: disnake.ApplicationCommandInteraction,
        include_bots: bool = commands.Param(default=False, description="Whether to also assign role to bots"),
    ):
        if not is_inter_admin(inter, "autorole", "autorole"):
            await inter.response.send_message("Only administrators can execute this command.", ephemeral=True)
            return

        if not inter.guild:
            await inter.response.send_message("This command must be run within a server.", ephemeral=True)
            return

        target_role, _, is_enabled = resolve_autorole_for_guild(inter.guild)
        if not target_role:
            await inter.response.send_message("No autorole is configured for this server. Use `/autorole set` first.", ephemeral=True)
            return

        await inter.response.defer(ephemeral=True)

        me = inter.guild.me
        if me:
            if not me.guild_permissions.manage_roles:
                await inter.followup.send("Bot lacks 'Manage Roles' permission in this server.", ephemeral=True)
                return
            if target_role >= me.top_role:
                await inter.followup.send(f"Role '{target_role.name}' is higher than or equal to bot's highest role '{me.top_role.name}'.", ephemeral=True)
                return

        assigned_count = 0
        failed_count = 0
        total_members = inter.guild.members

        for member in total_members:
            if member.bot and not include_bots:
                continue
            if target_role not in member.roles:
                try:
                    await member.add_roles(target_role, reason=f"Autorole sync initiated by admin {inter.author.name}")
                    assigned_count += 1
                    await asyncio.sleep(0.3)
                except Exception as ex:
                    log.warning(f"[Autorole Sync] Failed to assign role to {member.name}: {ex}")
                    failed_count += 1

        await inter.followup.send(
            f"Autorole sync completed for role '{target_role.name}': {assigned_count} members updated, {failed_count} errors.",
            ephemeral=True,
        )

    @b.event
    async def on_message(message: disnake.Message):
        if message.author.bot:
            return
        if not message.guild:
            # Check if the user is replying to a ticket DM notification, using #<id>, or has a single active ticket.
            routed_to_ticket = False
            if ticket_bridge.is_configured() and ticket_bridge.load_suggestions:
                try:
                    raw_text = (message.content or "").strip()
                    attach_urls = [a.url for a in (message.attachments or []) if getattr(a, "url", None)]
                    combined_text = "\n".join([p for p in [raw_text, *attach_urls] if p]).strip()

                    if combined_text:
                        data = ticket_bridge.load_suggestions()
                        suggestions = data.get("suggestions", [])
                        uid = str(message.author.id)
                        matched_ticket_id: int | None = None
                        reply_body = combined_text

                        # 1. Native Discord Reply to a bot ticket DM notification
                        ref = getattr(message, "reference", None)
                        ref_msg_id = str(getattr(ref, "message_id", "") or "")
                        if ref_msg_id:
                            for s in suggestions:
                                dm_ids = [str(x) for x in (s.get("dm_notification_ids") or [])]
                                if ref_msg_id in dm_ids and _user_can_reply_to_ticket(s, uid):
                                    matched_ticket_id = int(s["id"])
                                    break
                            if matched_ticket_id is None:
                                ref_msg = getattr(ref, "resolved", None)
                                if not isinstance(ref_msg, disnake.Message):
                                    try:
                                        ref_msg = await message.channel.fetch_message(int(ref_msg_id))
                                    except Exception:
                                        ref_msg = None
                                if isinstance(ref_msg, disnake.Message) and b.user and ref_msg.author.id == b.user.id:
                                    search_blob = " ".join(
                                        [ref_msg.content or ""]
                                        + [(e.title or "") + " " + (e.description or "") + " " + ((e.footer.text if e.footer else "") or "") for e in (ref_msg.embeds or [])]
                                    )
                                    m_ref = re.search(r"#(\d+)", search_blob)
                                    if m_ref:
                                        cand_id = int(m_ref.group(1))
                                        cand = next((s for s in suggestions if s.get("id") == cand_id), None)
                                        if cand and _user_can_reply_to_ticket(cand, uid):
                                            matched_ticket_id = cand_id

                        # 2. Explicit #<id> prefix (e.g., "#42 here is the screenshot")
                        if matched_ticket_id is None:
                            m_prefix = re.match(r"^#(\d+)(?:\s+([\s\S]+))?$", raw_text)
                            if m_prefix:
                                cand_id = int(m_prefix.group(1))
                                cand = next((s for s in suggestions if s.get("id") == cand_id), None)
                                if cand and _user_can_reply_to_ticket(cand, uid):
                                    matched_ticket_id = cand_id
                                    stripped = (m_prefix.group(2) or "").strip()
                                    reply_body = "\n".join([p for p in [stripped, *attach_urls] if p]).strip()

                        # 3. Single active ticket belonging to (or followed by) this user
                        user_active_tickets = [
                            s for s in suggestions
                            if _is_ticket_active(s)
                            and (str(s.get("discord_id") or "").strip() == uid or uid in _ticket_follower_ids(s))
                        ]
                        user_active_tickets.sort(key=lambda s: s.get("id", 0), reverse=True)

                        if matched_ticket_id is None and len(user_active_tickets) == 1:
                            matched_ticket_id = int(user_active_tickets[0]["id"])

                        if matched_ticket_id is not None and reply_body:
                            ok, feedback, resolved = await _deliver_user_dm_reply_to_ticket(
                                matched_ticket_id,
                                message.author,
                                reply_body,
                                dm_message_id=str(message.id),
                            )
                            routed_to_ticket = ok
                            try:
                                if ok and resolved:
                                    rid = int(resolved.get("id") or matched_ticket_id)
                                    await message.reply(feedback, view=TicketDmNotificationView(rid))
                                else:
                                    await message.reply(feedback)
                            except disnake.HTTPException:
                                pass
                        elif matched_ticket_id is None and len(user_active_tickets) > 1:
                            # Ambiguous: user has multiple open tickets -> record in admin DM inbox AND offer quick picker buttons
                            try:
                                pick_embed = disnake.Embed(
                                    title="Which ticket is this reply for?",
                                    description=(
                                        "You have multiple open tickets. Click a button below to reply to a specific ticket, "
                                        "use Discord's **Reply** on a ticket notification DM, or start your message with `#<id>`.\n\n"
                                        "*(Your message was also delivered to the staff DM inbox.)*"
                                    ),
                                    color=disnake.Color.blurple(),
                                )
                                await message.reply(embed=pick_embed, view=TicketDmPickerView(user_active_tickets))
                            except disnake.HTTPException:
                                pass
                except Exception as dm_ticket_err:
                    log.warning(f"[Disnake Bot] Ticket DM routing check failed: {dm_ticket_err}")

            if routed_to_ticket:
                return

            # General DM to the bot -> shown in the admin panel's Messages view
            try:
                await bot_features.record_incoming_dm(message)
            except Exception as ex:
                log.warning(f"[Disnake Bot] Could not record incoming DM: {ex}")
            return
        if b.user and message.author.id == b.user.id:
            return
        if await bot_features.on_guild_message(message):
            return  # removed by automod or answered as a custom command

        if not ticket_bridge.is_configured():
            return

        cat_id = str(getattr(message.channel, "category_id", "") or "")
        target_cat_id = str(TICKETS_CATEGORY_ID).strip()
        ch_id = str(message.channel.id)

        assert ticket_bridge.load_suggestions is not None
        data = ticket_bridge.load_suggestions()
        suggestions = data.get("suggestions", [])

        target_ticket = None
        for s in suggestions:
            if str(s.get("discord_channel_id", "")) == ch_id or str(s.get("discussion_thread_id", "")) == ch_id:
                target_ticket = s
                break

        if not target_ticket:
            ch_name = getattr(message.channel, "name", "")
            for s in suggestions:
                tid = str(s.get("id"))
                if f"ticket-{tid}" in ch_name or f"bug-{tid}" in ch_name or f"#{tid}" in ch_name:
                    target_ticket = s
                    break

        if not target_ticket:
            return

        sender_discord_id = str(message.author.id)

        assert ticket_bridge.is_website_admin is not None
        has_role_ticket_access = bot_features.role_allows(message.author, "panel")
        if not ticket_bridge.is_website_admin(sender_discord_id) and not has_role_ticket_access:
            log.info(
                f"[Disnake Bot] Ignored message from non-website-admin {message.author} "
                f"(ID: {sender_discord_id}) in #{getattr(message.channel, 'name', ch_id)}: "
                f"author is not an administrator on the website."
            )
            return

        d_msg_id = str(message.id)
        messages = target_ticket.setdefault("messages", [])
        for m in messages:
            if str(m.get("discord_message_id", "")) == d_msg_id or str(m.get("orig_discord_message_id", "")) == d_msg_id:
                return

        msg_content = (message.clean_content or message.content or "").strip()
        if msg_content.startswith("//"):
            # Internal staff-only note inside the Discord ticket channel: do not forward to the author or website.
            return
        attachments_list = list(message.attachments or [])
        if not msg_content and not attachments_list:
            return

        admin_entry = None
        if ticket_bridge.load_admins:
            admins_data = ticket_bridge.load_admins()
            admin_entry = admins_data.get("admins", {}).get(sender_discord_id)
            if not admin_entry:
                for k, v in admins_data.get("admins", {}).items():
                    if isinstance(v, dict) and str(v.get("discord_id", "")).strip() == sender_discord_id:
                        admin_entry = v
                        break

        configured_admin_name = admin_entry.get("username") if admin_entry else None
        sender_name = configured_admin_name or message.author.display_name or getattr(message.author, "global_name", None) or message.author.name or "Administrator"
        sender_avatar = str(message.author.display_avatar.url) if message.author.display_avatar else ""

        reupload_files: list[disnake.File] = []
        for att in attachments_list:
            try:
                reupload_files.append(await att.to_file())
            except Exception as att_err:
                log.warning(f"[Disnake Bot] Could not re-upload attachment {getattr(att, 'filename', '?')}: {att_err}")

        bot_forwarded_msg_id = d_msg_id
        persisted_content = msg_content
        if not persisted_content and attachments_list:
            persisted_content = "\n".join(a.url for a in attachments_list if getattr(a, "url", None))

        try:
            chunks = _format_ticket_reply_chunks(
                msg_content or "(attachment)",
                sender_name=sender_name,
                sender_type="admin",
                source="discord",
            )
            sent_bot_msg = None
            for idx, chunk in enumerate(chunks):
                if idx == 0 and reupload_files:
                    sent_bot_msg = await message.channel.send(content=chunk, files=reupload_files)
                else:
                    sent_bot_msg = await message.channel.send(content=chunk)
            if sent_bot_msg is not None:
                bot_forwarded_msg_id = str(sent_bot_msg.id)
                if sent_bot_msg.attachments:
                    new_att_urls = [a.url for a in sent_bot_msg.attachments if getattr(a, "url", None)]
                    if new_att_urls:
                        persisted_content = "\n".join([p for p in [msg_content, *new_att_urls] if p]).strip()
        except Exception as repost_err:
            log.warning(f"[Disnake Bot] Failed to repost forwarded admin message in #{getattr(message.channel, 'name', ch_id)}: {repost_err}")

        new_msg_id = (max([m.get("id", 0) for m in messages]) if messages else 0) + 1
        new_msg_obj = {
            "id": new_msg_id,
            "sender_type": "admin",
            "sender_name": sender_name,
            "sender_discord_id": sender_discord_id,
            "sender_avatar": sender_avatar,
            "message": persisted_content,
            "source": "discord",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "discord_message_id": bot_forwarded_msg_id,
            "orig_discord_message_id": d_msg_id,
        }
        messages.append(new_msg_obj)
        if target_ticket.get("archived"):
            target_ticket["archived"] = False
            target_ticket["reopened_at"] = datetime.now(timezone.utc).isoformat()
        assert ticket_bridge.save_suggestions is not None
        ticket_bridge.save_suggestions(data)

        if ticket_bridge.broadcast_dashboard:
            ticket_bridge.broadcast_dashboard()

        log.info(f"[Disnake Bot] Ingested admin reply from #{getattr(message.channel, 'name', ch_id)} (Author: {sender_name}) for ticket #{target_ticket.get('id')}")

        if ticket_bridge.broadcast_ticket_update:
            try:
                ticket_bridge.broadcast_ticket_update(
                    target_ticket.get("id"),
                    new_msg_obj,
                    messages,
                    target_ticket.get("discord_id"),
                    target_ticket.get("anonymous"),
                    follower_ids=_ticket_follower_ids(target_ticket),
                    is_hidden=bool(target_ticket.get("hidden")),
                )
            except TypeError:
                ticket_bridge.broadcast_ticket_update(
                    target_ticket.get("id"),
                    new_msg_obj,
                    messages,
                    target_ticket.get("discord_id"),
                    target_ticket.get("anonymous")
                )

        try:
            notify_ticket_author_dm(
                ticket=target_ticket,
                event_type="message",
                details={
                    "sender_name": sender_name,
                    "message": persisted_content
                }
            )
        except Exception as dm_err:
            log.warning(f"[Disnake Bot] Failed to send author DM on Discord admin message: {dm_err}")

        _bot_deleted_forwarded_msg_ids.add(d_msg_id)
        if len(_bot_deleted_forwarded_msg_ids) > 2000:
            _bot_deleted_forwarded_msg_ids.clear()
            _bot_deleted_forwarded_msg_ids.add(d_msg_id)
        try:
            await message.delete()
        except disnake.HTTPException as del_err:
            _bot_deleted_forwarded_msg_ids.discard(d_msg_id)
            log.warning(f"[Disnake Bot] Could not delete forwarded message {d_msg_id}: {del_err}")

    @b.event
    async def on_message_edit(before: disnake.Message, after: disnake.Message):
        if not after.guild or after.author.bot:
            return
        if b.user and after.author.id == b.user.id:
            return
        if not ticket_bridge.is_configured():
            return

        ch_id = str(after.channel.id)
        assert ticket_bridge.load_suggestions is not None
        data = ticket_bridge.load_suggestions()
        suggestions = data.get("suggestions", [])

        target_ticket = None
        for s in suggestions:
            if str(s.get("discord_channel_id", "")) == ch_id or str(s.get("discussion_thread_id", "")) == ch_id:
                target_ticket = s
                break

        if not target_ticket:
            ch_name = getattr(after.channel, "name", "")
            for s in suggestions:
                tid = str(s.get("id"))
                if f"ticket-{tid}" in ch_name or f"bug-{tid}" in ch_name or f"#{tid}" in ch_name:
                    target_ticket = s
                    break

        if not target_ticket:
            return

        d_msg_id = str(after.id)
        messages = target_ticket.setdefault("messages", [])
        target_msg = next((m for m in messages if str(m.get("discord_message_id", "")) == d_msg_id), None)
        if not target_msg:
            return

        new_content = (after.clean_content or after.content or "").strip()
        if not new_content and after.attachments:
            new_content = "\n".join(a.url for a in after.attachments)
        if not new_content:
            return

        target_msg["message"] = new_content
        target_msg["edited"] = True
        target_msg["edited_at"] = datetime.now(timezone.utc).isoformat()

        assert ticket_bridge.save_suggestions is not None
        ticket_bridge.save_suggestions(data)

        if ticket_bridge.broadcast_dashboard:
            ticket_bridge.broadcast_dashboard()

        if ticket_bridge.broadcast_ticket_update:
            try:
                ticket_bridge.broadcast_ticket_update(
                    target_ticket.get("id"),
                    target_msg,
                    messages,
                    target_ticket.get("discord_id"),
                    target_ticket.get("anonymous"),
                    follower_ids=_ticket_follower_ids(target_ticket),
                    is_hidden=bool(target_ticket.get("hidden")),
                )
            except TypeError:
                ticket_bridge.broadcast_ticket_update(
                    target_ticket.get("id"),
                    target_msg,
                    messages,
                    target_ticket.get("discord_id"),
                    target_ticket.get("anonymous")
                )
        log.info(f"[Disnake Bot] Synchronized edited message {d_msg_id} for ticket #{target_ticket.get('id')}")

    @b.event
    async def on_message_delete(message: disnake.Message):
        if not message.guild:
            return
        if not ticket_bridge.is_configured():
            return

        ch_id = str(message.channel.id)
        assert ticket_bridge.load_suggestions is not None
        data = ticket_bridge.load_suggestions()
        suggestions = data.get("suggestions", [])

        target_ticket = None
        for s in suggestions:
            if str(s.get("discord_channel_id", "")) == ch_id or str(s.get("discussion_thread_id", "")) == ch_id:
                target_ticket = s
                break

        if not target_ticket:
            ch_name = getattr(message.channel, "name", "")
            for s in suggestions:
                tid = str(s.get("id"))
                if f"ticket-{tid}" in ch_name or f"bug-{tid}" in ch_name or f"#{tid}" in ch_name:
                    target_ticket = s
                    break

        if not target_ticket:
            return

        d_msg_id = str(message.id)
        if d_msg_id in _bot_deleted_forwarded_msg_ids:
            _bot_deleted_forwarded_msg_ids.discard(d_msg_id)
            return

        messages = target_ticket.setdefault("messages", [])
        before_count = len(messages)
        messages[:] = [m for m in messages if str(m.get("discord_message_id", "")) != d_msg_id]
        if len(messages) == before_count:
            return

        assert ticket_bridge.save_suggestions is not None
        ticket_bridge.save_suggestions(data)

        if ticket_bridge.broadcast_dashboard:
            ticket_bridge.broadcast_dashboard()

        if ticket_bridge.broadcast_ticket_update:
            try:
                ticket_bridge.broadcast_ticket_update(
                    target_ticket.get("id"),
                    {"id": 0, "deleted": True, "discord_message_id": d_msg_id},
                    messages,
                    target_ticket.get("discord_id"),
                    target_ticket.get("anonymous"),
                    follower_ids=_ticket_follower_ids(target_ticket),
                    is_hidden=bool(target_ticket.get("hidden")),
                )
            except TypeError:
                ticket_bridge.broadcast_ticket_update(
                    target_ticket.get("id"),
                    {"id": 0, "deleted": True, "discord_message_id": d_msg_id},
                    messages,
                    target_ticket.get("discord_id"),
                    target_ticket.get("anonymous")
                )
        log.info(f"[Disnake Bot] Synchronized deleted message {d_msg_id} for ticket #{target_ticket.get('id')}")

_ticket_merge_lock = threading.Lock()

def apply_ticket_merge(source_id: int, target_id: int, by: str) -> tuple[dict[str, Any], dict[str, Any]]:
    if not ticket_bridge.load_suggestions or not ticket_bridge.save_suggestions:
        raise ticket_merge.MergeError("Ticket bridge is not configured.")
    with _ticket_merge_lock:
        data = ticket_bridge.load_suggestions()
        source, target, previous = ticket_merge.merge(data, source_id, target_id, by)
        messages = source.setdefault("messages", [])
        notice = {
            "id": (max([m.get("id", 0) for m in messages]) if messages else 0) + 1,
            "sender_type": "admin",
            "sender_name": by,
            "message": ticket_merge.merge_notice(source, target),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        messages.append(notice)
        ticket_bridge.save_suggestions(data)

    if ticket_bridge.broadcast_dashboard:
        ticket_bridge.broadcast_dashboard()
    if ticket_bridge.broadcast_ticket_update:
        try:
            ticket_bridge.broadcast_ticket_update(source.get("id"), notice, messages, source.get("discord_id"), source.get("anonymous"))
        except Exception as ex:
            log.warning(f"[Ticket Merge] Live update failed: {ex}")
    try:
        notify_ticket_author_dm(ticket=source, event_type="message", details={"sender_name": by, "message": notice["message"]})
    except Exception as ex:
        log.warning(f"[Ticket Merge] Author DM failed: {ex}")
    _announce_ticket_merge(source, target, by)
    for t, prev in ((source, previous), (target, None)):
        try:
            update_ticket_channel_message(t, changed_by=by, prev_status=prev)
        except Exception as ex:
            log.warning(f"[Ticket Merge] Could not refresh the channel of ticket #{t.get('id')}: {ex}")
    return source, target


def _announce_ticket_merge(source: dict[str, Any], target: dict[str, Any], by: str) -> None:
    if not disnake_bot or not disnake_bot.is_ready() or not disnake_bot_loop or not disnake_bot_loop.is_running():
        return
    bot_ref = disnake_bot
    sid, tid = source.get("id"), target.get("id")
    t_title = (target.get("title") or target.get("suggestion") or target.get("description") or "")[:80]
    s_title = (source.get("title") or source.get("suggestion") or source.get("description") or "")[:80]

    async def _post(channel_id, embed: disnake.Embed) -> None:
        if not channel_id:
            return
        try:
            ch = bot_ref.get_channel(int(channel_id)) or await bot_ref.fetch_channel(int(channel_id))
            if hasattr(ch, "send"):
                await ch.send(embed=embed)  # pyright: ignore[reportAttributeAccessIssue]
        except Exception as ex:
            log.warning(f"[Ticket Merge] Could not post in channel {channel_id}: {ex}")

    async def _go() -> None:
        here = disnake.Embed(
            title=f"Ticket #{sid} merged into #{tid}",
            description=(f"{by} merged this ticket into **#{tid}**" + (f" ({t_title})" if t_title else "") + ". "
                         "Its author follows that ticket now."
                         + (f"\nContinue in <#{target['discord_channel_id']}>." if target.get("discord_channel_id") else "")),
            color=disnake.Color.dark_grey(), timestamp=datetime.now(timezone.utc))
        await _post(source.get("discord_channel_id"), here)
        there = disnake.Embed(
            title=f"Ticket #{sid} merged into this one",
            description=(f"{by} merged **#{sid}**" + (f" ({s_title})" if s_title else "") + " into this ticket. "
                         f"{len(target.get('followers', []))} member(s) follow this ticket now."),
            color=disnake.Color(0x00D1FF), timestamp=datetime.now(timezone.utc))
        desc = source.get("suggestion") or source.get("description")
        if desc:
            there.add_field(name=f"#{sid} said", value=str(desc)[:1000], inline=False)
        await _post(target.get("discord_channel_id"), there)

    try:
        asyncio.run_coroutine_threadsafe(_go(), disnake_bot_loop)
    except Exception as ex:
        log.warning(f"[Ticket Merge] Could not dispatch the Discord notices: {ex}")


async def _create_ticket_channel_in_guild_async(
    ticket: dict[str, Any],
    *,
    replay_messages: bool = False,
) -> disnake.TextChannel | None:
    global disnake_bot
    if not disnake_bot or not disnake_bot.is_ready():
        return None

    ticket_id = ticket.get("id")
    ticket_type = ticket.get("type", "suggestion")
    raw_title = ticket.get("title") or ticket.get("suggestion") or ticket.get("description") or f"ticket-{ticket_id}"

    slug = "".join(c if c.isalnum() else "-" for c in raw_title.lower()).strip("-")
    slug = "-".join(part for part in slug.split("-") if part)[:25]
    prefix = "bug" if ticket_type == "bug_report" else "ticket"
    channel_name = f"{prefix}-{ticket_id}"
    if slug:
        channel_name += f"-{slug}"
    channel_name = channel_name[:95]

    author_name = ticket.get("name", "Anonymous")
    discord_id = ticket.get("discord_id")
    discord_username = ticket.get("discord_username")
    is_anon = bool(ticket.get("anonymous"))

    target_labels = {
        "overlay": "APRM Overlay",
        "theme_creator": "Theme Creator",
        "point_graph": "Point History Graph",
        "server_checker": "Server Browser",
        "general": "General"
    }
    target = ticket.get("target") or "overlay"

    is_bug = (ticket_type == "bug_report")
    embed_color = disnake.Color.red() if is_bug else disnake.Color.blurple()
    if discord_id:
        display_name = discord_username or author_name
        author_display = f"{display_name} (<@{discord_id}>, ID: `{discord_id}`)"
        if is_anon:
            author_display += " *(Submitted anonymously to public)*"
    else:
        author_display = author_name

    bot_ref = disnake_bot
    guild_id = int(GUILD_ID)
    guild = bot_ref.get_guild(guild_id)
    if not guild:
        guild = await bot_ref.fetch_guild(guild_id)

    cat_id = int(TICKETS_CATEGORY_ID)
    category = bot_ref.get_channel(cat_id)
    if not category:
        try:
            category = await bot_ref.fetch_channel(cat_id)
        except Exception:
            category = None

    cat_obj = category if isinstance(category, disnake.CategoryChannel) else None
    ch = await guild.create_text_channel(
        name=channel_name,
        category=cat_obj,
        topic=f"Ticket #{ticket_id} ({ticket_type.upper()}) | Author: {discord_username or author_name}"
    )

    embed = disnake.Embed(
        title=f"{'Bug Report' if is_bug else 'Feature Suggestion'} #{ticket_id}: {ticket.get('title') or (ticket.get('suggestion') or '')[:50]}",
        description=(ticket.get('suggestion') or ticket.get('description') or '')[:3500],
        color=embed_color,
        timestamp=datetime.now(timezone.utc)
    )
    embed.add_field(name="Type", value="Bug Report" if is_bug else "Suggestion", inline=True)
    embed.add_field(name="Category", value=target_labels.get(target, target), inline=True)
    embed.add_field(name="Status", value=(ticket.get("status") or ("open" if is_bug else "pending")).upper(), inline=True)
    embed.add_field(name="Author", value=author_display, inline=True)
    if ticket.get("resolved_version"):
        embed.add_field(name="Release Version", value=f"`{ticket.get('resolved_version')}`", inline=True)
    ticket_media = ticket_utils.sanitize_media_urls(ticket.get("media_urls") or [])
    if ticket_media:
        embed.add_field(name="Attached Media URLs", value="\n".join(ticket_media)[:1024], inline=False)
        first_img = next((u for u in ticket_media if ticket_utils.is_embeddable_image_url(u)), None)
        if first_img:
            embed.set_image(url=first_img)
    if ticket.get("admin_comment"):
        comment_by = ticket.get("comment_by") or "Administrator"
        embed.add_field(name="Admin Note", value=f"**[{comment_by}]**:\n{ticket.get('admin_comment')}"[:1024], inline=False)
    embed.add_field(
        name="Admin Replies",
        value=(
            "Type any message in this channel to reply directly to the ticket author (your message will be forwarded and cleaned up by the bot). "
            "Start a message with `//` for internal staff notes that will not be sent to the author. "
            "Author replies from the website or bot DMs appear here in real time."
        ),
        inline=False,
    )
    embed.set_footer(text=f"RBWR Utility Ticket #{ticket_id}")

    main_msg = await ch.send(embed=embed)
    panel_msg = None
    try:
        panel_embed, panel_view = build_ticket_panel(
            ticket_id=ticket_id,  # pyright: ignore[reportArgumentType]
            ticket_type=ticket_type,
            current_status=ticket.get("status") or ("open" if is_bug else "pending"),
            admin_comment=ticket.get("admin_comment")
        )
        panel_msg = await ch.send(embed=panel_embed, view=panel_view)
    except Exception as panel_err:
        log.warning(f"[Disnake Channel] Failed to send ticket panel: {panel_err}", exc_info=True)

    replayed_msg_ids: dict[int, str] = {}
    stored_messages = list(ticket.get("messages") or [])
    if replay_messages and stored_messages:
        try:
            restore_embed = disnake.Embed(
                title=f"Ticket #{ticket_id} Channel Recreated",
                description=f"A new message arrived after this channel was closed. Replaying **{len(stored_messages)}** message(s) in chronological order.",
                color=disnake.Color(0x00D1FF),
                timestamp=datetime.now(timezone.utc),
            )
            await ch.send(embed=restore_embed)
        except Exception as re_err:
            log.warning(f"[Disnake Channel] Failed to send restoration notice: {re_err}")

        for m in stored_messages:
            try:
                m_text = str(m.get("message") or "").strip()
                m_sender = str(m.get("sender_name") or ("Administrator" if m.get("sender_type") == "admin" else "Ticket Author"))
                m_type = str(m.get("sender_type") or "author")
                m_source = m.get("source")
                m_ts = m.get("timestamp")
                chunks = _format_ticket_reply_chunks(
                    m_text,
                    sender_name=m_sender,
                    sender_type=m_type,
                    source=m_source,
                    timestamp=m_ts,
                )
                last_sent_id = None
                for chunk in chunks:
                    sent_m = await ch.send(content=chunk)
                    last_sent_id = str(sent_m.id)
                if last_sent_id and m.get("id") is not None:
                    replayed_msg_ids[int(m["id"])] = last_sent_id
            except Exception as replay_err:
                log.warning(f"[Disnake Channel] Failed to replay message #{m.get('id')} for ticket #{ticket_id}: {replay_err}")

    if ticket_bridge.load_suggestions and ticket_bridge.save_suggestions:
        try:
            data = ticket_bridge.load_suggestions()
            for s in data.get("suggestions", []):
                if s.get("id") == ticket_id:
                    s["discord_channel_id"] = str(ch.id)
                    s["discord_message_id"] = str(main_msg.id)
                    if panel_msg:
                        s["panel_message_id"] = str(panel_msg.id)
                    s["channel_closed"] = False
                    if replay_messages and s.get("archived"):
                        s["archived"] = False
                        s["reopened_at"] = datetime.now(timezone.utc).isoformat()
                    if replayed_msg_ids:
                        for m in s.get("messages", []):
                            mid = m.get("id")
                            if mid is not None and int(mid) in replayed_msg_ids:
                                m["discord_message_id"] = replayed_msg_ids[int(mid)]
                    break
            ticket_bridge.save_suggestions(data)
            if ticket_bridge.broadcast_dashboard:
                ticket_bridge.broadcast_dashboard()
        except Exception as e:
            log.warning(f"[Disnake Channel] Failed to save channel/message IDs to suggestions: {e}")

    log.info(f"[Disnake Channel] Created Discord channel #{channel_name} ({ch.id}) for ticket #{ticket_id} (replay={replay_messages}, messages={len(replayed_msg_ids)})")
    return ch


async def _ensure_ticket_channel_async(
    ticket_id: int,
    *,
    replay_if_recreated: bool = True,
) -> tuple[disnake.TextChannel | None, bool]:
    global disnake_bot
    if not disnake_bot or not disnake_bot.is_ready() or not ticket_bridge.load_suggestions:
        return None, False

    lock = _get_ticket_channel_lock(int(ticket_id))
    async with lock:
        data = ticket_bridge.load_suggestions()
        ticket = next((s for s in data.get("suggestions", []) if s.get("id") == ticket_id), None)
        if not ticket:
            return None, False

        existing_ch_id = ticket.get("discord_channel_id")
        if existing_ch_id:
            try:
                ch = disnake_bot.get_channel(int(existing_ch_id))
                if not ch:
                    ch = await disnake_bot.fetch_channel(int(existing_ch_id))
                if ch and isinstance(ch, disnake.TextChannel):
                    return ch, False
            except disnake.NotFound:
                log.info(f"[Disnake Channel] Ticket #{ticket_id} channel {existing_ch_id} no longer exists; recreating.")
            except Exception as ex:
                log.warning(f"[Disnake Channel] Could not verify channel {existing_ch_id} for ticket #{ticket_id}: {ex}")

        ch = await _create_ticket_channel_in_guild_async(ticket, replay_messages=replay_if_recreated)
        return ch, bool(ch is not None)


async def _close_ticket_channel_async(
    ticket_id: int,
    closed_by: str = "Administrator",
    archive: bool = True,
    new_status: str | None = None,
    resolved_version: str | None = None,
    send_transcript_dm: bool = True,
) -> tuple[bool, str]:
    global disnake_bot
    if not ticket_bridge.load_suggestions or not ticket_bridge.save_suggestions:
        return False, "Ticket bridge is not configured."

    lock = _get_ticket_channel_lock(int(ticket_id))
    async with lock:
        data = ticket_bridge.load_suggestions()
        target = next((s for s in data.get("suggestions", []) if s.get("id") == ticket_id), None)
        if not target:
            return False, f"Ticket #{ticket_id} not found."

        ch_id = target.get("discord_channel_id")
        now_iso = datetime.now(timezone.utc).isoformat()
        target["channel_closed"] = True
        target["channel_closed_at"] = now_iso
        target["channel_closed_by"] = closed_by
        target["discord_channel_id"] = None
        target["discord_message_id"] = None
        target["panel_message_id"] = None
        if archive:
            target["archived"] = True
            target["archived_at"] = now_iso
            target["archived_by"] = closed_by
        if new_status:
            target["status"] = new_status
            target["status_updated_at"] = now_iso
        if resolved_version is not None:
            target["resolved_version"] = resolved_version.strip()[:64]

        ticket_snapshot = dict(target)
        ticket_bridge.save_suggestions(data)
        if ticket_bridge.broadcast_dashboard:
            ticket_bridge.broadcast_dashboard()

        if send_transcript_dm and disnake_bot and disnake_bot.is_ready():
            author_did = str(ticket_snapshot.get("discord_id") or "").strip()
            if author_did.isdigit():
                try:
                    uid = int(author_did)
                    recipient = disnake_bot.get_user(uid)
                    if not recipient and hasattr(disnake_bot, "fetch_user"):
                        recipient = await disnake_bot.fetch_user(uid)
                    if recipient:
                        transcript_txt = ticket_utils.generate_ticket_transcript_txt(ticket_snapshot)
                        t_file = disnake.File(
                            io.BytesIO(transcript_txt.encode("utf-8")),
                            filename=f"ticket-{ticket_id}-transcript.txt",
                        )
                        is_bug = ticket_snapshot.get("type") == "bug_report"
                        type_label = "Bug Report" if is_bug else "Suggestion"
                        close_embed = disnake.Embed(
                            title=f"{type_label} #{ticket_id} Closed & Archived",
                            description=(
                                f"Your {type_label.lower()} **#{ticket_id}** has been closed by **{closed_by}**.\n"
                                "A full copy of the conversation transcript is attached below. "
                                "If you ever need to follow up, simply reply on the website or to this DM and the ticket will reopen automatically."
                            ),
                            color=disnake.Color.dark_grey(),
                            timestamp=datetime.now(timezone.utc),
                        )
                        if ticket_snapshot.get("resolved_version"):
                            close_embed.add_field(name="Release Version", value=f"`{ticket_snapshot['resolved_version']}`", inline=True)
                        close_embed.add_field(name="Status", value=f"`{str(ticket_snapshot.get('status') or 'closed').upper()}`", inline=True)
                        close_embed.set_footer(text=f"RBWR Utility Ticket #{ticket_id} • rbwr.hotment.dev/tickets")
                        await recipient.send(embed=close_embed, file=t_file)
                except disnake.Forbidden:
                    log.info(f"[Ticket Close] Could not DM transcript for ticket #{ticket_id}: user DMs disabled.")
                except Exception as dm_err:
                    log.warning(f"[Ticket Close] Transcript DM failed for ticket #{ticket_id}: {dm_err}")

        deleted_channel = False
        if ch_id and disnake_bot and disnake_bot.is_ready():
            try:
                ch = disnake_bot.get_channel(int(ch_id))
                if not ch:
                    ch = await disnake_bot.fetch_channel(int(ch_id))
                if ch and isinstance(ch, disnake.TextChannel):
                    await ch.delete(reason=f"Ticket #{ticket_id} closed by {closed_by}")
                    deleted_channel = True
            except disnake.NotFound:
                deleted_channel = True
            except Exception as del_err:
                log.warning(f"[Ticket Close] Failed to delete channel {ch_id} for ticket #{ticket_id}: {del_err}")
                return False, f"Ticket updated, but failed to delete Discord channel: {del_err}"

        log.info(f"[Ticket Close] Closed ticket #{ticket_id} (archive={archive}, deleted_channel={deleted_channel}) by {closed_by}")
        return True, f"Ticket #{ticket_id} closed."


def close_discord_ticket_channel(
    ticket_id: int,
    closed_by: str = "Administrator",
    archive: bool = True,
    new_status: str | None = None,
) -> tuple[bool, str]:
    global disnake_bot, disnake_bot_loop
    if not disnake_bot or not disnake_bot.is_ready() or not disnake_bot_loop or not disnake_bot_loop.is_running():
        return False, "Discord bot is not connected."
    try:
        fut = asyncio.run_coroutine_threadsafe(
            _close_ticket_channel_async(ticket_id, closed_by=closed_by, archive=archive, new_status=new_status),
            disnake_bot_loop,
        )
        return fut.result(timeout=10)
    except Exception as ex:
        log.warning(f"[Ticket Close] Sync bridge error closing ticket #{ticket_id}: {ex}")
        return False, str(ex)


def create_discord_ticket_channel(ticket: dict[str, Any]) -> str | None:
    global disnake_bot, disnake_bot_loop
    if not disnake_bot or not disnake_bot.is_ready() or not disnake_bot_loop or not disnake_bot_loop.is_running():
        log.warning("[Disnake Channel] Disnake bot is not ready; cannot create ticket channel.")
        return None

    try:
        future = asyncio.run_coroutine_threadsafe(
            _create_ticket_channel_in_guild_async(ticket, replay_messages=False),
            disnake_bot_loop,
        )
        ch = future.result(timeout=12)
        return str(ch.id) if ch else None
    except Exception as ex:
        log.error(f"[Disnake Channel] Error creating channel: {ex}", exc_info=True)
        report_error_to_discord("Ticket Bridge (create_discord_ticket_channel)", ex, context_info={"Ticket ID": ticket.get("id"), "Type": ticket.get("type")})
        return None


def forward_or_recreate_ticket_reply_to_discord(
    ticket_id: int,
    message_text: str,
    sender_name: str,
    is_admin: bool,
    source: str = "web",
    discussion_thread_id: str | None = None,
) -> str | None:
    """
    Ensures the ticket has a live Discord channel (recreating it and replaying all messages
    if it was previously closed/deleted). If the channel already existed, sends just this reply.
    """
    global disnake_bot, disnake_bot_loop
    if not disnake_bot or not disnake_bot.is_ready() or not disnake_bot_loop or not disnake_bot_loop.is_running():
        return None

    sender_type = "admin" if is_admin else "author"
    bot_ref = disnake_bot

    async def _run_async():
        last_id = None
        ch, recreated = await _ensure_ticket_channel_async(int(ticket_id), replay_if_recreated=True)
        if ch and not recreated:
            chunks = _format_ticket_reply_chunks(
                message_text,
                sender_name=sender_name,
                sender_type=sender_type,
                source=source,
            )
            for chunk in chunks:
                sent = await ch.send(content=chunk)
                last_id = str(sent.id)

        if discussion_thread_id:
            try:
                disc_ch = bot_ref.get_channel(int(discussion_thread_id)) or await bot_ref.fetch_channel(int(discussion_thread_id))
                if disc_ch and isinstance(disc_ch, (disnake.TextChannel, disnake.Thread)):
                    chunks = _format_ticket_reply_chunks(
                        message_text,
                        sender_name=sender_name,
                        sender_type=sender_type,
                        source=source,
                    )
                    for chunk in chunks:
                        sent = await disc_ch.send(content=chunk)
                        if not last_id:
                            last_id = str(sent.id)
            except Exception as disc_err:
                log.warning(f"[Disnake Forward] Discussion thread {discussion_thread_id} send failed: {disc_err}")
        return last_id

    try:
        fut = asyncio.run_coroutine_threadsafe(_run_async(), disnake_bot_loop)
        return fut.result(timeout=20)
    except Exception as ex:
        log.warning(f"[Disnake Forward] Failed to forward/recreate ticket #{ticket_id}: {ex}")
        return None

def forward_ticket_reply_to_discord(
    channel_id: str | list[str],
    message_text: str,
    sender_name: str,
    is_admin: bool,
) -> str | None:
    global disnake_bot, disnake_bot_loop
    if not disnake_bot or not disnake_bot.is_ready() or not disnake_bot_loop or not disnake_bot_loop.is_running():
        return None

    sender_label = "Administrator" if is_admin else "Ticket Author"
    content = f"**[{sender_label}] {sender_name}**:\n{message_text}"
    bot_ref = disnake_bot

    c_list = [channel_id] if isinstance(channel_id, str) else list(channel_id)
    c_list = [str(c) for c in c_list if c]

    async def _send_fwd_async():
        last_id = None
        for ch_id in c_list:
            try:
                ch = bot_ref.get_channel(int(ch_id))
                if not ch:
                    ch = await bot_ref.fetch_channel(int(ch_id))

                if not ch or not hasattr(ch, "send") or not isinstance(ch, (disnake.TextChannel, disnake.Thread)):
                    continue

                sent = await ch.send(content=content)
                last_id = str(sent.id)
            except Exception as e:
                log.warning(f"[Disnake Forward] Channel {ch_id} send failed: {e}")
        return last_id

    try:
        fut = asyncio.run_coroutine_threadsafe(_send_fwd_async(), disnake_bot_loop)
        return fut.result(timeout=8)
    except Exception as ex:
        log.warning(f"[Disnake Forward] Failed to forward message to Discord: {ex}")
        return None

def edit_ticket_reply_in_discord(
    channel_ids: str | list[str],
    discord_message_id: str,
    message_text: str,
    sender_name: str,
    is_admin: bool,
) -> bool:
    global disnake_bot, disnake_bot_loop
    if not disnake_bot or not disnake_bot.is_ready() or not disnake_bot_loop or not disnake_bot_loop.is_running():
        return False
    if not discord_message_id:
        return False

    c_list = [channel_ids] if isinstance(channel_ids, str) else list(channel_ids)
    c_list = [str(c) for c in c_list if c]

    sender_label = "Administrator" if is_admin else "Ticket Author"
    new_content = f"**[{sender_label}] {sender_name}**:\n{message_text}"
    bot_ref = disnake_bot
    msg_id_int = int(discord_message_id)

    async def _edit_fwd_async():
        edited_any = False
        for ch_id in c_list:
            try:
                ch = bot_ref.get_channel(int(ch_id))
                if not ch:
                    ch = await bot_ref.fetch_channel(int(ch_id))
                if not ch or not hasattr(ch, "fetch_message") or not isinstance(ch, (disnake.TextChannel, disnake.Thread)):
                    continue
                try:
                    target_msg = await ch.fetch_message(msg_id_int)
                    if target_msg and bot_ref.user and target_msg.author.id == bot_ref.user.id:
                        await target_msg.edit(content=new_content)
                        log.info(f"[Disnake Edit] Successfully edited bot message {discord_message_id} in channel {ch_id}")
                        edited_any = True
                except disnake.NotFound:
                    continue
                except Exception as msg_err:
                    log.warning(f"[Disnake Edit] Error editing message in {ch_id}: {msg_err}")
            except Exception as ch_err:
                log.warning(f"[Disnake Edit] Error accessing channel {ch_id}: {ch_err}")
        return edited_any

    try:
        fut = asyncio.run_coroutine_threadsafe(_edit_fwd_async(), disnake_bot_loop)
        return fut.result(timeout=8)
    except Exception as ex:
        log.warning(f"[Disnake Edit] Failed to edit message in Discord: {ex}")
        return False

def delete_ticket_reply_in_discord(
    channel_ids: str | list[str],
    discord_message_id: str,
) -> bool:
    global disnake_bot, disnake_bot_loop
    if not disnake_bot or not disnake_bot.is_ready() or not disnake_bot_loop or not disnake_bot_loop.is_running():
        return False
    if not discord_message_id:
        return False

    c_list = [channel_ids] if isinstance(channel_ids, str) else list(channel_ids)
    c_list = [str(c) for c in c_list if c]

    bot_ref = disnake_bot
    msg_id_int = int(discord_message_id)

    async def _delete_fwd_async():
        deleted_any = False
        for ch_id in c_list:
            try:
                ch = bot_ref.get_channel(int(ch_id))
                if not ch:
                    ch = await bot_ref.fetch_channel(int(ch_id))
                if not ch or not hasattr(ch, "fetch_message") or not isinstance(ch, (disnake.TextChannel, disnake.Thread)):
                    continue
                try:
                    target_msg = await ch.fetch_message(msg_id_int)
                    if target_msg:
                        await target_msg.delete()
                        log.info(f"[Disnake Delete] Successfully deleted message {discord_message_id} in channel {ch_id}")
                        deleted_any = True
                except disnake.NotFound:
                    continue
                except Exception as msg_err:
                    log.warning(f"[Disnake Delete] Error deleting message in {ch_id}: {msg_err}")
            except Exception as ch_err:
                log.warning(f"[Disnake Delete] Error accessing channel {ch_id}: {ch_err}")
        return deleted_any

    try:
        fut = asyncio.run_coroutine_threadsafe(_delete_fwd_async(), disnake_bot_loop)
        return fut.result(timeout=8)
    except Exception as ex:
        log.warning(f"[Disnake Delete] Failed to delete message in Discord: {ex}")
        return False

def start_bot_thread(
    load_suggestions: Callable[[], dict[str, Any]] | None = None,
    save_suggestions: Callable[[dict[str, Any]], None] | None = None,
    load_admins: Callable[[], dict[str, Any]] | None = None,
    is_website_admin: Callable[[str], bool] | None = None,
    broadcast_dashboard: Callable[[], None] | None = None,
    broadcast_ticket_update: Callable[..., None] | None = None,
    get_servers_data: Callable[[bool], dict[str, Any]] | None = None,
    token: str | None = None,
    is_any_website_admin: Callable[[str], bool] | None = None,
) -> threading.Thread | None:
    """
    Spawns the Disnake Discord bot in a background daemon thread, wiring the ticket bridge callbacks.
    """
    configure_ticket_bridge(
        load_suggestions=load_suggestions,
        save_suggestions=save_suggestions,
        load_admins=load_admins,
        is_website_admin=is_website_admin,
        broadcast_dashboard=broadcast_dashboard,
        broadcast_ticket_update=broadcast_ticket_update,
        is_any_website_admin=is_any_website_admin,
    )

    bot_token = token or TOKEN or os.getenv("DISCORD_BOT_TOKEN", "").strip()
    if not bot_token:
        log.warning("[Disnake Bot] DISCORD_BOT_TOKEN is not configured; Disnake bot is disabled.")
        return None

    def _worker():
        global disnake_bot, disnake_bot_loop
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        disnake_bot_loop = loop

        bot = create_bot_instance(data_supplier=get_servers_data)
        disnake_bot = bot

        try:
            loop.run_until_complete(bot.start(bot_token))
        except disnake.errors.PrivilegedIntentsRequired:
            log.warning("[Disnake Bot] Privileged intents (Message Content / Server Members) are disabled in Discord Developer Portal. Retrying with basic intents...")
            try:
                intents = disnake.Intents.default()
                intents.message_content = False
                intents.guilds = True
                intents.members = False
                bot = commands.InteractionBot(
                    intents=intents,
                    test_guilds=None,
                    default_install_types=disnake.ApplicationInstallTypes.all(),
                    default_contexts=disnake.InteractionContextTypes.all(),
                )
                bot.rbwr = RBWRClient(data_supplier=get_servers_data)  # pyright: ignore[reportAttributeAccessIssue]
                register_bot_events_and_commands(bot)
                disnake_bot = bot
                loop.run_until_complete(bot.start(bot_token))
            except Exception as retry_err:
                log.error(f"[Disnake Bot] Fallback start failed: {retry_err}")
                report_error_to_discord("Bot Fallback Startup", retry_err, context_info={"Intents": "Basic fallback"})
        except Exception as e:
            log.error(f"[Disnake Bot] Bot encountered error: {e}", exc_info=True)
            report_error_to_discord("Bot Daemon Thread", e, context_info={"Thread": "DisnakeBotThread"})

    thread = threading.Thread(target=_worker, daemon=True, name="DisnakeBotThread")
    thread.start()
    return thread

if __name__ == "__main__":
    bot_token = TOKEN or os.getenv("DISCORD_BOT_TOKEN", "").strip()
    if not bot_token:
        log.error("DISCORD_BOT_TOKEN is not set in environment or .env file.")
        exit(1)

    try:
        standalone_bot = create_bot_instance()
        disnake_bot = standalone_bot
        standalone_bot.run(bot_token)
    except Exception as e:
        log.critical(f"Bot terminated with fatal error: {e}", exc_info=True)
        report_error_to_discord("Bot Standalone Process", e)
        raise