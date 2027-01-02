from __future__ import annotations

import ctypes
import gc
import gzip
import ipaddress
import json
import logging
import math
import os
import re
import sys
import threading
import time
import tracemalloc
from collections import OrderedDict
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Callable, Dict, Optional

import requests
from dotenv import load_dotenv

try:
    import orjson
except ImportError:
    orjson = None

_BASE_DIR = os.path.dirname(os.path.abspath(__file__))
_WORKSPACE_ROOT = os.path.abspath(os.path.join(_BASE_DIR, ".."))
if _WORKSPACE_ROOT not in sys.path:
    sys.path.insert(0, _WORKSPACE_ROOT)
if _BASE_DIR not in sys.path:
    sys.path.insert(0, _BASE_DIR)

try:
    from server.scoring import calculate_server_top_score
    from server.calculator import (
        calculate_reactor_metrics,
        estimate_next_recirc_for_unit,
        extract_unit_recirc_history,
    )
    from server.fuel import (
        approximate_fuel_from_snapshots,
        calculate_u1_fuel_level,
        calculate_u2_fuel_level,
        evaluate_server_fuel,
        resolve_unit_name,
    )
except ImportError:
    from scoring import calculate_server_top_score
    from calculator import (
        calculate_reactor_metrics,
        estimate_next_recirc_for_unit,
        extract_unit_recirc_history,
    )
    from fuel import (
        approximate_fuel_from_snapshots,
        calculate_u1_fuel_level,
        calculate_u2_fuel_level,
        evaluate_server_fuel,
        resolve_unit_name,
    )

BASE_DIR = _BASE_DIR
DATA_DIR = os.path.join(BASE_DIR, "data")
ARCHIVES_DIR = os.path.join(DATA_DIR, "archives")
ARCHIVES_META_FILE = os.path.join(DATA_DIR, "archives_meta.json")
ARCHIVES_INDEX_FILE = os.path.join(DATA_DIR, "archives_index.json")
PERSISTENT_SERVERS_FILE = os.path.join(DATA_DIR, "persistent_servers.json")
SUGGESTIONS_FILE = os.path.join(BASE_DIR, "suggestions.json")
LATEST_SERVERS_CACHE_FILE = "latest_servers.json"
ENV_FILE = os.path.join(BASE_DIR, ".env")

os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(ARCHIVES_DIR, exist_ok=True)
load_dotenv(ENV_FILE)
load_dotenv()

logger = logging.getLogger("rbwr.core")

SERVER_START_TIME = time.time()

def _json_dumps(obj: Any) -> bytes:
    if orjson:
        try:
            return orjson.dumps(obj)
        except Exception:
            pass
    return json.dumps(obj).encode("utf-8")

def _json_loads(b: Any) -> Any:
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

_github_version_cache: dict[str, Any] = {"data": None, "timestamp": 0.0}
_github_version_lock = threading.Lock()
GITHUB_RELEASE_CACHE_TTL = 300

def get_github_latest_release(force_refresh: bool = False) -> dict:
    """Fetch the latest RBWR-Utility release metadata from GitHub with caching."""
    now = time.time()
    with _github_version_lock:
        if not force_refresh and _github_version_cache["data"] and (now - _github_version_cache["timestamp"] < GITHUB_RELEASE_CACHE_TTL):
            return _github_version_cache["data"]

    headers = {"User-Agent": "RBWR-Utility-Server/2.0"}
    try:
        r = requests.get(
            "https://api.github.com/repos/Hotment/RBWR-Utility/releases/latest",
            headers=headers,
            timeout=5,
        )
        if r.status_code == 200:
            rel = r.json()
            tag_name = rel.get("tag_name", "")
            version = tag_name.lstrip("vV") if tag_name else "unknown"
            published_at = rel.get("published_at", "")
            release_date = published_at.split("T")[0] if published_at else datetime.now(timezone.utc).strftime("%Y-%m-%d")
            body_content = (rel.get("body", "") or "No release notes available.").replace("\r\n", "\n")
            html_url = rel.get("html_url", "https://github.com/Hotment/RBWR-Utility/releases/latest")

            assets = []
            download_url = html_url
            for a in rel.get("assets", []):
                assets.append({
                    "name": a.get("name"),
                    "size": a.get("size"),
                    "download_url": a.get("browser_download_url"),
                })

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

            result = {
                "version": version,
                "tag_name": tag_name,
                "name": rel.get("name", f"Release {version}"),
                "release_date": release_date,
                "published_at": published_at,
                "notes": body_content,
                "html_url": html_url,
                "download_url": download_url,
                "assets": assets,
            }
            with _github_version_lock:
                _github_version_cache["data"] = result
                _github_version_cache["timestamp"] = now
            return result
    except Exception as e:
        logger.warning(f"Error fetching latest release from GitHub: {e}")

    with _github_version_lock:
        if _github_version_cache["data"]:
            return _github_version_cache["data"]

    return {
        "version": "2.0.5",
        "tag_name": "v2.0.5",
        "name": "Version 2.0.5",
        "release_date": "2026-09-23",
        "published_at": "2026-09-23T23:15:33Z",
        "notes": "No release notes available.",
        "html_url": "https://github.com/Hotment/RBWR-Utility/releases/latest",
        "download_url": "https://github.com/Hotment/RBWR-Utility/releases/latest",
        "assets": [],
    }

CREATOR_TAG_PREFIX = "theme-creator-v"
_github_creator_cache: dict[str, Any] = {"version": None, "timestamp": 0.0}


def get_github_latest_creator_version(force_refresh: bool = False) -> str | None:
    """Latest Theme Creator version from GitHub (newest non-draft, non-prerelease theme-creator-v* tag).

    Theme Creator releases are published as non-latest, so /releases/latest always points at the overlay.
    """
    now = time.time()
    with _github_version_lock:
        if not force_refresh and _github_creator_cache["version"] and (now - _github_creator_cache["timestamp"] < GITHUB_RELEASE_CACHE_TTL):
            return _github_creator_cache["version"]

    try:
        r = requests.get(
            "https://api.github.com/repos/Hotment/RBWR-Utility/releases?per_page=30",
            headers={"User-Agent": "RBWR-Utility-Server/2.0", "Accept": "application/vnd.github+json"},
            timeout=5,
        )
        if r.status_code == 200:
            for rel in r.json():
                if rel.get("draft") or rel.get("prerelease"):
                    continue
                tag = (rel.get("tag_name") or "").strip()
                if not tag.lower().startswith(CREATOR_TAG_PREFIX):
                    continue
                version = tag[len(CREATOR_TAG_PREFIX):].strip()
                if version:
                    with _github_version_lock:
                        _github_creator_cache["version"] = version
                        _github_creator_cache["timestamp"] = now
                    return version
    except Exception as e:
        logger.warning(f"Error fetching latest Theme Creator release from GitHub: {e}")

    with _github_version_lock:
        return _github_creator_cache["version"]


def load_suggestions() -> dict:
    if not os.path.exists(SUGGESTIONS_FILE):
        return {"suggestions": []}
    with open(SUGGESTIONS_FILE, "r", encoding="utf-8") as f:
        try:
            return json.load(f)
        except Exception:
            return {"suggestions": []}

def save_suggestions(data: dict) -> None:
    with open(SUGGESTIONS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4)

def get_public_tickets(is_admin: bool = False, current_discord_id: Optional[str] = None) -> list[dict]:
    data = load_suggestions()
    suggestions = data.get("suggestions", [])
    public_list = []

    for s in sorted(suggestions, key=lambda x: x.get("timestamp", ""), reverse=True):
        if s.get("hidden"):
            continue
        if s.get("archived") and not is_admin:
            continue
        is_anon = bool(s.get("anonymous")) or (s.get("name") or "").lower() == "anonymous"
        pub_name = "Anonymous" if is_anon else (s.get("name") or "Anonymous")
        pub_avatar = None if is_anon else s.get("discord_avatar")
        raw_text = s.get("suggestion") or s.get("description", "")

        ticket_discord_id = str(s.get("discord_id") or "")
        followers = s.get("followers") or []
        follower_ids = {str(f.get("discord_id") or "") for f in followers if isinstance(f, dict) and f.get("discord_id")}
        is_author = bool(current_discord_id and ticket_discord_id and str(current_discord_id) == ticket_discord_id)
        is_follower = bool(current_discord_id and str(current_discord_id) in follower_ids)

        can_view_conversation = is_admin or is_author or is_follower
        ticket_messages = s.get("messages", []) if can_view_conversation else []
        messages_count = len(s.get("messages", [])) if can_view_conversation else 0
        raw_upvotes = [str(u) for u in (s.get("upvotes") or []) if u]
        upvote_set = set(raw_upvotes)
        user_upvoted = bool(current_discord_id and str(current_discord_id) in upvote_set)

        public_list.append({
            "id": s.get("id"),
            "type": s.get("type", "suggestion"),
            "title": s.get("title", ""),
            "name": pub_name,
            "suggestion": raw_text,
            "description": raw_text,
            "timestamp": s.get("timestamp", ""),
            "status": s.get("status", "pending"),
            "status_updated_at": s.get("status_updated_at") or "",
            "resolved_version": s.get("resolved_version") or "",
            "media_urls": list(s.get("media_urls") or []),
            "upvote_count": len(upvote_set),
            "user_upvoted": user_upvoted,
            "admin_comment": s.get("admin_comment", ""),
            "comment_by": s.get("comment_by", ""),
            "comment_timestamp": s.get("comment_timestamp", ""),
            "target": s.get("target") or ("server_checker" if s.get("is_server_checker") else "overlay"),
            "is_server_checker": s.get("target") == "server_checker" or bool(s.get("is_server_checker")),
            "anonymous": is_anon,
            "discord_avatar": pub_avatar,
            "discord_id": None if is_anon else (s.get("discord_id") or ""),
            "discord_username": None if is_anon else (s.get("discord_username") or ""),
            "is_discord_user": bool(s.get("discord_id")) and not is_anon,
            "has_private_chat": bool(s.get("discord_id")),
            "can_view_conversation": can_view_conversation,
            "is_author": is_author,
            "is_follower": is_follower,
            "messages": ticket_messages,
            "messages_count": messages_count,
            "merged_into": s.get("merged_into"),
            "merged_from": s.get("merged_from", []),
            "archived": bool(s.get("archived", False)),
            "archived_at": s.get("archived_at") or "",
            "channel_closed": bool(s.get("channel_closed", False)),
        })
    return public_list

SERVER_CHECKER_PURGE_KEYS = [
    "APRM Setpoint",
    "AutoPressure",
    "BusA",
    "BusB",
    "BypassTurbineAutoTrip",
    "DCBus",
    "Demand Time Left",
    "DieselRPM",
    "DoAutoScramU1",
    "DiffPressure",
    "Disk Ruptured",
    "DoAutoScramU2",
    "Fuel Burn (default 0.54)",
    "NextDemandU1",
    "NextDemandU2",
    "RPS Trip State B",
    "RPS Trip State A",
    "Startup XFMR",
    "StartupUnit1",
    "StartupUnit2",
    "TotalPowerGenerated",
    "Turbine RPM",
    "Vibrations",
]

SERVER_CHECKER_FIELD_PRECISION = {
    "APRM": None,
    "RTP": None,
    "Xenon": None,
    "Iodine": None,
    "FWP1 Temp": 4,
    "FWP2 Temp": 4,
    "Recirc1": 3,
    "Recirc2": 3,
    "CasingTemperature": 4,
    "PradDoSieci": 0,
    "Output (MW)": 0,
    "Reactor Temp": 4,
    "EstimatedFuel": 2,
}

def load_persistent_servers() -> dict:
    if not os.path.exists(PERSISTENT_SERVERS_FILE):
        return {"persistent": {}}
    try:
        with open(PERSISTENT_SERVERS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"persistent": {}}

def save_persistent_servers(data: dict) -> None:
    os.makedirs(os.path.dirname(PERSISTENT_SERVERS_FILE), exist_ok=True)
    with open(PERSISTENT_SERVERS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4)

_sc_lock = threading.RLock()
_sc_latest_data: dict[str, Any] = {}
_sc_server_meta: dict[str, dict] = {}

def safe_dict_items(d: Any, max_retries: int = 3) -> list[tuple[Any, Any]]:
    if not isinstance(d, dict):
        return []
    for attempt in range(max_retries):
        try:
            return list(d.items())
        except RuntimeError:
            if attempt == max_retries - 1:
                try:
                    keys = list(d.keys())
                    return [(k, d[k]) for k in keys if k in d]
                except Exception:
                    return []
            time.sleep(0.005)
    return []

def safe_dict_keys(d: Any, max_retries: int = 3) -> list[Any]:
    if not isinstance(d, dict):
        return []
    for attempt in range(max_retries):
        try:
            return list(d.keys())
        except RuntimeError:
            if attempt == max_retries - 1:
                return []
            time.sleep(0.005)
    return []

def safe_dict_values(d: Any, max_retries: int = 3) -> list[Any]:
    if not isinstance(d, dict):
        return []
    for attempt in range(max_retries):
        try:
            return list(d.values())
        except RuntimeError:
            if attempt == max_retries - 1:
                return []
            time.sleep(0.005)
    return []

def safe_float(val: Any, default: Any = 0.0) -> Any:
    if val is None or isinstance(val, (bool, dict, list, tuple, set)):
        return default
    if isinstance(val, (int, float)):
        return float(val)
    try:
        return float(val)
    except (ValueError, TypeError):
        return default

def safe_demand_numeric(val: Any) -> float | None:
    if val is None or isinstance(val, (bool, dict, list, tuple, set)):
        return None
    try:
        return float(val)
    except (ValueError, TypeError):
        return None

def format_demand_value(val: Any) -> str:
    if val is None or isinstance(val, (bool, dict, list, tuple, set)):
        return "N/A"
    try:
        v = float(val)
    except (ValueError, TypeError):
        return "N/A"

    if v == -5:
        return "Fire Drill"
    if v == -4:
        return "Evac"
    if v == -3:
        return "RST"
    if v == -2:
        return "LOOP"
    if v == -1:
        return "Maint"
    if v.is_integer():
        return f"{int(v)} MW"
    return f"{v:.2f} MW"

def format_total_demand(u1: Any, u2: Any) -> str:
    v1 = safe_demand_numeric(u1)
    v2 = safe_demand_numeric(u2)

    if v1 is None and v2 is None:
        return "N/A"
    if v1 is None:
        return format_demand_value(v2)
    if v2 is None:
        return format_demand_value(v1)

    is_u1_special = v1 < 0
    is_u2_special = v2 < 0

    if is_u1_special and is_u2_special:
        lbl1 = format_demand_value(v1)
        lbl2 = format_demand_value(v2)
        return lbl1 if lbl1 == lbl2 else f"{lbl1} / {lbl2}"
    if is_u1_special or is_u2_special:
        return f"{format_demand_value(v1)} (U1) | {format_demand_value(v2)} (U2)"
    total = v1 + v2
    return f"{int(total)} MW" if total.is_integer() else f"{total:.2f} MW"

def sync_cross_process_caches() -> None:
    """Refresh in-memory server_meta from disk when modified by another process."""
    global _sc_server_meta
    meta_disk = get_sc_data("server_meta.json")
    if isinstance(meta_disk, dict) and meta_disk and len(meta_disk) != len(_sc_server_meta):
        _sc_server_meta = dict(meta_disk)

def get_latest_servers_data() -> dict[str, Any]:
    """Return latest raw upstream payload, falling back to the shared disk cache across processes."""
    global _sc_latest_data
    disk_latest = get_sc_data(LATEST_SERVERS_CACHE_FILE)
    if isinstance(disk_latest, dict) and disk_latest.get("data", {}).get("servers"):
        _sc_latest_data = disk_latest
    return _sc_latest_data

def _extract_explicit_is_private(obj: Any) -> Optional[bool]:
    if not isinstance(obj, dict):
        return None
    if "isPrivate" in obj and obj["isPrivate"] is not None:
        return bool(obj["isPrivate"])
    if "IsPrivate" in obj and obj["IsPrivate"] is not None:
        return bool(obj["IsPrivate"])
    if "is_private" in obj and obj["is_private"] is not None:
        return bool(obj["is_private"])
    return None

def get_server_visibility(job_id: str, snapshots: Any = None, latest_state: Any = None, is_active: bool = False) -> bool:
    explicit_latest = _extract_explicit_is_private(latest_state)
    if explicit_latest is not None:
        return explicit_latest

    if isinstance(snapshots, dict):
        valid_ts = [k for k in safe_dict_keys(snapshots) if not str(k).startswith("_")]
        for ts in sorted(valid_ts, reverse=True):
            snap = snapshots.get(ts)
            explicit_snap = _extract_explicit_is_private(snap)
            if explicit_snap is not None:
                return explicit_snap
        snap_meta = snapshots.get("_meta")
        explicit_snap_meta = _extract_explicit_is_private(snap_meta)
        if explicit_snap_meta is not None:
            return explicit_snap_meta

    meta = _sc_server_meta.get(job_id)
    explicit_meta = _extract_explicit_is_private(meta)
    if explicit_meta is not None:
        return explicit_meta

    if isinstance(latest_state, dict):
        owner_id = latest_state.get("privateServerOwnerId")
        if owner_id not in (None, "", 0, "0", "None", "null", False):
            return True
    if isinstance(meta, dict):
        owner_id = meta.get("privateServerOwnerId")
        if owner_id not in (None, "", 0, "0", "None", "null", False):
            return True
    return False

def get_server_player_count(job_id: str, snapshots: Any = None, latest_state: Any = None, is_private: Optional[bool] = None) -> Optional[int]:
    if is_private is True:
        return None
    if is_private is None and get_server_visibility(job_id, snapshots, latest_state):
        return None
    if isinstance(latest_state, dict):
        raw_p = latest_state.get("PlayerCount")
        if raw_p is None:
            raw_p = latest_state.get("playerCount")
        if isinstance(raw_p, (int, float)) and not isinstance(raw_p, bool) and raw_p > 0:
            return int(raw_p)
    meta = _sc_server_meta.get(job_id)
    if isinstance(meta, dict):
        raw_m = meta.get("last_player_count")
        if isinstance(raw_m, (int, float)) and not isinstance(raw_m, bool) and raw_m > 0:
            return int(raw_m)
    if isinstance(snapshots, dict):
        valid_ts = [k for k in safe_dict_keys(snapshots) if not str(k).startswith("_")]
        for ts in sorted(valid_ts, reverse=True):
            snap = snapshots.get(ts)
            if isinstance(snap, dict):
                p = snap.get("PlayerCount")
                if p is None:
                    p = snap.get("playerCount")
                if isinstance(p, (int, float)) and not isinstance(p, bool) and p > 0:
                    return int(p)
    return None

_sc_file_cache: dict[str, tuple[float, Any]] = {}
_sc_archive_cache: OrderedDict[str, tuple[float, Any]] = OrderedDict()
_sc_cache_last_access: dict[str, float] = {}
_sc_max_archive_cache_entries = 2
_sc_cache_lock = threading.Lock()
_sc_file_io_lock = threading.RLock()
COLD_CACHE_IDLE_SECONDS = 600.0
_COLD_FILE_CACHE_KEYS = frozenset({"archives_index.json", "server_meta.json", "global.json"})
_last_cache_eviction_ts = 0.0

def is_archive_filename(filename: str) -> bool:
    normalized = filename.replace("\\", "/").strip()
    return normalized.startswith("archives/") or "servers_" in normalized

def _update_sc_cache(filename: str, mtime: float, data: dict) -> None:
    now = time.monotonic()
    with _sc_cache_lock:
        if is_archive_filename(filename):
            _sc_archive_cache[filename] = (mtime, data)
            _sc_archive_cache.move_to_end(filename)
            _sc_cache_last_access[filename] = now
            while len(_sc_archive_cache) > _sc_max_archive_cache_entries:
                evicted_key, _ = _sc_archive_cache.popitem(last=False)
                _sc_cache_last_access.pop(evicted_key, None)
            _sc_file_cache.pop(filename, None)
        else:
            _sc_file_cache[filename] = (mtime, data)
            _sc_cache_last_access[filename] = now

def _invalidate_sc_cache(filename: str) -> None:
    with _sc_cache_lock:
        _sc_file_cache.pop(filename, None)
        _sc_archive_cache.pop(filename, None)
        _sc_cache_last_access.pop(filename, None)

def get_process_rss_mb(pid: Optional[int] = None) -> Optional[float]:
    """Return resident set size (RSS) in MiB for the given PID (default: current process)."""
    target_pid = pid or os.getpid()
    if sys.platform.startswith("linux"):
        try:
            with open(f"/proc/{target_pid}/status", "r", encoding="utf-8") as f:
                for line in f:
                    if line.startswith("VmRSS:"):
                        kb = int(line.split()[1])
                        return round(kb / 1024.0, 2)
        except Exception:
            return None
    elif sys.platform == "win32":
        try:
            class _PROCESS_MEMORY_COUNTERS(ctypes.Structure):
                _fields_ = [
                    ("cb", ctypes.c_ulong),
                    ("PageFaultCount", ctypes.c_ulong),
                    ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t),
                    ("PeakPagefileUsage", ctypes.c_size_t),
                ]

            kernel32 = ctypes.windll.kernel32
            psapi = ctypes.windll.psapi
            kernel32.GetCurrentProcess.restype = ctypes.c_void_p
            kernel32.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
            kernel32.OpenProcess.restype = ctypes.c_void_p
            kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
            psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]
            psapi.GetProcessMemoryInfo.restype = ctypes.c_int

            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            PROCESS_VM_READ = 0x0010
            if target_pid == os.getpid():
                handle = kernel32.GetCurrentProcess()
                close_handle = False
            else:
                handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION | PROCESS_VM_READ, 0, int(target_pid))
                close_handle = True
            if not handle:
                return None
            try:
                counters = _PROCESS_MEMORY_COUNTERS()
                counters.cb = ctypes.sizeof(counters)
                if psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb):
                    return round(counters.WorkingSetSize / (1024.0 * 1024.0), 2)
            finally:
                if close_handle:
                    kernel32.CloseHandle(handle)
        except Exception:
            return None
    return None

_trim_memory_lock = threading.Lock()
_auto_mem_gc_lock = threading.Lock()
_auto_mem_gc_started = False
_auto_mem_gc_thread: Optional[threading.Thread] = None

def trim_process_memory(run_gc: bool = True) -> dict[str, Any]:
    """Run Python GC and ask the OS allocator to release unused heap pages."""
    with _trim_memory_lock:
        rss_before = get_process_rss_mb()
        collected = gc.collect() if run_gc else 0
        trimmed = False
        if sys.platform.startswith("linux"):
            try:
                libc = ctypes.CDLL("libc.so.6")
                trimmed = bool(libc.malloc_trim(0))
            except Exception:
                trimmed = False
        rss_after = get_process_rss_mb()
        freed = round(rss_before - rss_after, 2) if (rss_before is not None and rss_after is not None) else None
        return {
            "rss_before_mb": rss_before,
            "rss_after_mb": rss_after,
            "freed_mb": freed,
            "gc_collected": collected,
            "malloc_trimmed": trimmed,
        }

def start_auto_mem_gc_worker(
    *,
    interval_seconds: Optional[float] = None,
    check_interval_seconds: float = 60.0,
    rss_threshold_mb: Optional[float] = None,
    before_gc: Optional[Any] = None,
    log_label: str = "WebServer",
) -> Optional[threading.Thread]:
    global _auto_mem_gc_started, _auto_mem_gc_thread
    with _auto_mem_gc_lock:
        if _auto_mem_gc_started:
            return _auto_mem_gc_thread
        if os.environ.get("DISABLE_AUTO_MEM_GC") == "1" or "unittest" in sys.modules:
            return None
        is_reloader_active = os.environ.get("WERKZEUG_RUN_MAIN") is not None
        if is_reloader_active and os.environ.get("WERKZEUG_RUN_MAIN") != "true":
            return None

        try:
            env_interval = float(os.environ.get("AUTO_MEM_GC_INTERVAL_SECONDS", "300"))
        except ValueError:
            env_interval = 300.0
        eff_interval = max(60.0, float(interval_seconds if interval_seconds is not None else env_interval))

        try:
            env_threshold = float(os.environ.get("AUTO_MEM_GC_RSS_THRESHOLD_MB", "2560"))
        except ValueError:
            env_threshold = 2560.0
        eff_threshold = float(rss_threshold_mb if rss_threshold_mb is not None else env_threshold)

        try:
            min_log_freed = float(os.environ.get("AUTO_MEM_GC_MIN_LOG_FREED_MB", "25"))
        except ValueError:
            min_log_freed = 25.0

        eff_check = max(15.0, min(float(check_interval_seconds), eff_interval))

        def _worker():
            last_run = time.monotonic()
            while True:
                time.sleep(eff_check)
                try:
                    mono_now = time.monotonic()
                    elapsed = mono_now - last_run
                    rss_now = get_process_rss_mb() if eff_threshold > 0 else None
                    threshold_hit = bool(
                        eff_threshold > 0
                        and rss_now is not None
                        and rss_now >= eff_threshold
                        and elapsed >= 60.0
                    )
                    if elapsed < eff_interval and not threshold_hit:
                        continue

                    last_run = mono_now
                    evicted = evict_stale_caches()
                    extra_note = ""
                    if callable(before_gc):
                        try:
                            before_res = before_gc()
                            if before_res:
                                extra_note = f" | pruned={before_res}"
                        except Exception as cb_err:
                            logger.debug(f"[Auto MEM_GC:{log_label}] before_gc error: {cb_err}")

                    res = trim_process_memory(run_gc=True)
                    freed = res.get("freed_mb")
                    if threshold_hit or (freed is not None and freed >= min_log_freed) or evicted["archives"] or evicted["files"]:
                        reason = f"rss>={eff_threshold:.0f}MiB" if threshold_hit else f"periodic({int(eff_interval)}s)"
                        before_s = f"{res['rss_before_mb']:.2f}" if res["rss_before_mb"] is not None else "?"
                        after_s = f"{res['rss_after_mb']:.2f}" if res["rss_after_mb"] is not None else "?"
                        freed_s = f"{freed:+.2f} MiB" if freed is not None else "n/a"
                        logger.info(
                            f"[Auto MEM_GC:{log_label}] ({reason}) collected={res['gc_collected']} objs | "
                            f"evicted={evicted}{extra_note} | malloc_trim={res['malloc_trimmed']} | "
                            f"RSS: {before_s} -> {after_s} MiB (delta {freed_s})"
                        )
                except Exception as exc:
                    logger.warning(f"[Auto MEM_GC:{log_label}] Sweep error: {exc}")

        _auto_mem_gc_started = True
        _auto_mem_gc_thread = threading.Thread(
            target=_worker,
            daemon=True,
            name=f"AutoMemGCThread-{log_label}",
        )
        _auto_mem_gc_thread.start()
        logger.info(
            f"[Auto MEM_GC:{log_label}] Started periodic memory GC worker "
            f"(interval={int(eff_interval)}s, rss_threshold={eff_threshold:.0f} MiB)."
        )
        return _auto_mem_gc_thread

def evict_stale_caches(max_idle_seconds: float = COLD_CACHE_IDLE_SECONDS) -> dict[str, int]:
    """Evict idle decompressed archives and large cold files from in-memory caches."""
    now = time.monotonic()
    evicted_archives = 0
    evicted_files = 0
    with _sc_cache_lock:
        for key in list(_sc_archive_cache.keys()):
            last_used = _sc_cache_last_access.get(key, 0.0)
            if (now - last_used) >= max_idle_seconds:
                _sc_archive_cache.pop(key, None)
                _sc_cache_last_access.pop(key, None)
                evicted_archives += 1
        for key in list(_sc_file_cache.keys()):
            if key in _COLD_FILE_CACHE_KEYS:
                last_used = _sc_cache_last_access.get(key, 0.0)
                if (now - last_used) >= max_idle_seconds:
                    _sc_file_cache.pop(key, None)
                    _sc_cache_last_access.pop(key, None)
                    evicted_files += 1
    return {"archives": evicted_archives, "files": evicted_files}

def clear_memory_caches(scope: str = "all", run_gc: bool = True) -> dict[str, Any]:
    """Clear selected in-memory caches and optionally run GC + OS heap trim."""
    clean_scope = (scope or "all").strip().lower()
    cleared: dict[str, int] = {}

    if clean_scope in ("all", "archives"):
        with _sc_cache_lock:
            n = len(_sc_archive_cache)
            for k in list(_sc_archive_cache.keys()):
                _sc_cache_last_access.pop(k, None)
            _sc_archive_cache.clear()
            cleared["archives"] = n

    if clean_scope in ("all", "files"):
        with _sc_cache_lock:
            n = len(_sc_file_cache)
            for k in list(_sc_file_cache.keys()):
                _sc_cache_last_access.pop(k, None)
            _sc_file_cache.clear()
            cleared["files"] = n

    if clean_scope in ("all", "cards"):
        invalidate_historical_cards_cache()
        cleared["cards"] = 1

    if clean_scope == "all":
        with _cache_lock:
            _servers_cache["data"] = None
            _servers_cache["timestamp"] = 0
        with _github_version_lock:
            _github_version_cache["data"] = None
            _github_version_cache["timestamp"] = 0.0
        cleared["api_caches"] = 2

    trim = trim_process_memory(run_gc=run_gc)
    return {"scope": clean_scope, "cleared": cleared, **trim}

def get_memory_report() -> dict[str, Any]:
    """Return a snapshot of process memory and core in-memory cache sizes."""
    with _sc_cache_lock:
        file_keys = sorted(_sc_file_cache.keys())
        archive_keys = list(_sc_archive_cache.keys())
    with _sc_active_lock:
        active_cards_count = len(_sc_active_cards_base) if isinstance(_sc_active_cards_base, list) else 0
    with _sc_historical_lock:
        hist_cards_count = len(_sc_historical_cards_base) if isinstance(_sc_historical_cards_base, list) else 0
    with _cache_lock:
        servers_cache_kb = round(len(_servers_cache["data"]) / 1024.0, 1) if isinstance(_servers_cache.get("data"), (bytes, bytearray)) else 0.0

    tm_current_mb = None
    tm_peak_mb = None
    if tracemalloc.is_tracing():
        cur, peak = tracemalloc.get_traced_memory()
        tm_current_mb = round(cur / (1024.0 * 1024.0), 2)
        tm_peak_mb = round(peak / (1024.0 * 1024.0), 2)

    return {
        "pid": os.getpid(),
        "rss_mb": get_process_rss_mb(),
        "gc_counts": gc.get_count(),
        "tracemalloc_active": tracemalloc.is_tracing(),
        "tracemalloc_current_mb": tm_current_mb,
        "tracemalloc_peak_mb": tm_peak_mb,
        "file_cache_count": len(file_keys),
        "file_cache_keys": file_keys,
        "archive_cache_count": len(archive_keys),
        "archive_cache_keys": archive_keys,
        "server_meta_count": len(_sc_server_meta),
        "active_cards_cached": active_cards_count,
        "historical_cards_cached": hist_cards_count,
        "servers_payload_cache_kb": servers_cache_kb,
    }

def get_process_cpu_times(pid: Optional[int] = None) -> Optional[tuple[float, float]]:
    target_pid = pid or os.getpid()
    if sys.platform.startswith("linux"):
        try:
            with open(f"/proc/{target_pid}/stat", "r", encoding="utf-8") as f:
                stat_text = f.read()
            rparen = stat_text.rfind(")")
            if rparen == -1:
                return None
            fields = stat_text[rparen + 2:].split()
            if len(fields) < 13:
                return None
            clk_tck = float(os.sysconf("SC_CLK_TCK"))
            utime = int(fields[11]) / clk_tck
            stime = int(fields[12]) / clk_tck
            return (utime, stime)
        except Exception:
            return None
    elif sys.platform == "win32":
        try:
            class _FILETIME(ctypes.Structure):
                _fields_ = [("dwLowDateTime", ctypes.c_ulong), ("dwHighDateTime", ctypes.c_ulong)]

            kernel32 = ctypes.windll.kernel32
            kernel32.GetCurrentProcess.restype = ctypes.c_void_p
            kernel32.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
            kernel32.OpenProcess.restype = ctypes.c_void_p
            kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
            kernel32.GetProcessTimes.argtypes = [
                ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p
            ]
            kernel32.GetProcessTimes.restype = ctypes.c_int

            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            if target_pid == os.getpid():
                handle = kernel32.GetCurrentProcess()
                close_handle = False
            else:
                handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, 0, int(target_pid))
                close_handle = True
            if not handle:
                return None
            try:
                ct, et, kt, ut = _FILETIME(), _FILETIME(), _FILETIME(), _FILETIME()
                if kernel32.GetProcessTimes(handle, ctypes.byref(ct), ctypes.byref(et), ctypes.byref(kt), ctypes.byref(ut)):
                    sys_s = ((kt.dwHighDateTime << 32) | kt.dwLowDateTime) / 1e7
                    usr_s = ((ut.dwHighDateTime << 32) | ut.dwLowDateTime) / 1e7
                    return (usr_s, sys_s)
            finally:
                if close_handle:
                    kernel32.CloseHandle(handle)
        except Exception:
            return None
    return None

def get_cpu_report(sample_seconds: float = 0.25, extra_pids: Optional[dict[str, int]] = None) -> dict[str, Any]:
    interval = max(0.05, min(2.0, float(sample_seconds)))
    pids: dict[str, int] = {"web": os.getpid()}
    if extra_pids:
        for label, p in extra_pids.items():
            if p:
                pids[label] = int(p)

    t0_map = {label: get_process_cpu_times(p) for label, p in pids.items()}
    wall_start = time.monotonic()
    time.sleep(interval)
    wall_elapsed = max(1e-6, time.monotonic() - wall_start)
    t1_map = {label: get_process_cpu_times(p) for label, p in pids.items()}

    proc_stats: dict[str, dict[str, Any]] = {}
    for label, p in pids.items():
        a, b = t0_map.get(label), t1_map.get(label)
        if a and b:
            delta_cpu = max(0.0, (b[0] + b[1]) - (a[0] + a[1]))
            pct = round((delta_cpu / wall_elapsed) * 100.0, 1)
            total_s = round(b[0] + b[1], 2)
        else:
            pct = None
            total_s = None
        proc_stats[label] = {"pid": p, "cpu_percent": pct, "cpu_time_s": total_s}

    load_avg = None
    if hasattr(os, "getloadavg"):
        try:
            load_avg = tuple(round(x, 2) for x in os.getloadavg())
        except OSError:
            load_avg = None

    threads = threading.enumerate()
    return {
        "cpu_count": os.cpu_count() or 1,
        "load_avg": load_avg,
        "thread_count": len(threads),
        "processes": proc_stats,
    }

def get_thread_stacks() -> list[dict[str, Any]]:
    frames = sys._current_frames()
    result = []
    for th in sorted(threading.enumerate(), key=lambda t: t.name):
        frame = frames.get(th.ident) if th.ident is not None else None
        if frame is not None:
            fname = os.path.basename(frame.f_code.co_filename)
            loc = f"{fname}:{frame.f_lineno} in {frame.f_code.co_name}"
        else:
            loc = "<no frame>"
        result.append({
            "name": th.name,
            "ident": th.ident,
            "daemon": th.daemon,
            "location": loc,
        })
    return result

def sample_hot_threads(duration: float = 2.0, interval: float = 0.02, top_n: int = 10) -> dict[str, Any]:
    dur = max(0.5, min(15.0, float(duration)))
    step = max(0.005, min(0.1, float(interval)))
    limit = max(1, min(30, int(top_n)))
    self_tid = threading.get_ident()
    counts: dict[str, int] = {}
    total_samples = 0
    end_time = time.monotonic() + dur

    while time.monotonic() < end_time:
        frames = sys._current_frames()
        for tid, frame in frames.items():
            if tid == self_tid:
                continue
            fname = os.path.basename(frame.f_code.co_filename)
            key = f"{fname}:{frame.f_lineno} in {frame.f_code.co_name}"
            counts[key] = counts.get(key, 0) + 1
            total_samples += 1
        time.sleep(step)

    ranked = sorted(counts.items(), key=lambda kv: kv[1], reverse=True)[:limit]
    return {
        "duration_s": round(dur, 2),
        "total_samples": total_samples,
        "hotspots": [
            {"location": loc, "hits": hits, "percent": round((hits / total_samples) * 100.0, 1) if total_samples else 0.0}
            for loc, hits in ranked
        ],
    }

_sc_historical_cards_base = None
_sc_historical_cards_key = None
_sc_historical_lock = threading.Lock()

_sc_active_cards_base = None
_sc_active_cards_key = None
_sc_active_lock = threading.Lock()

def invalidate_historical_cards_cache() -> None:
    global _sc_historical_cards_base, _sc_historical_cards_key
    global _sc_active_cards_base, _sc_active_cards_key
    with _sc_historical_lock:
        _sc_historical_cards_base = None
        _sc_historical_cards_key = None
    with _sc_active_lock:
        _sc_active_cards_base = None
        _sc_active_cards_key = None

def ensure_unit_output_mw(unit_dict: Any) -> Any:
    if not isinstance(unit_dict, dict):
        return unit_dict
    if unit_dict.get("Output (MW)") is None:
        val = unit_dict.get("PradDoSieci")
        if val is None:
            val = unit_dict.get("Output") or unit_dict.get("Power") or unit_dict.get("megawatts")
        if val is not None:
            try:
                prec = SERVER_CHECKER_FIELD_PRECISION.get("Output (MW)", 0)
                unit_dict["Output (MW)"] = round(float(val), prec) if prec is not None else float(val)
            except (ValueError, TypeError):
                unit_dict["Output (MW)"] = val
    return unit_dict

def ensure_unit_fuel_level(unit_name: str, unit_dict: Any) -> Any:
    if not isinstance(unit_dict, dict):
        return unit_dict
    raw_val = unit_dict.get("EstimatedFuel")
    if raw_val is None:
        try:
            clean_u = resolve_unit_name(unit_name)
            if clean_u == "Unit2":
                fuel_val = calculate_u2_fuel_level(unit_dict)
            else:
                fuel_val = calculate_u1_fuel_level(unit_dict)
            if fuel_val is not None:
                fuel_val = round(min(100.0, max(0.0, float(fuel_val))), 2)
            unit_dict["EstimatedFuel"] = fuel_val
        except Exception:
            pass
    else:
        try:
            f_val = float(raw_val)
            if f_val > 100.0 or f_val < 0.0:
                unit_dict["EstimatedFuel"] = round(min(100.0, max(0.0, f_val)), 2)
        except (ValueError, TypeError):
            pass
    return unit_dict

def get_card_unit_fuel_stats(snapshots: Any, unit_name: str, unit_dict: Any) -> Dict[str, Optional[float]]:
    kalman_val = None
    projected_val = None
    median_val = None
    weighted_val = None
    mean_val = None
    instant_val = None
    uncertainty_val = None

    if isinstance(snapshots, dict) and snapshots:
        try:
            assessment = approximate_fuel_from_snapshots(snapshots, unit_name)
            if assessment.kalman_fuel is not None and assessment.kalman_fuel > 0.0:
                kalman_val = round(min(100.0, max(0.0, float(assessment.kalman_fuel))), 1)
            if assessment.projected_fuel is not None and assessment.projected_fuel > 0.0:
                projected_val = round(min(100.0, max(0.0, float(assessment.projected_fuel))), 1)
            if assessment.median_fuel is not None and assessment.median_fuel > 0.0:
                median_val = round(min(100.0, max(0.0, float(assessment.median_fuel))), 1)
            if assessment.weighted_fuel is not None and assessment.weighted_fuel > 0.0:
                weighted_val = round(min(100.0, max(0.0, float(assessment.weighted_fuel))), 1)
            if assessment.mean_fuel is not None and assessment.mean_fuel > 0.0:
                mean_val = round(min(100.0, max(0.0, float(assessment.mean_fuel))), 1)
            if assessment.latest_instantaneous and assessment.latest_instantaneous > 0.0:
                instant_val = round(min(100.0, max(0.0, float(assessment.latest_instantaneous))), 1)
            uncertainty_val = assessment.uncertainty
        except Exception:
            pass

    if instant_val is None and isinstance(unit_dict, dict):
        ensure_unit_fuel_level(unit_name, unit_dict)
        raw_fuel = unit_dict.get("EstimatedFuel")
        if raw_fuel is not None:
            try:
                f_val = float(raw_fuel)
                if f_val > 0.0:
                    instant_val = round(min(100.0, max(0.0, f_val)), 1)
            except (ValueError, TypeError):
                pass

    primary_fuel = kalman_val if kalman_val is not None else (
        projected_val if projected_val is not None else (
            median_val if median_val is not None else (
                weighted_val if weighted_val is not None else (
                    mean_val if mean_val is not None else instant_val
                )
            )
        )
    )

    return {
        "estimated_fuel": primary_fuel,
        "kalman_fuel": kalman_val,
        "uncertainty": uncertainty_val,
        "projected_fuel": projected_val,
        "median_fuel": median_val,
        "weighted_fuel": weighted_val,
        "mean_fuel": mean_val,
        "instantaneous_fuel": instant_val,
    }

def normalize_snapshots_power(data: Any) -> Any:
    if not isinstance(data, dict):
        return data
    for _job_id, snaps in safe_dict_items(data):
        if isinstance(snaps, dict):
            for _ts, state in safe_dict_items(snaps):
                if isinstance(state, dict):
                    if isinstance(state.get("Unit2"), dict):
                        ensure_unit_output_mw(state["Unit2"])
                        ensure_unit_fuel_level("Unit2", state["Unit2"])
                    if isinstance(state.get("Unit1"), dict):
                        ensure_unit_output_mw(state["Unit1"])
                        ensure_unit_fuel_level("Unit1", state["Unit1"])
    return data

def get_sc_data(filename: str, max_retries: int = 8) -> dict:
    filepath = os.path.join(DATA_DIR, filename)
    if not os.path.exists(filepath):
        return {}

    try:
        current_mtime = os.path.getmtime(filepath)
    except OSError:
        current_mtime = None

    is_archive = is_archive_filename(filename)

    if current_mtime is not None:
        with _sc_cache_lock:
            if is_archive:
                cached_entry = _sc_archive_cache.get(filename)
                if cached_entry and cached_entry[0] == current_mtime:
                    _sc_archive_cache.move_to_end(filename)
                    _sc_cache_last_access[filename] = time.monotonic()
                    return cached_entry[1]
            else:
                cached_entry = _sc_file_cache.get(filename)
                if cached_entry and cached_entry[0] == current_mtime:
                    _sc_cache_last_access[filename] = time.monotonic()
                    return cached_entry[1]

    for attempt in range(max_retries):
        try:
            with _sc_file_io_lock:
                if not os.path.exists(filepath):
                    time.sleep(0.05 * (attempt + 1))
                    continue
                with open(filepath, "rb") as f:
                    raw_bytes = f.read()

            if not raw_bytes or not raw_bytes.strip():
                if attempt < max_retries - 1:
                    time.sleep(0.05 * (attempt + 1))
                    continue
                with _sc_cache_lock:
                    target_cache = _sc_archive_cache if is_archive else _sc_file_cache
                    if filename in target_cache:
                        return target_cache[filename][1]
                return {}

            if filename.endswith(".gz") or filepath.endswith(".gz"):
                try:
                    raw_bytes = gzip.decompress(raw_bytes)
                except Exception:
                    if attempt < max_retries - 1:
                        time.sleep(0.05 * (attempt + 1))
                        continue
                    raise

            data = _json_loads(raw_bytes)
            if not isinstance(data, dict):
                data = {}
            else:
                if filename.startswith("servers") or filename.startswith("archives"):
                    normalize_snapshots_power(data)

            try:
                mtime_after = os.path.getmtime(filepath)
            except OSError:
                mtime_after = current_mtime

            _update_sc_cache(filename, mtime_after or 0.0, data)
            return data
        except Exception as e:
            if attempt < max_retries - 1:
                time.sleep(0.05 * (attempt + 1))
            else:
                with _sc_cache_lock:
                    target_cache = _sc_archive_cache if is_archive else _sc_file_cache
                    if filename in target_cache:
                        return target_cache[filename][1]
                logger.error(f"Error loading sc data from {filename}: {e}")

    with _sc_cache_lock:
        target_cache = _sc_archive_cache if is_archive else _sc_file_cache
        if filename in target_cache:
            return target_cache[filename][1]
    return {}

def save_sc_data(data: Any, filename: str, max_retries: int = 10) -> bool:
    if isinstance(data, dict) and (filename.startswith("servers") or filename.startswith("archives")):
        normalize_snapshots_power(data)
    filepath = os.path.join(DATA_DIR, filename)
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    unique_id = f"{os.getpid()}_{threading.get_ident()}_{time.time_ns()}"
    temp_path = f"{filepath}.{unique_id}.tmp"

    try:
        raw_bytes = _json_dumps(data)
        if filename.endswith(".gz") or filepath.endswith(".gz"):
            raw_bytes = gzip.compress(raw_bytes, compresslevel=9)
        with open(temp_path, "wb") as f:
            f.write(raw_bytes)
            f.flush()

        for attempt in range(max_retries):
            try:
                with _sc_file_io_lock:
                    os.replace(temp_path, filepath)
                try:
                    new_mtime = os.path.getmtime(filepath)
                except OSError:
                    new_mtime = time.time()
                _update_sc_cache(filename, new_mtime, data)
                if filename in ("servers.json", "persistent_servers.json", "server_meta.json"):
                    invalidate_historical_cards_cache()
                return True
            except PermissionError:
                if attempt < max_retries - 1:
                    time.sleep(0.05 * (attempt + 1))
                else:
                    try:
                        with _sc_file_io_lock:
                            with open(filepath, "wb") as f:
                                f.write(raw_bytes)
                        try:
                            new_mtime = os.path.getmtime(filepath)
                        except OSError:
                            new_mtime = time.time()
                        _update_sc_cache(filename, new_mtime, data)
                        if filename in ("servers.json", "persistent_servers.json", "server_meta.json"):
                            invalidate_historical_cards_cache()
                        return True
                    except Exception as fallback_err:
                        logger.error(f"Error in direct save fallback for {filename}: {fallback_err}")
            except Exception as e:
                if attempt < max_retries - 1:
                    time.sleep(0.05 * (attempt + 1))
                else:
                    logger.error(f"Error replacing {temp_path} to {filepath}: {e}")
    except Exception as e:
        logger.error(f"Error saving server checker data to {filename}: {e}")
        return False
    finally:
        if os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except Exception:
                pass
    return False

def load_server_meta() -> dict[str, dict]:
    global _sc_server_meta
    data = get_sc_data("server_meta.json")
    if isinstance(data, dict):
        _sc_server_meta = dict(data)
    return _sc_server_meta

def save_server_meta() -> None:
    save_sc_data(_sc_server_meta, "server_meta.json")

def build_server_metadata(
    job_id: str,
    snapshots: dict[str, Any] | None,
    server_raw: dict[str, Any] | None = None,
    existing_meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    existing = dict(existing_meta) if isinstance(existing_meta, dict) else {}
    server_info = dict(server_raw) if isinstance(server_raw, dict) else {}
    snaps = dict(snapshots) if isinstance(snapshots, dict) else {}

    valid_ts = sorted([k for k in safe_dict_keys(snaps) if not str(k).startswith("_")])
    snapshot_count = len(valid_ts)

    raw_owner_id = server_info.get("privateServerOwnerId")
    if raw_owner_id in (None, "", 0, "0", "None", "null", False):
        raw_owner_id = None
    else:
        raw_owner_id = str(raw_owner_id).strip()

    if raw_owner_id is None and existing:
        raw_owner_id = existing.get("privateServerOwnerId")
        if raw_owner_id in (None, "", 0, "0", "None", "null", False):
            raw_owner_id = None
        else:
            raw_owner_id = str(raw_owner_id).strip()

    if raw_owner_id is None and snaps:
        for ts_k in reversed(valid_ts[-5:]):
            st = snaps.get(ts_k)
            if isinstance(st, dict):
                snap_owner = st.get("privateServerOwnerId")
                if snap_owner not in (None, "", 0, "0", "None", "null", False):
                    raw_owner_id = str(snap_owner).strip()
                    break

    is_priv: Optional[bool] = _extract_explicit_is_private(server_info)
    if is_priv is None:
        for ts_k in reversed(valid_ts[-5:]):
            st = snaps.get(ts_k)
            snap_priv = _extract_explicit_is_private(st)
            if snap_priv is not None:
                is_priv = snap_priv
                break
    if is_priv is None and raw_owner_id is not None:
        is_priv = True
    if is_priv is None:
        existing_priv = _extract_explicit_is_private(existing)
        if existing_priv is not None:
            is_priv = existing_priv
    if is_priv is None:
        is_priv = False

    if is_priv:
        is_private_val = True
        owner_id_val = raw_owner_id or existing.get("privateServerOwnerId")
        owner_str_val = str(owner_id_val).strip() if owner_id_val not in (None, "", "None", "null", "private") else None
        server_type_str = "Private Server"
        player_count_val = None
        max_players_val = None
    else:
        is_private_val = False
        owner_str_val = None
        server_type_str = "Public Server"
        raw_pc = server_info.get("playerCount")
        if raw_pc is None:
            raw_pc = existing.get("player_count") if (existing.get("player_count") or 0) > 0 else (existing.get("last_player_count") if (existing.get("last_player_count") or 0) > 0 else None)
        player_count_val = int(raw_pc) if isinstance(raw_pc, (int, float)) and not isinstance(raw_pc, bool) and raw_pc > 0 else None
        raw_mp = server_info.get("maxPlayers")
        max_players_val = int(raw_mp) if isinstance(raw_mp, (int, float)) and not isinstance(raw_mp, bool) and raw_mp > 0 else (existing.get("max_players") if player_count_val is not None else None)

    place_id = server_info.get("placeId") or existing.get("place_id") or 11765852158
    fps = server_info.get("fps", existing.get("fps"))
    ping = server_info.get("ping", existing.get("ping"))

    now_utc_str = datetime.now(timezone.utc).isoformat()
    start_ts = existing.get("start_timestamp") or (valid_ts[0] if valid_ts else server_info.get("lastHeartbeat", now_utc_str))
    last_hb = (valid_ts[-1] if valid_ts else None) or server_info.get("lastHeartbeat") or now_utc_str

    uptime_sec = 0.0
    try:
        dt_start = datetime.fromisoformat(str(start_ts).replace("Z", "+00:00"))
        dt_hb = datetime.fromisoformat(str(last_hb).replace("Z", "+00:00"))
        uptime_sec = max(0.0, (dt_hb - dt_start).total_seconds())
    except Exception:
        pass

    hours = int(uptime_sec // 3600)
    mins = int((uptime_sec % 3600) // 60)
    uptime_fmt = f"{hours}h {mins}m" if hours > 0 else f"{mins}m"

    has_dict_demand = False
    has_anomalies = False
    anomaly_count = 0

    for ts_k in valid_ts:
        st = snaps.get(ts_k)
        if not isinstance(st, dict):
            has_anomalies = True
            anomaly_count += 1
            continue
        for uk in ("Unit1", "Unit2"):
            ust = st.get(uk)
            if not isinstance(ust, dict):
                continue
            for dk in ("DemandU1", "DemandU2", "Demand", "NextDemandU1", "NextDemandU2"):
                if dk in ust:
                    val = ust[dk]
                    if isinstance(val, dict):
                        has_dict_demand = True
                        has_anomalies = True
                        anomaly_count += 1
                    elif isinstance(val, (list, tuple)):
                        has_anomalies = True
                        anomaly_count += 1

    latest_summary = {}
    if valid_ts:
        last_snap = snaps.get(valid_ts[-1], {})
        if isinstance(last_snap, dict):
            u1 = last_snap.get("Unit1", {}) if isinstance(last_snap.get("Unit1"), dict) else {}
            u2 = last_snap.get("Unit2", {}) if isinstance(last_snap.get("Unit2"), dict) else {}
            u1_mw = safe_float(u1.get("Output", u1.get("ElectricOutputMW", u1.get("Output (MW)"))), 0.0)
            u2_mw = safe_float(u2.get("Output", u2.get("ElectricOutputMW", u2.get("PradDoSieci"))), 0.0)
            u1_dem = format_demand_value(u1.get("DemandU1", u1.get("Demand")))
            u2_dem = format_demand_value(u2.get("DemandU2", u2.get("Demand")))
            latest_summary = {
                "u1_mw": round(u1_mw, 1),
                "u2_mw": round(u2_mw, 1),
                "total_mw": round(u1_mw + u2_mw, 1),
                "u1_aprm": safe_float(u1.get("APRM"), 0.0),
                "u2_aprm": safe_float(u2.get("APRM"), 0.0),
                "u1_demand": u1_dem,
                "u2_demand": u2_dem,
                "pps": safe_float(last_snap.get("Total points/second", 0.0), 0.0),
            }

    return {
        "job_id": job_id,
        "jobId": job_id,
        "id": server_info.get("id") or existing.get("id"),
        "server_id": server_info.get("id") or existing.get("id"),
        "snapshot_count": snapshot_count,
        "is_private": is_private_val,
        "privateServerOwnerId": owner_str_val if is_priv else None,
        "server_type": server_type_str,
        "place_id": place_id,
        "player_count": player_count_val,
        "max_players": max_players_val,
        "fps": fps,
        "ping": ping,
        "start_timestamp": start_ts,
        "first_seen_timestamp": existing.get("first_seen_timestamp", start_ts),
        "last_heartbeat": last_hb,
        "last_seen_timestamp": last_hb,
        "uptime_seconds": round(uptime_sec, 1),
        "uptime_formatted": uptime_fmt,
        "last_archived_ts": existing.get("last_archived_ts", ""),
        "has_dict_demand": has_dict_demand,
        "has_anomalies": has_anomalies,
        "anomaly_count": anomaly_count,
        "latest_state_summary": latest_summary,
        "updated_at": now_utc_str,
    }

_sc_archives_meta_cache: dict[str, tuple[float, int, int, int]] = {}
_sc_archive_server_index: dict[str, str] = {}

def load_archives_meta() -> None:
    global _sc_archives_meta_cache
    if os.path.exists(ARCHIVES_META_FILE):
        try:
            with open(ARCHIVES_META_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                _sc_archives_meta_cache = {
                    k: (float(v[0]), int(v[1]), int(v[2]), int(v[3]))
                    for k, v in data.items()
                    if isinstance(v, (list, tuple)) and len(v) >= 4
                }
        except Exception as e:
            logger.error(f"Error loading archives meta cache from {ARCHIVES_META_FILE}: {e}")

def save_archives_meta() -> None:
    try:
        data = {k: list(v) for k, v in safe_dict_items(_sc_archives_meta_cache)}
        temp_path = f"{ARCHIVES_META_FILE}.{os.getpid()}_{time.time_ns()}.tmp"
        with open(temp_path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        os.replace(temp_path, ARCHIVES_META_FILE)
    except Exception as e:
        logger.error(f"Error saving archives meta cache to {ARCHIVES_META_FILE}: {e}")

def save_archive_server_index() -> None:
    try:
        temp_path = f"{ARCHIVES_INDEX_FILE}.{os.getpid()}_{time.time_ns()}.tmp"
        with open(temp_path, "w", encoding="utf-8") as f:
            json.dump(_sc_archive_server_index, f)
        os.replace(temp_path, ARCHIVES_INDEX_FILE)
    except Exception as e:
        logger.error(f"Error saving archive server index to {ARCHIVES_INDEX_FILE}: {e}")

def rebuild_archive_server_index() -> None:
    global _sc_archive_server_index
    if not os.path.exists(ARCHIVES_DIR):
        return
    logger.info("Rebuilding archive server index from archives directory...")
    new_index = {}
    try:
        for fname in sorted(os.listdir(ARCHIVES_DIR)):
            if not fname.startswith("servers_"):
                continue
            is_gz = fname.endswith(".json.gz")
            is_json = fname.endswith(".json") and not is_gz
            if not (is_gz or is_json):
                continue
            date_str = fname[len("servers_"):-len(".json.gz")] if is_gz else fname[len("servers_"):-len(".json")]
            rel_path = os.path.join("archives", fname)
            day_data = get_sc_data(rel_path)
            if isinstance(day_data, dict):
                for jid in day_data.keys():
                    new_index[jid] = date_str
        _sc_archive_server_index = new_index
        save_archive_server_index()
        logger.info(f"Rebuilt archive server index: {len(_sc_archive_server_index)} servers indexed.")
    except Exception as e:
        logger.error(f"Error during archive server index rebuild: {e}")

def load_archive_server_index() -> None:
    global _sc_archive_server_index
    if os.path.exists(ARCHIVES_INDEX_FILE):
        try:
            with open(ARCHIVES_INDEX_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and data:
                _sc_archive_server_index = data
                return
        except Exception as e:
            logger.error(f"Error loading archive server index from {ARCHIVES_INDEX_FILE}: {e}")
    rebuild_archive_server_index()

def is_exact_job_or_server_id_match(query: str, job_id: str) -> bool:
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
    if len(clean_q) == 32 and clean_q == clean_jid:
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

def lookup_archive_server_date(query: str) -> tuple[str | None, str | None]:
    if not query:
        return None, None

    clean_q = query.strip()
    clean_q_lower = clean_q.lower()

    if clean_q in _sc_archive_server_index:
        return clean_q, _sc_archive_server_index[clean_q]
    if clean_q_lower in _sc_archive_server_index:
        return clean_q_lower, _sc_archive_server_index[clean_q_lower]

    meta = _sc_server_meta.get(clean_q) or _sc_server_meta.get(clean_q_lower)
    if meta and isinstance(meta, dict):
        st = meta.get("start_timestamp")
        if st and len(st) >= 10 and st[4] == "-" and st[7] == "-":
            return clean_q, st[:10]

    for jid, date_str in safe_dict_items(_sc_archive_server_index):
        if is_exact_job_or_server_id_match(clean_q, jid):
            return jid, date_str

    for jid, meta_entry in safe_dict_items(_sc_server_meta):
        if is_exact_job_or_server_id_match(clean_q, jid):
            st = meta_entry.get("start_timestamp") if isinstance(meta_entry, dict) else None
            if st and len(st) >= 10 and st[4] == "-" and st[7] == "-":
                return jid, st[:10]

    return None, None

def get_server_start_date(job_id: str, snaps: dict | None = None) -> str:
    if not job_id:
        return datetime.now(timezone.utc).strftime("%Y-%m-%d")

    meta = _sc_server_meta.get(job_id, {})
    st_ts = meta.get("start_timestamp")
    if st_ts and len(st_ts) >= 10 and st_ts[4] == "-" and st_ts[7] == "-":
        return st_ts[:10]

    if snaps and isinstance(snaps, dict):
        valid_ts = [k for k in safe_dict_keys(snaps) if not k.startswith("_")]
        if valid_ts:
            earliest_ts = min(valid_ts)
            if len(earliest_ts) >= 10 and earliest_ts[4] == "-" and earliest_ts[7] == "-":
                if job_id not in _sc_server_meta:
                    _sc_server_meta[job_id] = {}
                _sc_server_meta[job_id]["start_timestamp"] = earliest_ts
                return earliest_ts[:10]

    if job_id in _sc_archive_server_index:
        date_str = _sc_archive_server_index[job_id]
        if job_id not in _sc_server_meta:
            _sc_server_meta[job_id] = {}
        _sc_server_meta[job_id]["start_timestamp"] = f"{date_str}T00:00:00Z"
        return date_str

    return datetime.now(timezone.utc).strftime("%Y-%m-%d")

def get_active_server_start_dates(current_data: dict | None = None) -> set:
    active_dates = set()
    if current_data is None:
        current_data = get_sc_data("servers.json")
    if not isinstance(current_data, dict):
        return active_dates

    now_utc = datetime.now(timezone.utc)
    for s_id, snaps in safe_dict_items(current_data):
        if not snaps or not isinstance(snaps, dict):
            continue
        valid_ts_keys = [k for k in safe_dict_keys(snaps) if not k.startswith("_")]
        if not valid_ts_keys:
            continue
        latest_ts = max(valid_ts_keys)
        latest_state = snaps.get(latest_ts, {})
        age_sec = convert_ISO_to_secs(latest_ts, now=now_utc)
        if not is_server_historical(s_id, snaps, latest_state=latest_state, age_sec=age_sec):
            start_date = get_server_start_date(s_id, snaps)
            if start_date:
                active_dates.add(start_date)
    return active_dates

def archive_expired_server_data(expired_by_date: dict, current_data: dict | None = None) -> None:
    if not expired_by_date:
        return

    os.makedirs(ARCHIVES_DIR, exist_ok=True)
    active_dates = get_active_server_start_dates(current_data)

    for date_str, servers_dict in expired_by_date.items():
        if not servers_dict:
            continue

        base_name = f"servers_{date_str}"
        json_filename = f"{base_name}.json"
        gz_filename = f"{base_name}.json.gz"
        json_rel = os.path.join("archives", json_filename)
        gz_rel = os.path.join("archives", gz_filename)
        json_full = os.path.join(ARCHIVES_DIR, json_filename)
        gz_full = os.path.join(ARCHIVES_DIR, gz_filename)

        existing_archive: dict = {}
        if os.path.exists(gz_full):
            existing_archive = get_sc_data(gz_rel)
        elif os.path.exists(json_full):
            existing_archive = get_sc_data(json_rel)

        existing_archive = dict(existing_archive) if isinstance(existing_archive, dict) else {}

        for job_id, snaps in servers_dict.items():
            if job_id not in existing_archive:
                existing_archive[job_id] = {}
            else:
                existing_archive[job_id] = dict(existing_archive[job_id])
            existing_archive[job_id].update(snaps)
            if job_id in _sc_server_meta:
                existing_archive[job_id]["_meta"] = _sc_server_meta[job_id]
            elif isinstance(snaps, dict) and "_meta" in snaps:
                existing_archive[job_id]["_meta"] = snaps["_meta"]
            _sc_archive_server_index[job_id] = date_str

        day_has_active_servers = date_str in active_dates
        target_full = json_full if day_has_active_servers else gz_full
        target_fname = json_filename if day_has_active_servers else gz_filename
        alt_fname = gz_filename if day_has_active_servers else json_filename

        if day_has_active_servers:
            save_sc_data(existing_archive, json_rel)
            if os.path.exists(gz_full):
                try:
                    os.remove(gz_full)
                    _invalidate_sc_cache(gz_rel)
                except Exception:
                    pass
        else:
            save_sc_data(existing_archive, gz_rel)
            if os.path.exists(json_full):
                try:
                    os.remove(json_full)
                    _invalidate_sc_cache(json_rel)
                except Exception:
                    pass

        try:
            mtime = os.path.getmtime(target_full)
            size_b = os.path.getsize(target_full)
            s_cnt = len(existing_archive)
            snap_cnt = sum(len(snaps) for snaps in safe_dict_values(existing_archive) if isinstance(snaps, dict))
            _sc_archives_meta_cache[target_fname] = (mtime, size_b, s_cnt, snap_cnt)
            _sc_archives_meta_cache.pop(alt_fname, None)
        except Exception:
            pass

    save_archive_server_index()
    save_archives_meta()

def get_archived_server_snapshots(query: str) -> tuple[str | None, dict | None]:
    if not query or not os.path.exists(ARCHIVES_DIR):
        return None, None

    matched_job_id, date_str = lookup_archive_server_date(query.strip())
    if matched_job_id and date_str:
        gz_path = os.path.join(ARCHIVES_DIR, f"servers_{date_str}.json.gz")
        json_path = os.path.join(ARCHIVES_DIR, f"servers_{date_str}.json")
        target_rel = None
        if os.path.exists(gz_path):
            target_rel = os.path.join("archives", f"servers_{date_str}.json.gz")
        elif os.path.exists(json_path):
            target_rel = os.path.join("archives", f"servers_{date_str}.json")

        if target_rel:
            day_data = get_sc_data(target_rel)
            if isinstance(day_data, dict) and matched_job_id in day_data:
                snaps = day_data[matched_job_id]
                if isinstance(snaps, dict):
                    return matched_job_id, snaps

    return None, None

def format_file_size(size_bytes: int) -> str:
    if size_bytes < 1024:
        return f"{size_bytes} B"
    if size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} KB"
    return f"{size_bytes / (1024 * 1024):.2f} MB"

def get_all_archive_days_info(progress_callback: Optional[Callable[[int, int, str, int], None]] = None) -> tuple[list[dict], dict]:
    if not os.path.exists(ARCHIVES_DIR):
        return [], {"total_days": 0, "total_servers": 0, "total_snapshots": 0, "total_size_bytes": 0, "total_size_str": "0 B"}

    archive_map: dict[str, dict] = {}
    try:
        raw_filenames = sorted(os.listdir(ARCHIVES_DIR), reverse=True)
    except Exception:
        raw_filenames = []

    valid_filenames = [
        fname for fname in raw_filenames
        if fname.startswith("servers_") and (fname.endswith(".json.gz") or fname.endswith(".json"))
    ]

    meta_dirty = False
    total_files = len(valid_filenames)
    for idx, fname in enumerate(valid_filenames, 1):
        is_gz = fname.endswith(".json.gz")
        date_part = fname[len("servers_"):]
        date_str = date_part[:-len(".json.gz")] if is_gz else date_part[:-len(".json")]

        try:
            dt = datetime.strptime(date_str, "%Y-%m-%d")
            date_formatted = dt.strftime("%B %d, %Y")
            day_of_week = dt.strftime("%A")
        except Exception:
            date_formatted = date_str
            day_of_week = ""

        full_path = os.path.join(ARCHIVES_DIR, fname)
        size_bytes = os.path.getsize(full_path) if os.path.exists(full_path) else 0
        try:
            mtime = os.path.getmtime(full_path)
        except OSError:
            mtime = 0

        cached = _sc_archives_meta_cache.get(fname)
        if cached and cached[0] == mtime and cached[1] == size_bytes:
            s_count, snap_count = cached[2], cached[3]
        else:
            rel_path = os.path.join("archives", fname)
            day_data = get_sc_data(rel_path)
            if isinstance(day_data, dict):
                s_count = len(day_data)
                snap_count = sum(len(snaps) for snaps in safe_dict_values(day_data) if isinstance(snaps, dict))
                for jid in day_data.keys():
                    _sc_archive_server_index[jid] = date_str
            else:
                s_count = 0
                snap_count = 0
            _sc_archives_meta_cache[fname] = (mtime, size_bytes, s_count, snap_count)
            meta_dirty = True

        if progress_callback:
            pct = int((idx / total_files) * 100) if total_files > 0 else 100
            try:
                progress_callback(idx, total_files, fname, pct)
            except Exception:
                pass

        if date_str in archive_map and not is_gz:
            continue

        archive_map[date_str] = {
            "date": date_str,
            "date_formatted": date_formatted,
            "day_of_week": day_of_week,
            "filename": fname,
            "is_compressed": is_gz,
            "size_bytes": size_bytes,
            "size_str": format_file_size(size_bytes),
            "server_count": s_count,
            "snapshot_count": snap_count,
            "rel_path": os.path.join("archives", fname),
        }

    if meta_dirty:
        save_archives_meta()
        save_archive_server_index()

    days_list = sorted(archive_map.values(), key=lambda d: d["date"], reverse=True)
    total_size_bytes = sum(d["size_bytes"] for d in days_list)
    summary_stats = {
        "total_days": len(days_list),
        "total_servers": sum(d["server_count"] for d in days_list),
        "total_snapshots": sum(d["snapshot_count"] for d in days_list),
        "total_size_bytes": total_size_bytes,
        "total_size_str": format_file_size(total_size_bytes),
    }
    return days_list, summary_stats

def compress_finalized_archives(current_data: dict | None = None) -> None:
    if not os.path.exists(ARCHIVES_DIR):
        return

    active_start_dates = get_active_server_start_dates(current_data)

    try:
        for fname in os.listdir(ARCHIVES_DIR):
            if not fname.startswith("servers_") or not fname.endswith(".json"):
                continue

            date_part = fname[len("servers_"):-len(".json")]
            if len(date_part) != 10 or date_part[4] != "-" or date_part[7] != "-":
                continue
            if date_part in active_start_dates:
                continue

            uncompressed_path = os.path.join(ARCHIVES_DIR, fname)
            gz_filename = f"{fname}.gz"
            gz_path = os.path.join(ARCHIVES_DIR, gz_filename)
            json_rel = os.path.join("archives", fname)
            gz_rel = os.path.join("archives", gz_filename)

            try:
                if os.path.exists(gz_path):
                    day_json = get_sc_data(json_rel)
                    day_gz = get_sc_data(gz_rel)
                    if isinstance(day_json, dict) and isinstance(day_gz, dict):
                        merged_gz = {jid: dict(snaps) for jid, snaps in safe_dict_items(day_gz)}
                        for j_id, snaps in safe_dict_items(day_json):
                            if j_id not in merged_gz:
                                merged_gz[j_id] = {}
                            else:
                                merged_gz[j_id] = dict(merged_gz[j_id])
                            merged_gz[j_id].update(snaps)
                        save_sc_data(merged_gz, gz_rel)
                    try:
                        os.remove(uncompressed_path)
                    except Exception:
                        pass
                else:
                    data = get_sc_data(json_rel)
                    if isinstance(data, dict) and data:
                        save_sc_data(data, gz_rel)
                    else:
                        with open(uncompressed_path, "rb") as f_in:
                            raw_data = f_in.read()
                        compressed_data = gzip.compress(raw_data, compresslevel=9)
                        temp_gz_path = f"{gz_path}.{os.getpid()}_{time.time_ns()}.tmp"
                        with open(temp_gz_path, "wb") as f_out:
                            f_out.write(compressed_data)
                            f_out.flush()
                        os.replace(temp_gz_path, gz_path)
                    try:
                        os.remove(uncompressed_path)
                    except Exception:
                        pass

                _invalidate_sc_cache(json_rel)
                _sc_archives_meta_cache.pop(fname, None)
                try:
                    gz_mtime = os.path.getmtime(gz_path)
                    gz_size = os.path.getsize(gz_path)
                    day_gz = get_sc_data(gz_rel)
                    s_cnt = len(day_gz) if isinstance(day_gz, dict) else 0
                    snap_cnt = sum(len(snaps) for snaps in safe_dict_values(day_gz) if isinstance(snaps, dict)) if isinstance(day_gz, dict) else 0
                    _sc_archives_meta_cache[gz_filename] = (gz_mtime, gz_size, s_cnt, snap_cnt)
                    save_archives_meta()
                except Exception as comp_meta_err:
                    logger.error(f"Error updating meta cache after compression of {gz_filename}: {comp_meta_err}")

                logger.info(f"Compressed finalized archive {fname} -> {gz_filename}")
            except Exception as comp_err:
                logger.error(f"Failed to compress archive {fname}: {comp_err}")
    except Exception as e:
        logger.error(f"Error checking archives for compression: {e}")

def prune_and_archive_servers_data(current_data: dict, persistent_ids: set) -> bool:
    if not current_data or not isinstance(current_data, dict):
        return False

    now_utc = datetime.now(timezone.utc)
    cutoff_dt = now_utc - timedelta(hours=48)
    cutoff_iso = cutoff_dt.strftime("%Y-%m-%dT%H:%M:%S.%f")[:23] + "Z"

    servers_dirty = False
    meta_dirty = False
    archived_data_by_date: dict[str, dict] = {}

    def record_expired_snapshot(s_id: str, ts: str, s_data: Any, server_start_date: str) -> None:
        date_str = server_start_date or (ts[:10] if (ts and len(ts) >= 10 and ts[4] == "-" and ts[7] == "-") else now_utc.strftime("%Y-%m-%d"))
        archived_data_by_date.setdefault(date_str, {}).setdefault(s_id, {})[ts] = s_data

    for s_id in list(current_data.keys()):
        if s_id in persistent_ids:
            snaps = current_data.get(s_id, {})
            if snaps and isinstance(snaps, dict):
                server_start_date = get_server_start_date(s_id, snaps)
                valid_ts_keys = [k for k in snaps.keys() if not k.startswith("_")]
                if valid_ts_keys:
                    meta = _sc_server_meta.setdefault(s_id, {})
                    last_archived_ts = meta.get("last_archived_ts", "")
                    if not last_archived_ts and server_start_date:
                        gz_path = os.path.join(ARCHIVES_DIR, f"servers_{server_start_date}.json.gz")
                        json_path = os.path.join(ARCHIVES_DIR, f"servers_{server_start_date}.json")
                        target_rel = None
                        if os.path.exists(gz_path):
                            target_rel = os.path.join("archives", f"servers_{server_start_date}.json.gz")
                        elif os.path.exists(json_path):
                            target_rel = os.path.join("archives", f"servers_{server_start_date}.json")
                        if target_rel:
                            arch_data = get_sc_data(target_rel)
                            if isinstance(arch_data, dict) and s_id in arch_data:
                                arch_snaps = arch_data[s_id]
                                if isinstance(arch_snaps, dict) and arch_snaps:
                                    valid_arch_keys = [k for k in arch_snaps.keys() if not k.startswith("_")]
                                    if valid_arch_keys:
                                        last_archived_ts = max(valid_arch_keys)
                                        meta["last_archived_ts"] = last_archived_ts
                                        meta_dirty = True

                    unarchived_keys = [ts for ts in valid_ts_keys if ts > last_archived_ts]
                    if unarchived_keys:
                        for ts in unarchived_keys:
                            record_expired_snapshot(s_id, ts, snaps[ts], server_start_date)
                        meta["last_archived_ts"] = max(unarchived_keys)
                        meta_dirty = True
            continue

        snaps = current_data.get(s_id, {})
        if not snaps:
            del current_data[s_id]
            servers_dirty = True
            continue

        valid_ts_keys = [k for k in snaps.keys() if not k.startswith("_")]
        if not valid_ts_keys:
            del current_data[s_id]
            servers_dirty = True
            continue

        latest_ts = max(valid_ts_keys)
        latest_state = snaps.get(latest_ts, {})
        age_sec = convert_ISO_to_secs(latest_ts, now=now_utc)
        server_start_date = get_server_start_date(s_id, snaps)

        meta = _sc_server_meta.setdefault(s_id, {})
        last_archived_ts = meta.get("last_archived_ts", "")
        if not last_archived_ts and server_start_date:
            gz_path = os.path.join(ARCHIVES_DIR, f"servers_{server_start_date}.json.gz")
            json_path = os.path.join(ARCHIVES_DIR, f"servers_{server_start_date}.json")
            target_rel = None
            if os.path.exists(gz_path):
                target_rel = os.path.join("archives", f"servers_{server_start_date}.json.gz")
            elif os.path.exists(json_path):
                target_rel = os.path.join("archives", f"servers_{server_start_date}.json")
            if target_rel:
                arch_data = get_sc_data(target_rel)
                if isinstance(arch_data, dict) and s_id in arch_data:
                    arch_snaps = arch_data[s_id]
                    if isinstance(arch_snaps, dict) and arch_snaps:
                        valid_arch_keys = [k for k in arch_snaps.keys() if not k.startswith("_")]
                        if valid_arch_keys:
                            last_archived_ts = max(valid_arch_keys)
                            meta["last_archived_ts"] = last_archived_ts
                            meta_dirty = True

        if is_server_historical(s_id, snaps, latest_state=latest_state, age_sec=age_sec):
            unarchived_keys = [ts for ts in valid_ts_keys if ts > last_archived_ts]
            if unarchived_keys:
                for ts in unarchived_keys:
                    record_expired_snapshot(s_id, ts, snaps[ts], server_start_date)
                meta["last_archived_ts"] = max(unarchived_keys)
                meta_dirty = True

            if latest_ts < cutoff_iso:
                del current_data[s_id]
                _sc_server_meta.pop(s_id, None)
                servers_dirty = True
                meta_dirty = True
                logger.info(f"Purged expired historical server {s_id} (>48h inactive) from servers.json")
            continue

        earliest_ts = min(valid_ts_keys)
        if earliest_ts < cutoff_iso:
            expired_keys = [ts for ts in valid_ts_keys if ts < cutoff_iso]
            if expired_keys:
                for ts in expired_keys:
                    record_expired_snapshot(s_id, ts, snaps[ts], server_start_date)
                    del snaps[ts]
                meta["last_archived_ts"] = max(meta.get("last_archived_ts", ""), max(expired_keys))
                servers_dirty = True
                meta_dirty = True

    if archived_data_by_date:
        archive_expired_server_data(archived_data_by_date, current_data)
    if meta_dirty:
        save_server_meta()
    compress_finalized_archives(current_data)
    return servers_dirty

UPSTREAM_SERVERS_URL = "https://hydrogen.realisticbwr.org/api/public/servers"
UPSTREAM_RATE_LIMIT_BACKOFF_SECONDS = 60.0
UPSTREAM_RETRY_AFTER_BUFFER_SECONDS = 2.0
_upstream_rate_limit_lock = threading.Lock()
_upstream_rate_limit_until: float = 0.0
_upstream_rate_limit_reason: str = ""
_upstream_rate_limit_state: dict[str, Any] = {
    "limit": None,
    "remaining": None,
    "reset_epoch": None,
    "updated_at": None,
}


def _get_upstream_backoff_remaining() -> float:
    with _upstream_rate_limit_lock:
        return max(0.0, _upstream_rate_limit_until - time.monotonic())


def _get_upstream_backoff_info() -> tuple[float, str]:
    with _upstream_rate_limit_lock:
        rem = max(0.0, _upstream_rate_limit_until - time.monotonic())
        reason = _upstream_rate_limit_reason if rem > 0 else ""
        return rem, reason


def get_upstream_rate_limit_state() -> dict[str, Any]:
    with _upstream_rate_limit_lock:
        rem = max(0.0, _upstream_rate_limit_until - time.monotonic())
        return {
            **_upstream_rate_limit_state,
            "backoff_remaining_seconds": round(rem, 2),
            "backoff_reason": _upstream_rate_limit_reason if rem > 0 else "",
        }


def _get_header_ci(headers: Any, name: str) -> str | None:
    if headers is None:
        return None
    raw: Any = None
    try:
        raw = headers.get(name)
    except Exception:
        raw = None
    if raw is None and hasattr(headers, "items"):
        target = name.lower()
        try:
            for k, v in headers.items():
                if str(k).lower() == target:
                    raw = v
                    break
        except Exception:
            raw = None
    if raw is None:
        return None
    val = str(raw).strip()
    return val if val else None


def _parse_http_date_epoch(raw: str | None) -> float | None:
    if not raw:
        return None
    try:
        dt = parsedate_to_datetime(raw)
        if dt is not None:
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.timestamp()
    except Exception:
        pass
    return None


def _parse_ratelimit_headers(headers: Any) -> dict[str, Any]:
    limit: int | None = None
    remaining: int | None = None
    reset_epoch: float | None = None
    reset_wait_seconds: float | None = None

    raw_limit = _get_header_ci(headers, "x-ratelimit-limit")
    if raw_limit is not None:
        try:
            limit = int(float(raw_limit))
        except ValueError:
            pass

    raw_remaining = _get_header_ci(headers, "x-ratelimit-remaining")
    if raw_remaining is not None:
        try:
            remaining = int(float(raw_remaining))
        except ValueError:
            pass

    raw_reset = _get_header_ci(headers, "x-ratelimit-reset")
    if raw_reset is not None:
        try:
            reset_val = float(raw_reset)
            if math.isfinite(reset_val) and reset_val >= 0:
                server_date_epoch = _parse_http_date_epoch(_get_header_ci(headers, "date"))
                ref_now = server_date_epoch if server_date_epoch is not None else time.time()
                if reset_val >= 1_000_000_000:
                    reset_epoch = reset_val
                    reset_wait_seconds = max(0.0, reset_val - ref_now)
                else:
                    reset_epoch = ref_now + reset_val
                    reset_wait_seconds = reset_val
        except ValueError:
            pass

    return {
        "limit": limit,
        "remaining": remaining,
        "reset_epoch": reset_epoch,
        "reset_wait_seconds": reset_wait_seconds,
        "raw_reset": raw_reset,
    }


def _parse_retry_after_wait_seconds(headers: Any) -> tuple[float, str | None, bool]:
    raw_str = _get_header_ci(headers, "retry-after")
    if raw_str is None:
        return UPSTREAM_RATE_LIMIT_BACKOFF_SECONDS, None, False

    try:
        secs = float(raw_str)
        if math.isfinite(secs) and secs >= 0:
            return secs + UPSTREAM_RETRY_AFTER_BUFFER_SECONDS, raw_str, True
    except ValueError:
        pass

    retry_epoch = _parse_http_date_epoch(raw_str)
    if retry_epoch is not None:
        server_date_epoch = _parse_http_date_epoch(_get_header_ci(headers, "date"))
        ref_now = server_date_epoch if server_date_epoch is not None else time.time()
        delta = max(0.0, retry_epoch - ref_now)
        return delta + UPSTREAM_RETRY_AFTER_BUFFER_SECONDS, raw_str, True

    return UPSTREAM_RATE_LIMIT_BACKOFF_SECONDS, raw_str, False


def _update_upstream_rate_limit_from_headers(url: str, headers: Any = None, is_429: bool = False) -> None:
    global _upstream_rate_limit_until, _upstream_rate_limit_reason
    rl = _parse_ratelimit_headers(headers)
    limit = rl["limit"]
    remaining = rl["remaining"]
    reset_epoch = rl["reset_epoch"]
    reset_wait_seconds = rl["reset_wait_seconds"]
    now_mono = time.monotonic()

    with _upstream_rate_limit_lock:
        if limit is not None:
            _upstream_rate_limit_state["limit"] = limit
        if remaining is not None:
            _upstream_rate_limit_state["remaining"] = remaining
        if reset_epoch is not None:
            _upstream_rate_limit_state["reset_epoch"] = reset_epoch
        if limit is not None or remaining is not None or reset_epoch is not None:
            _upstream_rate_limit_state["updated_at"] = time.time()

    if is_429:
        wait_seconds, raw_retry_after, used_retry_after = _parse_retry_after_wait_seconds(headers)
        source_desc = ""
        if used_retry_after:
            source_desc = f"Retry-After: {raw_retry_after}"
        elif reset_wait_seconds is not None:
            wait_seconds = reset_wait_seconds + UPSTREAM_RETRY_AFTER_BUFFER_SECONDS
            source_desc = f"x-ratelimit-reset: {rl['raw_reset']}"
        else:
            wait_seconds = UPSTREAM_RATE_LIMIT_BACKOFF_SECONDS

        with _upstream_rate_limit_lock:
            _upstream_rate_limit_until = max(_upstream_rate_limit_until, now_mono + wait_seconds)
            _upstream_rate_limit_reason = "429 backoff"

        if source_desc:
            logger.warning(
                f"Upstream {url} returned 429 Too Many Requests ({source_desc}); "
                f"waiting {wait_seconds:.1f}s (+{UPSTREAM_RETRY_AFTER_BUFFER_SECONDS:.0f}s buffer) before sending another request."
            )
        else:
            logger.warning(
                f"Upstream {url} returned 429 Too Many Requests (no Retry-After or x-ratelimit-reset header); "
                f"waiting {wait_seconds:.0f}s before sending another request."
            )
        return

    if remaining is not None and remaining <= 0:
        if reset_wait_seconds is not None:
            wait_seconds = reset_wait_seconds + UPSTREAM_RETRY_AFTER_BUFFER_SECONDS
            detail = f"x-ratelimit-reset: {rl['raw_reset']}"
        else:
            wait_seconds = UPSTREAM_RATE_LIMIT_BACKOFF_SECONDS
            detail = "no x-ratelimit-reset header"

        with _upstream_rate_limit_lock:
            _upstream_rate_limit_until = max(_upstream_rate_limit_until, now_mono + wait_seconds)
            _upstream_rate_limit_reason = "x-ratelimit-remaining=0"

        limit_label = str(limit) if limit is not None else "?"
        logger.info(
            f"Upstream {url} rate-limit budget exhausted (x-ratelimit-remaining=0/{limit_label}, {detail}); "
            f"pausing requests for {wait_seconds:.1f}s (+{UPSTREAM_RETRY_AFTER_BUFFER_SECONDS:.0f}s buffer) until reset."
        )


def _trigger_upstream_rate_limit_backoff(url: str, headers: Any = None) -> None:
    _update_upstream_rate_limit_from_headers(url, headers=headers, is_429=True)


def pull_server_checker_data() -> bool:
    remaining, reason = _get_upstream_backoff_info()
    if remaining > 0:
        logger.info(f"Skipping upstream server fetch due to {reason or 'rate-limit'} ({remaining:.1f}s remaining).")
        return False

    url = UPSTREAM_SERVERS_URL
    response = None
    try:
        resp = requests.get(url, headers={"User-Agent": "RBWR-Server-Checker/1.0 (RBWR Utilities)"}, timeout=60)
        _update_upstream_rate_limit_from_headers(url, getattr(resp, "headers", None), is_429=(resp.status_code == 429))
        if resp.status_code == 429:
            return False
        if resp.status_code == 200:
            response = resp
        else:
            logger.warning(f"Upstream {url} returned status {resp.status_code}.")
    except Exception as e:
        logger.warning(f"Failed to fetch {url}: {e}")

    if not response or response.status_code != 200:
        logger.warning("Server endpoint failed or timed out.")
        return False

    try:
        resp_json = response.json()
    except Exception as e:
        logger.error(f"Failed to decode server response JSON: {e}")
        return False

    with _sc_lock:
        raw_current = get_sc_data("servers.json") or {}
        current_data = {jid: dict(snaps) for jid, snaps in safe_dict_items(raw_current)}
        servers_list = resp_json.get("data", {}).get("servers", [])

        global _sc_latest_data
        _sc_latest_data = resp_json
        for s in _sc_latest_data.get("data", {}).get("servers", []):
            st = s.get("state")
            jid_s = s.get("jobId")
            snaps_s = current_data.get(jid_s) if jid_s else None
            if isinstance(st, dict):
                if isinstance(st.get("Unit2"), dict):
                    ensure_unit_output_mw(st["Unit2"])
                    ensure_unit_fuel_level("Unit2", st["Unit2"])
                    est_u2 = estimate_next_recirc_for_unit(st["Unit2"], 2, snapshots=snaps_s)
                    if est_u2 is not None:
                        st["Unit2"]["estimated_next_recirc"] = est_u2
                if isinstance(st.get("Unit1"), dict):
                    ensure_unit_output_mw(st["Unit1"])
                    ensure_unit_fuel_level("Unit1", st["Unit1"])
                    est_u1 = estimate_next_recirc_for_unit(st["Unit1"], 1, snapshots=snaps_s)
                    if est_u1 is not None:
                        st["Unit1"]["estimated_next_recirc"] = est_u1
        save_sc_data(_sc_latest_data, LATEST_SERVERS_CACHE_FILE)

        persistent_data = load_persistent_servers()
        persistent_ids = set(persistent_data.get("persistent", {}).keys())
        meta_dirty = False

        for server in servers_list:
            job_id = server.get("jobId")
            if not job_id:
                continue
            if job_id not in current_data:
                current_data[job_id] = {}

            raw_state = server.get("state")
            if not isinstance(raw_state, dict):
                continue

            state = raw_state.copy()
            misc_data = state.get("Misc")
            if isinstance(misc_data, dict):
                tot_pps = misc_data.get("Total points/second")
                if tot_pps is not None:
                    state["Total points/second"] = tot_pps
            state.pop("Misc", None)

            owner_id = server.get("privateServerOwnerId")
            owner_id = str(owner_id).strip() if owner_id not in (None, "", 0, "0", "None", "null", False, "private") else None

            explicit_priv = _extract_explicit_is_private(server)
            if explicit_priv is None:
                explicit_priv = _extract_explicit_is_private(state)
            if explicit_priv is not None:
                is_priv = explicit_priv
            elif owner_id is not None:
                is_priv = True
            elif job_id in _sc_server_meta and _sc_server_meta[job_id].get("is_private") is not None:
                is_priv = bool(_sc_server_meta[job_id]["is_private"])
            else:
                is_priv = False

            state["IsPrivate"] = is_priv
            state["privateServerOwnerId"] = owner_id if (is_priv and owner_id is not None) else None
            if server.get("id"):
                state["ServerId"] = server.get("id")

            existing_meta = _sc_server_meta.setdefault(job_id, {})
            if (
                existing_meta.get("is_private") is not is_priv
                or existing_meta.get("privateServerOwnerId") != state["privateServerOwnerId"]
                or (server.get("id") and existing_meta.get("id") != server.get("id"))
            ):
                existing_meta["is_private"] = is_priv
                existing_meta["privateServerOwnerId"] = state["privateServerOwnerId"]
                existing_meta["server_type"] = "Private Server" if is_priv else "Public Server"
                if server.get("id"):
                    existing_meta["id"] = server.get("id")
                meta_dirty = True

            if is_priv:
                state.pop("PlayerCount", None)
            else:
                upstream_pc = server.get("playerCount")
                if upstream_pc is None:
                    upstream_pc = raw_state.get("PlayerCount")
                if isinstance(upstream_pc, (int, float)) and not isinstance(upstream_pc, bool) and upstream_pc >= 0:
                    player_count = int(upstream_pc)
                    state["PlayerCount"] = player_count
                    if player_count > 0:
                        existing_meta["last_player_count"] = player_count
                        meta_dirty = True
                else:
                    state.pop("PlayerCount", None)

            for unit in ("Unit1", "Unit2"):
                unit_state = state.get(unit)
                if isinstance(unit_state, dict):
                    unit_dict = {}
                    scram_active = bool(unit_state.get("Reactor Scram State") or unit_state.get("SCRAM"))
                    trip_active = bool(unit_state.get("TurbineTrip") or unit_state.get("Turbine Trip"))
                    for k, v in unit_state.items():
                        if k in SERVER_CHECKER_PURGE_KEYS:
                            continue
                        if k in ("Reactor Scram State", "SCRAM"):
                            if scram_active:
                                unit_dict["Reactor Scram State"] = True
                            continue
                        if k in ("TurbineTrip", "Turbine Trip"):
                            if trip_active:
                                unit_dict["TurbineTrip"] = True
                            continue
                        if k == "SCRAMreason":
                            if scram_active and isinstance(v, str) and v.strip():
                                unit_dict["SCRAMreason"] = v.strip()
                            continue
                        if k == "TRIPreason":
                            if trip_active and isinstance(v, str) and v.strip():
                                unit_dict["TRIPreason"] = v.strip()
                            continue
                        if isinstance(v, (int, float)) and not isinstance(v, bool):
                            prec = SERVER_CHECKER_FIELD_PRECISION.get(k, 2)
                            unit_dict[k] = round(v, prec) if prec is not None else v
                        else:
                            unit_dict[k] = v
                    ensure_unit_output_mw(unit_dict)
                    ensure_unit_fuel_level(unit, unit_dict)
                    state[unit] = unit_dict
                else:
                    state[unit] = {}

            heartbeat = server.get("lastHeartbeat", datetime.now(timezone.utc).isoformat())
            _sc_server_meta.setdefault(job_id, {}).setdefault("start_timestamp", heartbeat)
            current_data[job_id].pop("_is_archived", None)
            current_data[job_id][heartbeat] = state

            meta_record = build_server_metadata(
                job_id=job_id,
                snapshots=current_data[job_id],
                server_raw=server,
                existing_meta=_sc_server_meta.get(job_id),
            )
            current_data[job_id]["_meta"] = meta_record
            _sc_server_meta[job_id] = meta_record
            meta_dirty = True

        for s_id, s_snaps in current_data.items():
            if isinstance(s_snaps, dict) and "_meta" not in s_snaps:
                m_rec = build_server_metadata(s_id, s_snaps, existing_meta=_sc_server_meta.get(s_id))
                s_snaps["_meta"] = m_rec
                _sc_server_meta[s_id] = m_rec
                meta_dirty = True

        servers_dirty = bool(servers_list)
        if prune_and_archive_servers_data(current_data, persistent_ids):
            servers_dirty = True

        if servers_dirty:
            save_sc_data(current_data, "servers.json")
        if meta_dirty:
            save_server_meta()

        raw_global = get_sc_data("global.json") or {}
        global_data = dict(raw_global)
        stats_payload = resp_json.get("data", {}).get("stats", {})
        if stats_payload:
            clean_stats = _sanitize_global_stats_payload(stats_payload, servers_list)
            global_data[str(datetime.now(timezone.utc).isoformat())] = clean_stats
            save_sc_data(global_data, "global.json")

        global _last_cache_eviction_ts
        mono_now = time.monotonic()
        if mono_now - _last_cache_eviction_ts >= 300.0:
            _last_cache_eviction_ts = mono_now
            evicted = evict_stale_caches()
            if evicted["archives"] or evicted["files"]:
                trim_process_memory(run_gc=True)

        return True


def _sanitize_global_stats_payload(stats_payload: Any, servers_list: list) -> dict:
    MAX_GLOBAL_UNIT_MW = 500_000.0
    MIN_GLOBAL_UNIT_MW = -1_000.0
    MAX_GLOBAL_UNIT_PPS = 1_000.0
    MIN_GLOBAL_UNIT_PPS = -1_000.0
    MAX_SINGLE_UNIT_MW = 10_000.0
    MIN_SINGLE_UNIT_MW = -1_000.0
    MAX_SINGLE_UNIT_PPS = 10.0
    MIN_SINGLE_UNIT_PPS = -1_000.0

    def _is_sane_stats(payload: Any) -> bool:
        if not isinstance(payload, dict):
            return False
        for ukey in ("unit1", "unit2"):
            u = payload.get(ukey)
            if not isinstance(u, dict):
                return False
            try:
                mw = float(u.get("megawatts", 0))
                pps = float(u.get("pointsPerSecond", 0))
            except (TypeError, ValueError):
                return False
            if not (math.isfinite(mw) and math.isfinite(pps)):
                return False
            if mw < MIN_GLOBAL_UNIT_MW or mw > MAX_GLOBAL_UNIT_MW or pps < MIN_GLOBAL_UNIT_PPS or pps > MAX_GLOBAL_UNIT_PPS:
                return False
        return True

    if _is_sane_stats(stats_payload):
        return stats_payload

    u1_mw_sum = 0.0
    u2_mw_sum = 0.0
    u1_pps_sum = 0.0
    u2_pps_sum = 0.0
    for srv in servers_list or []:
        if not isinstance(srv, dict):
            continue
        st = srv.get("state")
        if not isinstance(st, dict):
            continue
        for ukey, is_u1 in (("Unit1", True), ("Unit2", False)):
            u = st.get(ukey)
            if not isinstance(u, dict):
                continue
            mw = safe_float(u.get("Output (MW)", u.get("Output", u.get("PradDoSieci", u.get("Power", 0)))), 0.0)
            pps = safe_float(u.get("Points/second", u.get("pointsPerSecond", 0)), 0.0)
            if math.isfinite(mw) and MIN_SINGLE_UNIT_MW <= mw <= MAX_SINGLE_UNIT_MW:
                if is_u1:
                    u1_mw_sum += mw
                else:
                    u2_mw_sum += mw
            if math.isfinite(pps) and MIN_SINGLE_UNIT_PPS <= pps <= MAX_SINGLE_UNIT_PPS:
                if is_u1:
                    u1_pps_sum += pps
                else:
                    u2_pps_sum += pps

    logger.warning(
        f"[ServerChecker] Upstream global stats contained offscale/invalid values; "
        f"recomputed clean global totals (U1={u1_mw_sum:.1f} MW, U2={u2_mw_sum:.1f} MW)."
    )
    return {
        "unit1": {"megawatts": round(u1_mw_sum, 2), "pointsPerSecond": round(u1_pps_sum, 2)},
        "unit2": {"megawatts": round(u2_mw_sum, 2), "pointsPerSecond": round(u2_pps_sum, 2)},
    }

def convert_ISO_to_secs(timestamp_str: str, now: Optional[datetime] = None) -> int:
    try:
        dt = datetime.fromisoformat(timestamp_str.replace("Z", "+00:00"))
        if now is None:
            now = datetime.now(timezone.utc)
        age_seconds = (now - dt).total_seconds()
        return max(0, round(age_seconds))
    except Exception:
        return 0

def format_uptime_duration(seconds: float) -> str:
    s = max(0, int(round(seconds)))
    if s < 60:
        return f"{s}s"
    if s < 3600:
        m = s // 60
        rem_s = s % 60
        return f"{m}m {rem_s}s" if rem_s > 0 else f"{m}m"
    h = s // 3600
    rem_m = (s % 3600) // 60
    return f"{h}h {rem_m}m" if rem_m > 0 else f"{h}h"

def format_heartbeat_age(seconds: Any) -> str:
    if seconds is None:
        return "N/A"
    try:
        s = max(0, int(round(float(seconds))))
    except (ValueError, TypeError):
        return "N/A"

    if s < 60:
        return f"{s}s ago"
    if s < 3600:
        m = s // 60
        rem_s = s % 60
        return f"{m}m {rem_s}s ago" if rem_s > 0 else f"{m}m ago"
    if s < 86400:
        h = s // 3600
        rem_m = (s % 3600) // 60
        return f"{h}h {rem_m}m ago" if rem_m > 0 else f"{h}h ago"
    if s < 604800:
        d = s // 86400
        rem_h = (s % 86400) // 3600
        return f"{d}d {rem_h}h ago" if rem_h > 0 else f"{d}d ago"
    if s < 2592000:
        w = s // 604800
        rem_d = (s % 604800) // 86400
        return f"{w}w {rem_d}d ago" if rem_d > 0 else f"{w}w ago"
    if s < 31536000:
        mo = s // 2592000
        rem_d = (s % 2592000) // 86400
        rem_w = rem_d // 7
        return f"{mo}mo {rem_w}w ago" if rem_w > 0 else (f"{mo}mo {rem_d}d ago" if rem_d > 0 else f"{mo}mo ago")
    y = s // 31536000
    rem_mo = (s % 31536000) // 2592000
    return f"{y}y {rem_mo}mo ago" if rem_mo > 0 else f"{y}y ago"

def get_server_uptime_seconds(snapshots: Any, is_historical: bool, age_sec: Optional[float] = None) -> int:
    if not snapshots or not isinstance(snapshots, dict):
        return 0
    try:
        valid_ts_keys = [k for k in safe_dict_keys(snapshots) if not k.startswith("_")]
        if not valid_ts_keys:
            return 0
        first_ts = min(valid_ts_keys)
        latest_ts = max(valid_ts_keys)
        first_sec_ago = convert_ISO_to_secs(first_ts)
        latest_sec_ago = convert_ISO_to_secs(latest_ts) if age_sec is None else age_sec
        if is_historical:
            return max(0, int(first_sec_ago - latest_sec_ago))
        return max(0, int(first_sec_ago))
    except Exception:
        return 0

SERVER_HEARTBEAT_ACTIVE_THRESHOLD_SECONDS = 300

def is_server_historical(job_id: str, snapshots: Any = None, latest_state: Any = None, is_private: Optional[bool] = None, age_sec: Optional[float] = None) -> bool:
    if age_sec is None:
        if snapshots and isinstance(snapshots, dict):
            valid_ts = [k for k in safe_dict_keys(snapshots) if not k.startswith("_")]
            age_sec = convert_ISO_to_secs(max(valid_ts)) if valid_ts else 0
        else:
            age_sec = 0

    return age_sec > SERVER_HEARTBEAT_ACTIVE_THRESHOLD_SECONDS

def get_sc_latest_pps_map() -> dict[str, float]:
    pps_map: dict[str, float] = {}
    latest = get_latest_servers_data()
    if latest and isinstance(latest, dict):
        try:
            for s in latest.get("data", {}).get("servers", []):
                jid = s.get("jobId")
                if jid:
                    st = s.get("state") or {}
                    misc = st.get("Misc") or {}
                    pps = misc.get("Total points/second")
                    if pps is not None:
                        try:
                            pps_map[jid] = float(pps)
                        except (ValueError, TypeError):
                            pass
        except Exception:
            pass
    return pps_map

def get_unit_output_mw(unit_dict: Any) -> float:
    if not isinstance(unit_dict, dict):
        return 0.0
    for k in ("Output (MW)", "PradDoSieci", "Output", "Power", "megawatts", "output_mw"):
        v = unit_dict.get(k)
        if v is not None:
            try:
                return float(v)
            except (ValueError, TypeError):
                continue
    return 0.0

def calculate_server_points_rate(
    unit1: Any,
    unit2: Any,
    job_id: Optional[str] = None,
    total_pps: Any = None,
    latest_state: Any = None,
    pps_map: Optional[dict[str, float]] = None,
) -> dict[str, Any]:
    if not isinstance(unit1, dict):
        unit1 = {}
    if not isinstance(unit2, dict):
        unit2 = {}

    u1_aprm = safe_float(unit1.get("APRM", 0), 0.0)
    u2_aprm = safe_float(unit2.get("APRM", 0), 0.0)
    u1_running = u1_aprm > 5.0
    u2_running = u2_aprm > 5.0

    resolved_total_pps = safe_demand_numeric(total_pps)
    if resolved_total_pps is None and pps_map and job_id and job_id in pps_map:
        resolved_total_pps = pps_map[job_id]

    if resolved_total_pps is None and job_id:
        latest = get_latest_servers_data()
        if latest and isinstance(latest, dict):
            try:
                for s in latest.get("data", {}).get("servers", []):
                    if s.get("jobId") == job_id:
                        st = s.get("state") or {}
                        misc = st.get("Misc") or {}
                        pps_val = misc.get("Total points/second")
                        if pps_val is not None:
                            resolved_total_pps = float(pps_val)
                        break
            except Exception:
                pass

    if resolved_total_pps is None and isinstance(latest_state, dict):
        pps_val = latest_state.get("Total points/second")
        if pps_val is None and isinstance(latest_state.get("Misc"), dict):
            pps_val = latest_state["Misc"].get("Total points/second")
        if pps_val is not None:
            resolved_total_pps = safe_demand_numeric(pps_val)

    u1_rate = safe_float(unit1.get("PointsPerSecond", 0), 0.0)
    u2_rate = safe_float(unit2.get("PointsPerSecond", 0), 0.0)

    if resolved_total_pps is None and (u1_rate > 0 or u2_rate > 0):
        resolved_total_pps = u1_rate + u2_rate

    if resolved_total_pps is not None:
        total_rate = max(0.0, resolved_total_pps)
        demand_rate = max(0.0, total_rate - (u1_rate + u2_rate))
        points_rate = round(total_rate, 2)
        points_rate_str = f"{total_rate:.2f} pts/s"
    else:
        demand_rate = None
        points_rate = None
        points_rate_str = "N/A"

    return {
        "u1_running": u1_running,
        "u2_running": u2_running,
        "u1_aprm": u1_aprm,
        "u2_aprm": u2_aprm,
        "u1_rate": u1_rate,
        "u2_rate": u2_rate,
        "demand_rate": demand_rate,
        "points_rate": points_rate,
        "points_rate_str": points_rate_str,
    }

def _build_unit_card_summary(snapshots: dict, unit_key: str, unit_dict: dict, is_running: bool, unit_rate: float) -> dict:
    demand_key = "DemandU1" if unit_key == "Unit1" else "DemandU2"
    stats = get_card_unit_fuel_stats(snapshots, unit_key, unit_dict)
    return {
        "demand": safe_demand_numeric(unit_dict.get(demand_key) if unit_dict.get(demand_key) is not None else unit_dict.get("Demand")),
        "demand_time_left": safe_float(unit_dict.get("Demand Time Left", 0), 0.0),
        "aprm": safe_float(unit_dict.get("APRM", 0), 0.0),
        "reactor_temp": safe_float(unit_dict.get("Reactor Temp", 0), 0.0),
        "output_mw": round(get_unit_output_mw(unit_dict), 1),
        "is_running": is_running,
        "points_rate": unit_rate,
        **stats,
    }

def get_active_cards_base(servers_data: dict, persistent_ids: set) -> list[dict]:
    global _sc_active_cards_base, _sc_active_cards_key
    sync_cross_process_caches()
    cache_key = (id(servers_data), len(servers_data), len(persistent_ids), int(time.time() // 30))
    with _sc_active_lock:
        if _sc_active_cards_base is not None and _sc_active_cards_key == cache_key:
            return _sc_active_cards_base

    now_utc = datetime.now(timezone.utc)
    pps_map = get_sc_latest_pps_map()
    cards = []
    server_items = safe_dict_items(servers_data)
    server_items.sort(key=lambda x: str(x[0]))
    for job_id, snapshots in server_items:
        if not snapshots or not isinstance(snapshots, dict):
            continue
        valid_ts_keys = [k for k in safe_dict_keys(snapshots) if not k.startswith("_")]
        if not valid_ts_keys:
            continue
        latest_timestamp = max(valid_ts_keys)
        latest_state = snapshots.get(latest_timestamp)
        if not latest_state or not isinstance(latest_state, dict):
            continue
        age_sec = convert_ISO_to_secs(latest_timestamp, now=now_utc)
        is_persistent = job_id in persistent_ids
        is_private = get_server_visibility(job_id, snapshots, latest_state, is_active=(age_sec <= SERVER_HEARTBEAT_ACTIVE_THRESHOLD_SECONDS))
        is_historical = is_server_historical(job_id, snapshots, latest_state, is_private=is_private, age_sec=age_sec)

        meta = (snapshots.get("_meta") or _sc_server_meta.get(job_id, {})) if isinstance(snapshots, dict) else (_sc_server_meta.get(job_id, {}) or {})
        raw_card_owner = (
            meta.get("privateServerOwnerId")
            or (latest_state.get("privateServerOwnerId") if isinstance(latest_state, dict) else None)
        ) if is_private else None
        card_owner_id = raw_card_owner if raw_card_owner not in (None, "", "private", "None", "null") else None

        if is_historical and not is_persistent:
            continue

        if is_private:
            player_count = None
            max_players = None
        else:
            player_count = get_server_player_count(job_id, snapshots, latest_state, is_private=False)
            max_players = 12 if player_count is not None else None

        first_timestamp = min(valid_ts_keys)
        uptime_sec = get_server_uptime_seconds(snapshots, is_historical, age_sec)
        j_parts = [p for p in job_id.split("-") if p]
        short_id = f"{j_parts[1]}-{j_parts[2]}" if len(j_parts) >= 3 else ""

        unit1 = latest_state.get("Unit1", {})
        unit2 = latest_state.get("Unit2", {})
        pts_info = calculate_server_points_rate(unit1, unit2, job_id=job_id, latest_state=latest_state, pps_map=pps_map)
        top_score = calculate_server_top_score(snapshots, now_utc=now_utc)

        cards.append({
            "job_id": job_id,
            "short_id": short_id,
            "is_private": is_private,
            "privateServerOwnerId": card_owner_id,
            "is_persistent": is_persistent,
            "is_historical": is_historical,
            "is_archived": False,
            "player_count": player_count,
            "max_players": max_players,
            "raw_timestamp": latest_timestamp,
            "first_timestamp": first_timestamp,
            "age_seconds": age_sec,
            "latest_timestamp": format_heartbeat_age(age_sec),
            "uptime_seconds": uptime_sec,
            "uptime_str": format_uptime_duration(uptime_sec),
            "snapshot_count": len(valid_ts_keys),
            "points_rate": pts_info["points_rate"],
            "points_rate_str": pts_info["points_rate_str"],
            "top_score": top_score,
            "u1_running": pts_info["u1_running"],
            "u2_running": pts_info["u2_running"],
            "unit1": _build_unit_card_summary(snapshots, "Unit1", unit1, pts_info["u1_running"], pts_info["u1_rate"]),
            "unit2": _build_unit_card_summary(snapshots, "Unit2", unit2, pts_info["u2_running"], pts_info["u2_rate"]),
        })

    with _sc_active_lock:
        _sc_active_cards_base = cards
        _sc_active_cards_key = cache_key

    return cards

def get_historical_cards_base(servers_data: dict, persistent_ids: set) -> list[dict]:
    global _sc_historical_cards_base, _sc_historical_cards_key
    sync_cross_process_caches()
    cache_key = (id(servers_data), len(servers_data), len(persistent_ids), int(time.time() // 30))
    with _sc_historical_lock:
        if _sc_historical_cards_base is not None and _sc_historical_cards_key == cache_key:
            return _sc_historical_cards_base

    now_utc = datetime.now(timezone.utc)
    pps_map = get_sc_latest_pps_map()
    base_cards = []
    for job_id, snapshots in safe_dict_items(servers_data):
        if not snapshots or not isinstance(snapshots, dict):
            continue
        valid_ts_keys = [k for k in safe_dict_keys(snapshots) if not k.startswith("_")]
        if not valid_ts_keys:
            continue
        latest_timestamp = max(valid_ts_keys)
        latest_state = snapshots.get(latest_timestamp)
        if not latest_state or not isinstance(latest_state, dict):
            continue
        age_sec = convert_ISO_to_secs(latest_timestamp, now=now_utc)

        is_persistent = job_id in persistent_ids
        is_private = get_server_visibility(job_id, snapshots, latest_state, is_active=(age_sec <= SERVER_HEARTBEAT_ACTIVE_THRESHOLD_SECONDS))
        is_historical = is_server_historical(job_id, snapshots, latest_state, is_private=is_private, age_sec=age_sec)
        if not is_historical:
            continue

        if is_private:
            player_count = None
            max_players = None
        else:
            player_count = get_server_player_count(job_id, snapshots, latest_state, is_private=False)
            max_players = 12 if player_count is not None else None

        j_parts = [p for p in job_id.split("-") if p]
        short_id = f"{j_parts[1]}-{j_parts[2]}" if len(j_parts) >= 3 else ""

        first_timestamp = min(valid_ts_keys)
        uptime_sec = get_server_uptime_seconds(snapshots, is_historical, age_sec)
        unit1 = latest_state.get("Unit1", {})
        unit2 = latest_state.get("Unit2", {})
        pts_info = calculate_server_points_rate(unit1, unit2, job_id=job_id, latest_state=latest_state, pps_map=pps_map)
        top_score = calculate_server_top_score(snapshots, now_utc=now_utc)

        base_cards.append({
            "job_id": job_id,
            "short_id": short_id,
            "is_private": is_private,
            "is_persistent": is_persistent,
            "is_historical": True,
            "is_archived": False,
            "player_count": player_count,
            "max_players": max_players,
            "raw_timestamp": latest_timestamp,
            "first_timestamp": first_timestamp,
            "age_seconds": age_sec,
            "latest_timestamp": format_heartbeat_age(age_sec),
            "uptime_seconds": uptime_sec,
            "uptime_str": format_uptime_duration(uptime_sec),
            "snapshot_count": len(valid_ts_keys),
            "points_rate": pts_info["points_rate"],
            "points_rate_str": pts_info["points_rate_str"],
            "top_score": top_score,
            "u1_running": pts_info["u1_running"],
            "u2_running": pts_info["u2_running"],
            "unit1": _build_unit_card_summary(snapshots, "Unit1", unit1, pts_info["u1_running"], pts_info["u1_rate"]),
            "unit2": _build_unit_card_summary(snapshots, "Unit2", unit2, pts_info["u2_running"], pts_info["u2_rate"]),
        })

    with _sc_historical_lock:
        _sc_historical_cards_base = base_cards
        _sc_historical_cards_key = cache_key

    return base_cards

def sort_historical_cards(cards: list[dict], sort_option: str = "top_servers") -> list[dict]:
    s = (sort_option or "top_servers").strip().lower()
    out = list(cards)
    if s == "players_desc":
        out.sort(key=lambda c: (c.get("player_count") or 0, c.get("snapshot_count", 0)), reverse=True)
    elif s == "players_asc":
        out.sort(key=lambda c: (c.get("player_count") or 0, c.get("snapshot_count", 0)))
    elif s == "snapshots_desc":
        out.sort(key=lambda c: (c.get("snapshot_count", 0), c.get("player_count") or 0), reverse=True)
    elif s == "snapshots_asc":
        out.sort(key=lambda c: (c.get("snapshot_count", 0), c.get("player_count") or 0))
    elif s == "points_desc":
        out.sort(key=lambda c: (c.get("points_rate") or 0.0, c.get("uptime_seconds", 0)), reverse=True)
    elif s == "running_first":
        out.sort(key=lambda c: (1 if (c.get("u1_running") or c.get("u2_running")) else 0, c.get("points_rate") or 0.0), reverse=True)
    elif s == "oldest":
        out.sort(key=lambda c: (c.get("uptime_seconds", 0), c.get("player_count") or 0), reverse=True)
    elif s == "newest":
        out.sort(key=lambda c: (c.get("uptime_seconds", 0), -(c.get("player_count") or 0)))
    elif s == "public_first":
        out.sort(key=lambda c: (1 if c.get("is_private") else 0, -c.get("uptime_seconds", 0)))
    elif s == "private_first":
        out.sort(key=lambda c: (0 if c.get("is_private") else 1, -c.get("uptime_seconds", 0)))
    else:
        out.sort(key=lambda c: (c.get("top_score") or 0.0, c.get("points_rate") or 0.0, c.get("uptime_seconds", 0)), reverse=True)
    return out

def build_server_cards(data: dict, search_query: Optional[str] = None, is_archived: bool = False, exact_search_only: bool = True) -> list[dict]:
    if not data:
        return []
    sync_cross_process_caches()
    persistent_data = load_persistent_servers()
    persistent_ids = set(persistent_data.get("persistent", {}).keys())
    clean_query = (search_query or "").strip()

    if not clean_query and not is_archived:
        return list(get_active_cards_base(data, persistent_ids))

    cards = []
    now_utc = datetime.now(timezone.utc)
    pps_map = get_sc_latest_pps_map()
    data_items = safe_dict_items(data)
    data_items.sort(key=lambda x: str(x[0]))
    for job_id, snapshots in data_items:
        if not snapshots or not isinstance(snapshots, dict):
            continue
        valid_ts_keys = [k for k in safe_dict_keys(snapshots) if not k.startswith("_")]
        if not valid_ts_keys:
            continue
        latest_timestamp = max(valid_ts_keys)
        latest_state = snapshots.get(latest_timestamp)
        if not latest_state or not isinstance(latest_state, dict):
            continue
        unit1 = latest_state.get("Unit1", {})
        unit2 = latest_state.get("Unit2", {})

        age_sec = convert_ISO_to_secs(latest_timestamp, now=now_utc)
        is_persistent = job_id in persistent_ids
        is_private = get_server_visibility(job_id, snapshots, latest_state, is_active=(age_sec <= SERVER_HEARTBEAT_ACTIVE_THRESHOLD_SECONDS))

        meta = (snapshots.get("_meta") or _sc_server_meta.get(job_id, {})) if isinstance(snapshots, dict) else (_sc_server_meta.get(job_id, {}) or {})
        raw_card_owner = (
            meta.get("privateServerOwnerId")
            or (latest_state.get("privateServerOwnerId") if isinstance(latest_state, dict) else None)
        ) if is_private else None
        card_owner_id = raw_card_owner if raw_card_owner not in (None, "", "private", "None", "null") else None

        server_is_archived = is_archived or (isinstance(snapshots, dict) and bool(snapshots.get("_is_archived", False)))
        is_historical = is_server_historical(job_id, snapshots, latest_state, is_private=is_private, age_sec=age_sec) or server_is_archived
        if is_private:
            player_count = None
            max_players = None
        else:
            player_count = get_server_player_count(job_id, snapshots, latest_state, is_private=False)
            max_players = 12 if player_count is not None else None

        if (is_historical or server_is_archived) and not is_persistent:
            if exact_search_only:
                if not is_exact_job_or_server_id_match(clean_query, job_id):
                    continue
            elif clean_query:
                j_parts = [p for p in job_id.split("-") if p]
                short_id = f"{j_parts[1]}-{j_parts[2]}" if len(j_parts) >= 3 else ""
                clean_q_lower = clean_query.lower()
                matches = (
                    is_exact_job_or_server_id_match(clean_query, job_id)
                    or clean_q_lower in job_id.lower()
                    or (short_id and clean_q_lower in short_id.lower())
                )
                if not matches:
                    continue

        first_timestamp = min(valid_ts_keys)
        uptime_sec = get_server_uptime_seconds(snapshots, is_historical, age_sec)
        j_parts = [p for p in job_id.split("-") if p]
        short_id = f"{j_parts[1]}-{j_parts[2]}" if len(j_parts) >= 3 else ""
        pts_info = calculate_server_points_rate(unit1, unit2, job_id=job_id, latest_state=latest_state, pps_map=pps_map)
        top_score = calculate_server_top_score(snapshots, now_utc=now_utc)

        cards.append({
            "job_id": job_id,
            "short_id": short_id,
            "is_private": is_private,
            "privateServerOwnerId": card_owner_id,
            "is_persistent": is_persistent,
            "is_historical": is_historical,
            "is_archived": server_is_archived,
            "player_count": player_count,
            "max_players": max_players,
            "raw_timestamp": latest_timestamp,
            "first_timestamp": first_timestamp,
            "age_seconds": age_sec,
            "latest_timestamp": format_heartbeat_age(age_sec),
            "uptime_seconds": uptime_sec,
            "uptime_str": format_uptime_duration(uptime_sec),
            "snapshot_count": len(valid_ts_keys),
            "points_rate": pts_info["points_rate"],
            "points_rate_str": pts_info["points_rate_str"],
            "top_score": top_score,
            "u1_running": pts_info["u1_running"],
            "u2_running": pts_info["u2_running"],
            "unit1": _build_unit_card_summary(snapshots, "Unit1", unit1, pts_info["u1_running"], pts_info["u1_rate"]),
            "unit2": _build_unit_card_summary(snapshots, "Unit2", unit2, pts_info["u2_running"], pts_info["u2_rate"]),
        })
    return cards

def resolve_server_snapshots(query: str) -> tuple[Optional[str], Optional[dict]]:
    sync_cross_process_caches()
    query = (query or "").strip()
    if not query:
        return None, None

    servers_data = get_sc_data("servers.json") or {}
    snapshots = servers_data.get(query)
    matched_job_id = query

    if not snapshots:
        for jid, snaps in safe_dict_items(servers_data):
            if is_exact_job_or_server_id_match(query, jid):
                matched_job_id = jid
                snapshots = snaps
                break

    latest = get_latest_servers_data()
    if not snapshots and latest:
        for s in latest.get("data", {}).get("servers", []):
            s_jid = s.get("jobId", "")
            if is_exact_job_or_server_id_match(query, s_jid):
                matched_job_id = s_jid
                snapshots = {s.get("lastHeartbeat", datetime.now(timezone.utc).isoformat()): s.get("state", {})}
                break

    if not snapshots:
        archived_jid, archived_snaps = get_archived_server_snapshots(query)
        if archived_jid and archived_snaps:
            matched_job_id = archived_jid
            snapshots = archived_snaps

    return matched_job_id, snapshots

def _extract_chart_numeric(raw_val: Any) -> Optional[float]:
    if raw_val is None or isinstance(raw_val, bool):
        return None
    if isinstance(raw_val, (int, float)):
        f = float(raw_val)
        return None if math.isnan(f) else f
    if isinstance(raw_val, dict):
        if raw_val.get("t") == "numeric" and "v" in raw_val:
            return _extract_chart_numeric(raw_val.get("v"))
        return None
    if isinstance(raw_val, str):
        s = raw_val.strip().lower()
        if s in ("inf", "+inf", "infinity", "+infinity"):
            return float("inf")
        if s in ("-inf", "-infinity"):
            return float("-inf")
        if s in ("nan", "+nan", "-nan", ""):
            return None
        try:
            f = float(s)
            return None if math.isnan(f) else f
        except ValueError:
            return None
    return None


def _safe_round_y(y: float, precision: Optional[int]) -> Any:
    if math.isinf(y):
        return "+inf" if y > 0 else "-inf"
    if math.isnan(y):
        return None
    return round(y, precision) if precision is not None else y


def lttb_indices(points: list[tuple[float, float]], threshold: int = 600) -> set[int]:
    n = len(points)
    if n <= threshold or threshold <= 2:
        return set(range(n))

    def _finite_y(val: float) -> float:
        if math.isinf(val):
            return 1e300 if val > 0 else -1e300
        return val if math.isfinite(val) else 0.0

    sampled = {0, n - 1}
    bucket_size = (n - 2) / (threshold - 2)
    a = 0

    for i in range(threshold - 2):
        c_start = int((i + 1) * bucket_size) + 1
        c_end = min(int((i + 2) * bucket_size) + 1, n)
        if c_end <= c_start:
            pt = points[min(c_start, n - 1)]
            c_x, c_y = pt[0], _finite_y(pt[1])
        else:
            c_x = sum(points[k][0] for k in range(c_start, c_end)) / (c_end - c_start)
            c_y = sum(_finite_y(points[k][1]) for k in range(c_start, c_end)) / (c_end - c_start)

        b_start = int(i * bucket_size) + 1
        b_end = min(int((i + 1) * bucket_size) + 1, n)
        ax = points[a][0]
        ay = _finite_y(points[a][1])

        max_area = -1.0
        max_idx = b_start
        for j in range(b_start, b_end):
            bx = points[j][0]
            by = _finite_y(points[j][1])
            area = abs((ax - c_x) * (by - ay) - (ax - bx) * (c_y - ay))
            if area > max_area:
                max_area = area
                max_idx = j

        sampled.add(max_idx)
        a = max_idx

    return sampled

def compress_flat_stretches(points: list[tuple[float, float]], precision: Optional[int] = 2) -> list[tuple[float, float]]:
    n = len(points)
    if n <= 2:
        return list(points)
    result = [points[0]]
    for i in range(1, n - 1):
        y_prev = _safe_round_y(points[i - 1][1], precision)
        y_curr = _safe_round_y(points[i][1], precision)
        y_next = _safe_round_y(points[i + 1][1], precision)
        if y_prev == y_curr == y_next:
            continue
        result.append(points[i])
    result.append(points[-1])
    return result

MAX_CHART_POINTS = 600

def compress_points(points: list[tuple[float, float]], precision: Optional[int] = 2, max_points: int = MAX_CHART_POINTS) -> list[dict]:
    if not points:
        return []
    cleaned = compress_flat_stretches(points, precision=precision)
    if len(cleaned) > max_points:
        indices = lttb_indices(cleaned, threshold=max_points)
        cleaned = [cleaned[i] for i in sorted(indices)]
    return [
        {"x": round(x, 1), "y": _safe_round_y(y, precision)}
        for x, y in cleaned
    ]

def compress_paired_points(
    u1_points: list[tuple[float, float]],
    u2_points: list[tuple[float, float]],
    precision: Optional[int] = 2,
    max_points: int = MAX_CHART_POINTS,
) -> tuple[list[dict], list[dict]]:
    if not u1_points and not u2_points:
        return [], []
    if not u1_points:
        return [], compress_points(u2_points, precision=precision, max_points=max_points)
    if not u2_points:
        return compress_points(u1_points, precision=precision, max_points=max_points), []

    c_u1 = compress_flat_stretches(u1_points, precision=precision)
    c_u2 = compress_flat_stretches(u2_points, precision=precision)

    if len(c_u1) > max_points or len(c_u2) > max_points:
        idx1 = lttb_indices(c_u1, threshold=max_points)
        idx2 = lttb_indices(c_u2, threshold=max_points)
        kept_x = {round(c_u1[i][0], 1) for i in idx1} | {round(c_u2[i][0], 1) for i in idx2}
    else:
        kept_x = {round(x, 1) for x, _ in c_u1} | {round(x, 1) for x, _ in c_u2}

    res_u1 = [{"x": round(x, 1), "y": _safe_round_y(y, precision)} for x, y in u1_points if round(x, 1) in kept_x]
    res_u2 = [{"x": round(x, 1), "y": _safe_round_y(y, precision)} for x, y in u2_points if round(x, 1) in kept_x]
    return res_u1, res_u2

def _clean_incident_reason(raw_val: Any) -> str:
    if not isinstance(raw_val, str):
        return ""
    cleaned = raw_val.strip()
    if cleaned.lower() in ("", "none", "no reason given", "n/a", "null"):
        return ""
    return cleaned


def _extract_incident_metrics(unit_state: Optional[dict[str, Any]], unit_num: int) -> Optional[dict[str, Any]]:
    if not isinstance(unit_state, dict) or not unit_state:
        return None

    def _pick_num(keys: tuple[str, ...], decimals: int = 2) -> Optional[float]:
        for k in keys:
            if k in unit_state and unit_state[k] is not None:
                v = _extract_chart_numeric(unit_state[k])
                if v is not None and math.isfinite(v):
                    return round(v, decimals)
        return None

    demand_keys = ("DemandU1", "Demand") if unit_num == 1 else ("DemandU2", "Demand")
    out: dict[str, Any] = {}
    output_mw = _pick_num(("Output (MW)", "PradDoSieci", "Output", "Power"), 1)
    if output_mw is not None:
        out["output_mw"] = output_mw
    aprm = _pick_num(("APRM",), 2)
    if aprm is not None:
        out["aprm"] = aprm
    demand = _pick_num(demand_keys, 1)
    if demand is not None:
        out["demand"] = demand
    pressure = _pick_num(("Pressure",), 1)
    if pressure is not None:
        out["pressure"] = pressure
    temp = _pick_num(("Reactor Temp",), 1)
    if temp is not None:
        out["reactor_temp"] = temp
    level = _pick_num(("ReactorLevel",), 2)
    if level is not None:
        out["reactor_level"] = level
    turb_health = _pick_num(("TurbineHealth", "Turbine Health"), 1)
    if turb_health is not None:
        out["turbine_health"] = turb_health
    offsite = unit_state.get("Offsite Power")
    if isinstance(offsite, bool):
        out["offsite_power"] = offsite
    return out or None


def _make_incident_marker(
    unit_num: int,
    kind: str,
    label_suffix: str,
    detected_sec_ago: float,
    detected_ts: str,
    unit_state: dict[str, Any],
    reason: str,
    prev_entry: Optional[dict[str, Any]],
    other_incident_active: bool,
) -> dict[str, Any]:
    placed_before = prev_entry is not None
    marker_x = prev_entry["seconds_ago"] if placed_before else detected_sec_ago
    marker_ts = prev_entry["timestamp"] if placed_before else detected_ts
    prev_unit_state = prev_entry["unit_state"] if placed_before else None

    marker: dict[str, Any] = {
        "x": marker_x,
        "timestamp": marker_ts,
        "detected_x": detected_sec_ago,
        "detected_timestamp": detected_ts,
        "placed_before_trip": placed_before,
        "unit": unit_num,
        "kind": kind,
        "label": f"U{unit_num} {label_suffix}",
        "reason": reason,
        "active": True,
        "cleared_x": None,
        "cleared_timestamp": None,
        "duration_seconds": None,
        "before": _extract_incident_metrics(prev_unit_state, unit_num),
        "after": _extract_incident_metrics(unit_state, unit_num),
    }
    if other_incident_active:
        marker["concurrent_incident"] = "turbine_trip" if kind == "scram" else "scram"
    if bool(unit_state.get("RPS Trip State A")):
        marker["rps_trip_a"] = True
    if bool(unit_state.get("RPS Trip State B")):
        marker["rps_trip_b"] = True
    return marker


def merge_live_incident_markers(payload: dict, live_state: Any, live_ts: str) -> None:
    if not isinstance(payload, dict) or not isinstance(live_state, dict):
        return
    live_sec_ago = convert_ISO_to_secs(live_ts)
    markers_list = payload.setdefault("incident_markers", [])
    ordered_snaps = payload.get("snapshots") or []

    for unit_num in (1, 2):
        live_u = live_state.get(f"Unit{unit_num}")
        if not isinstance(live_u, dict) or not live_u:
            continue

        last_unit_entry: Optional[dict[str, Any]] = None
        for entry in reversed(ordered_snaps):
            st = entry.get("state") if isinstance(entry, dict) else None
            u = st.get(f"Unit{unit_num}") if isinstance(st, dict) else None
            if isinstance(u, dict) and u:
                last_unit_entry = {
                    "seconds_ago": entry["seconds_ago"],
                    "timestamp": entry["timestamp"],
                    "unit_state": u,
                }
                break

        if last_unit_entry and str(live_ts) <= str(last_unit_entry["timestamp"]):
            continue

        prev_u = last_unit_entry["unit_state"] if last_unit_entry else {}
        prev_scram = bool(prev_u.get("Reactor Scram State") or prev_u.get("SCRAM") or prev_u.get("Scram"))
        prev_trip = bool(prev_u.get("TurbineTrip") or prev_u.get("Turbine Trip"))
        scram_now = bool(live_u.get("Reactor Scram State") or live_u.get("SCRAM") or live_u.get("Scram"))
        trip_now = bool(live_u.get("TurbineTrip") or live_u.get("Turbine Trip"))

        for kind, is_active, was_active, other_active, reason_key, label_suffix in (
            ("scram", scram_now, prev_scram, trip_now, "SCRAMreason", "SCRAM"),
            ("turbine_trip", trip_now, prev_trip, scram_now, "TRIPreason", "TRIP"),
        ):
            raw_reason = _clean_incident_reason(live_u.get(reason_key))
            if is_active and not was_active:
                marker = _make_incident_marker(
                    unit_num=unit_num,
                    kind=kind,
                    label_suffix=label_suffix,
                    detected_sec_ago=live_sec_ago,
                    detected_ts=live_ts,
                    unit_state=live_u,
                    reason=raw_reason,
                    prev_entry=last_unit_entry,
                    other_incident_active=other_active,
                )
                marker["duration_seconds"] = 0
                markers_list.append(marker)
            elif was_active:
                active_m = None
                for m in reversed(markers_list):
                    if m.get("unit") == unit_num and m.get("kind") == kind and m.get("active"):
                        active_m = m
                        break
                if active_m is not None:
                    det_x = float(active_m.get("detected_x", active_m.get("x", live_sec_ago)))
                    active_m["duration_seconds"] = max(0, int(round(det_x - live_sec_ago)))
                    if is_active:
                        if raw_reason and not active_m.get("reason"):
                            active_m["reason"] = raw_reason
                    else:
                        active_m["active"] = False
                        active_m["cleared_x"] = live_sec_ago
                        active_m["cleared_timestamp"] = live_ts


def build_chart_payload(job_id: str, snapshots: Any) -> dict:
    metrics: dict[str, tuple[Any, ...]] = {
        "Demand": ("3", "Electrical Demand (MW)", ["Demand", "DemandU1", "DemandU2"], 2),
        "Output (MW)": ("3", "Electrical Output (MW)", ["Output (MW)", "PradDoSieci", "Output", "Power"], 2),
        "APRM": ("3", "APRM (%)", ["APRM"], 4),
        "RTP": ("2", "RTP (%)", ["RTP"], 4),
        "Xenon": ("3", "Xenon (%)", ["Xenon"], 6, 100.0),
        "Iodine": ("3", "Iodine (%)", ["Iodine"], 6, 100.0),
        "Pressure": ("3", "Reactor Pressure (kPa)", ["Pressure"], 2),
        "Reactor Temp": ("3", "Reactor Temperature (°C)", ["Reactor Temp"], 2),
        "ReactorLevel": ("3", "Reactor Water Level (m)", ["ReactorLevel"], 2),
        "Deareator Level": ("3", "Deaerator Level (m)", ["Deareator Level", "Deaerator Level"], 2),
        "Hotwell Level": ("3", "Hotwell Level (m)", ["Hotwell Level"], 2),
        "TurbineHealth": ("2", "Turbine Health (%)", ["TurbineHealth", "Turbine Health"], 2),
        "GeneratorTemperature": ("2", "Generator Temperature (°C)", ["GeneratorTemperature", "Generator Temperature"], 2),
        "CasingTemperature": ("2", "Casing Temperature (°C)", ["CasingTemperature", "Casing Temperature"], 4),
    }
    chart_payload = []
    ordered_snapshots = []

    if not snapshots:
        return {"job_id": job_id, "last_heartbeat_age": 0, "snapshots": [], "charts": [], "incident_markers": []}

    valid_items = safe_dict_items(snapshots)
    valid_items.sort(key=lambda x: str(x[0]))
    for timestamp, state in valid_items:
        if str(timestamp).startswith("_") or not isinstance(state, dict):
            continue
        sec_ago = convert_ISO_to_secs(timestamp)
        ordered_snapshots.append({
            "timestamp": timestamp,
            "seconds_ago": sec_ago,
            "display_time": f"{sec_ago} seconds ago",
            "state": state,
        })

    is_private = get_server_visibility(job_id, snapshots)

    if not is_private:
        player_points = []
        for entry in ordered_snapshots:
            sec_ago = entry["seconds_ago"]
            st = entry["state"]
            p_val = st.get("PlayerCount")
            if p_val is None:
                p_val = st.get("Players")
            if p_val is None:
                p_val = st.get("playing")
            if p_val is not None and isinstance(p_val, (int, float)) and not isinstance(p_val, bool):
                player_points.append((sec_ago, float(p_val)))

        if player_points and any(v > 0 for _, v in player_points):
            chart_payload.append({
                "metric": "Player Count",
                "datasets": [{
                    "label": "Players",
                    "data": compress_points(player_points, precision=0),
                    "borderColor": "#10b981",
                    "backgroundColor": "rgba(16, 185, 129, 0.08)",
                }],
                "total_points": len(player_points),
            })

    for metric_key, metric_cfg in metrics.items():
        unit_type = metric_cfg[0]
        metric_title = metric_cfg[1]
        field_aliases = metric_cfg[2]
        precision = metric_cfg[3] if len(metric_cfg) > 3 else 2
        scale_factor = metric_cfg[4] if len(metric_cfg) > 4 else 1.0
        u1_points = []
        u2_points = []

        for entry in ordered_snapshots:
            sec_ago = entry["seconds_ago"]
            u1_state = entry["state"].get("Unit1", {}) if isinstance(entry["state"].get("Unit1"), dict) else {}
            u2_state = entry["state"].get("Unit2", {}) if isinstance(entry["state"].get("Unit2"), dict) else {}

            if unit_type in ("1", "3"):
                v1 = None
                if metric_key == "Demand":
                    v1 = u1_state.get("DemandU1") if u1_state.get("DemandU1") is not None else u1_state.get("Demand")
                else:
                    for alias in field_aliases:
                        if alias in u1_state and u1_state[alias] is not None:
                            v1 = u1_state[alias]
                            break
                v1_num = _extract_chart_numeric(v1)
                if v1_num is not None:
                    u1_points.append((sec_ago, v1_num * scale_factor if math.isfinite(v1_num) else v1_num))

            if unit_type in ("2", "3"):
                v2 = None
                if metric_key == "Demand":
                    v2 = u2_state.get("DemandU2") if u2_state.get("DemandU2") is not None else u2_state.get("Demand")
                else:
                    for alias in field_aliases:
                        if alias in u2_state and u2_state[alias] is not None:
                            v2 = u2_state[alias]
                            break
                v2_num = _extract_chart_numeric(v2)
                if v2_num is not None:
                    u2_points.append((sec_ago, v2_num * scale_factor if math.isfinite(v2_num) else v2_num))

        datasets = []
        if u1_points and u2_points and unit_type == "3":
            c_u1, c_u2 = compress_paired_points(u1_points, u2_points, precision=precision)
            datasets.append({"label": "Unit 1", "data": c_u1, "borderColor": "#3b82f6", "backgroundColor": "rgba(59, 130, 246, 0.08)"})
            datasets.append({"label": "Unit 2", "data": c_u2, "borderColor": "#f59e0b", "backgroundColor": "rgba(245, 158, 11, 0.08)"})
        else:
            if u1_points and unit_type in ("1", "3"):
                datasets.append({"label": "Unit 1", "data": compress_points(u1_points, precision=precision), "borderColor": "#3b82f6", "backgroundColor": "rgba(59, 130, 246, 0.08)"})
            if u2_points and unit_type in ("2", "3"):
                datasets.append({"label": "Unit 2", "data": compress_points(u2_points, precision=precision), "borderColor": "#f59e0b", "backgroundColor": "rgba(245, 158, 11, 0.08)"})

        chart_payload.append({
            "metric": metric_title,
            "datasets": datasets,
            "total_points": max(len(u1_points), len(u2_points)) if (u1_points or u2_points) else 0,
        })

    incident_markers: list[dict[str, Any]] = []
    prev_incident_state: dict[int, tuple[bool, bool]] = {1: (False, False), 2: (False, False)}
    prev_unit_entry: dict[int, Optional[dict[str, Any]]] = {1: None, 2: None}
    active_marker_by_key: dict[tuple[int, str], dict[str, Any]] = {}

    for entry in ordered_snapshots:
        sec_ago = entry["seconds_ago"]
        ts_iso = entry["timestamp"]
        st = entry["state"]
        for unit_num in (1, 2):
            u = st.get(f"Unit{unit_num}")
            if not isinstance(u, dict) or not u:
                continue
            scram_now = bool(u.get("Reactor Scram State") or u.get("SCRAM") or u.get("Scram"))
            trip_now = bool(u.get("TurbineTrip") or u.get("Turbine Trip"))
            scram_reason = _clean_incident_reason(u.get("SCRAMreason"))
            trip_reason = _clean_incident_reason(u.get("TRIPreason"))
            prev_scram, prev_trip = prev_incident_state[unit_num]
            prior_entry = prev_unit_entry[unit_num]

            if scram_now and not prev_scram:
                marker = _make_incident_marker(
                    unit_num=unit_num,
                    kind="scram",
                    label_suffix="SCRAM",
                    detected_sec_ago=sec_ago,
                    detected_ts=ts_iso,
                    unit_state=u,
                    reason=scram_reason,
                    prev_entry=prior_entry,
                    other_incident_active=trip_now,
                )
                incident_markers.append(marker)
                active_marker_by_key[(unit_num, "scram")] = marker
            elif scram_now and prev_scram:
                last_m = active_marker_by_key.get((unit_num, "scram"))
                if last_m:
                    if scram_reason and not last_m.get("reason"):
                        last_m["reason"] = scram_reason
                    if trip_now and not last_m.get("concurrent_incident"):
                        last_m["concurrent_incident"] = "turbine_trip"
            elif not scram_now and prev_scram:
                last_m = active_marker_by_key.pop((unit_num, "scram"), None)
                if last_m:
                    last_m["active"] = False
                    last_m["cleared_x"] = sec_ago
                    last_m["cleared_timestamp"] = ts_iso
                    last_m["duration_seconds"] = max(0, int(round(float(last_m["detected_x"]) - sec_ago)))

            if trip_now and not prev_trip:
                marker = _make_incident_marker(
                    unit_num=unit_num,
                    kind="turbine_trip",
                    label_suffix="TRIP",
                    detected_sec_ago=sec_ago,
                    detected_ts=ts_iso,
                    unit_state=u,
                    reason=trip_reason,
                    prev_entry=prior_entry,
                    other_incident_active=scram_now,
                )
                incident_markers.append(marker)
                active_marker_by_key[(unit_num, "turbine_trip")] = marker
            elif trip_now and prev_trip:
                last_m = active_marker_by_key.get((unit_num, "turbine_trip"))
                if last_m:
                    if trip_reason and not last_m.get("reason"):
                        last_m["reason"] = trip_reason
                    if scram_now and not last_m.get("concurrent_incident"):
                        last_m["concurrent_incident"] = "scram"
            elif not trip_now and prev_trip:
                last_m = active_marker_by_key.pop((unit_num, "turbine_trip"), None)
                if last_m:
                    last_m["active"] = False
                    last_m["cleared_x"] = sec_ago
                    last_m["cleared_timestamp"] = ts_iso
                    last_m["duration_seconds"] = max(0, int(round(float(last_m["detected_x"]) - sec_ago)))

            prev_incident_state[unit_num] = (scram_now, trip_now)
            prev_unit_entry[unit_num] = {
                "seconds_ago": sec_ago,
                "timestamp": ts_iso,
                "unit_state": u,
            }

    last_heartbeat_age = ordered_snapshots[-1]["seconds_ago"] if ordered_snapshots else 0
    for active_m in active_marker_by_key.values():
        active_m["duration_seconds"] = max(0, int(round(float(active_m["detected_x"]) - last_heartbeat_age)))
    return {
        "job_id": job_id,
        "last_heartbeat_age": last_heartbeat_age,
        "snapshots": ordered_snapshots,
        "charts": chart_payload,
        "incident_markers": incident_markers,
    }

def build_global_chart_payload(
    snapshots: dict,
    max_history_seconds: Optional[int] = 7 * 24 * 3600,
    max_mw: float = 200_000.0,
    min_mw: float = -1_000.0,
) -> dict:
    if not snapshots:
        return {"snapshots": [], "charts": []}

    u1_points = []
    u2_points = []

    valid_ts_list = sorted([k for k in safe_dict_keys(snapshots) if not k.startswith("_")])
    for timestamp in valid_ts_list:
        sec_ago = convert_ISO_to_secs(timestamp)
        if max_history_seconds is not None and sec_ago > max_history_seconds:
            continue
        data_entry = snapshots.get(timestamp) or {}
        if not isinstance(data_entry, dict):
            continue
        raw_u1 = data_entry.get("unit1")
        raw_u2 = data_entry.get("unit2")
        u1: dict[str, Any] = raw_u1 if isinstance(raw_u1, dict) else {}
        u2: dict[str, Any] = raw_u2 if isinstance(raw_u2, dict) else {}
        v1 = _extract_chart_numeric(u1.get("megawatts"))
        v2 = _extract_chart_numeric(u2.get("megawatts"))

        if v1 is not None and math.isfinite(v1) and min_mw <= v1 <= max_mw and v1 != 0.0:
            u1_points.append((sec_ago, v1))
        if v2 is not None and math.isfinite(v2) and min_mw <= v2 <= max_mw and v2 != 0.0:
            u2_points.append((sec_ago, v2))

    datasets = []
    if u1_points and u2_points:
        c_u1, c_u2 = compress_paired_points(u1_points, u2_points, precision=2)
        datasets.append({"label": "Unit 1", "data": c_u1, "borderColor": "#3b82f6", "backgroundColor": "rgba(59, 130, 246, 0.08)"})
        datasets.append({"label": "Unit 2", "data": c_u2, "borderColor": "#f59e0b", "backgroundColor": "rgba(245, 158, 11, 0.08)"})
    elif u1_points:
        datasets.append({"label": "Unit 1", "data": compress_points(u1_points, precision=2), "borderColor": "#3b82f6", "backgroundColor": "rgba(59, 130, 246, 0.08)"})
    elif u2_points:
        datasets.append({"label": "Unit 2", "data": compress_points(u2_points, precision=2), "borderColor": "#f59e0b", "backgroundColor": "rgba(245, 158, 11, 0.08)"})

    return {
        "snapshots": [],
        "charts": [{"metric": "Global Power Output (MW)", "datasets": datasets}],
    }

_servers_cache: dict[str, Any] = {"data": None, "timestamp": 0, "content_type": "application/json", "status_code": 200}
_cache_lock = threading.Lock()

def get_public_servers_payload(public_only: bool = False) -> dict:
    sync_cross_process_caches()

    def _enrich_and_filter(raw_list: list[Any]) -> list[dict]:
        enriched = []
        for s in raw_list:
            if not isinstance(s, dict):
                continue
            jid = s.get("jobId")
            if not jid:
                continue
            explicit_priv = _extract_explicit_is_private(s)
            if explicit_priv is None and isinstance(s.get("state"), dict):
                explicit_priv = _extract_explicit_is_private(s.get("state"))
            owner_id = s.get("privateServerOwnerId")
            clean_owner = str(owner_id).strip() if owner_id not in (None, "", 0, "0", "None", "null", False, "private") else None
            if explicit_priv is not None:
                is_priv = explicit_priv
            elif clean_owner is not None:
                is_priv = True
            else:
                is_priv = get_server_visibility(jid, is_active=True)

            s_copy = dict(s)
            s_copy["isPrivate"] = is_priv
            s_copy["is_private"] = is_priv
            if is_priv:
                meta_owner = _sc_server_meta.get(jid, {}).get("privateServerOwnerId")
                clean_oid = clean_owner or (meta_owner if meta_owner not in (None, "", "private", "None", "null") else None)
                s_copy["privateServerOwnerId"] = clean_oid
            else:
                s_copy["privateServerOwnerId"] = None
            if not is_priv:
                p_count = get_server_player_count(jid, is_private=False)
                if p_count is not None:
                    s_copy["playerCount"] = p_count
            if "top_score" not in s_copy:
                score = None
                if _sc_active_cards_base:
                    for card in _sc_active_cards_base:
                        if card.get("job_id") == jid and "top_score" in card:
                            score = card["top_score"]
                            break
                if score is not None:
                    s_copy["top_score"] = score
            st = s_copy.get("state")
            if isinstance(st, dict):
                if isinstance(st.get("Unit2"), dict):
                    ensure_unit_output_mw(st["Unit2"])
                    ensure_unit_fuel_level("Unit2", st["Unit2"])
                if isinstance(st.get("Unit1"), dict):
                    ensure_unit_output_mw(st["Unit1"])
                    ensure_unit_fuel_level("Unit1", st["Unit1"])
            if public_only and is_priv:
                continue
            enriched.append(s_copy)
        return enriched

    latest = get_latest_servers_data()
    if latest:
        res_json = dict(latest)
        if "success" not in res_json:
            res_json["success"] = True
        raw_servers = res_json.get("data", {}).get("servers", [])
        res_json["data"] = dict(res_json.get("data", {}), servers=_enrich_and_filter(raw_servers))
        return res_json

    with _cache_lock:
        if _servers_cache["data"] is not None:
            try:
                cached_json = _json_loads(_servers_cache["data"])
                if isinstance(cached_json, dict) and "data" in cached_json:
                    cached_json["data"] = dict(cached_json.get("data", {}), servers=_enrich_and_filter(cached_json.get("data", {}).get("servers", [])))
                    return cached_json
            except Exception:
                pass

    return {"success": True, "data": {"servers": []}}

def fetch_or_get_public_servers(public_only: bool = False) -> tuple[dict, int]:
    payload = get_public_servers_payload(public_only=public_only)
    if payload.get("data", {}).get("servers"):
        return payload, 200

    remaining, reason = _get_upstream_backoff_info()
    if remaining > 0:
        logger.info(f"Skipping upstream public server fetch due to {reason or 'rate-limit'} ({remaining:.1f}s remaining).")
    else:
        url = UPSTREAM_SERVERS_URL
        try:
            resp = requests.get(
                url,
                headers={"User-Agent": "RBWR-Operator-Tablet/1.0 (RBWR Thermal Calculator Utility)"},
                timeout=10,
            )
            _update_upstream_rate_limit_from_headers(url, getattr(resp, "headers", None), is_429=(resp.status_code == 429))
            if resp.status_code == 429:
                pass
            elif resp.status_code == 200:
                try:
                    res_json = resp.json()
                    if isinstance(res_json, dict) and "success" not in res_json:
                        res_json["success"] = True
                    content = json.dumps(res_json).encode("utf-8")
                    save_sc_data(res_json, LATEST_SERVERS_CACHE_FILE)
                except Exception:
                    content = resp.content

                with _cache_lock:
                    _servers_cache["data"] = content
                    _servers_cache["timestamp"] = time.time()
                    _servers_cache["content_type"] = "application/json"
                    _servers_cache["status_code"] = 200

                return get_public_servers_payload(public_only=public_only), 200
            else:
                logger.warning(f"Upstream {url} returned status {resp.status_code}.")
        except Exception as e:
            logger.warning(f"Error fetching from {url}: {e}")

    with _cache_lock:
        if _servers_cache["data"] is not None:
            cached = _json_loads(_servers_cache["data"])
            if isinstance(cached, dict):
                return cached, _servers_cache["status_code"]

    return {"success": False, "error": "Unable to reach game API"}, 500

load_server_meta()
load_archives_meta()
load_archive_server_index()


# ==============================================================================
# IP & Prefix Ban Engine (IPv4 / IPv6 / CIDR / Bare Prefix + Ban History)
# ==============================================================================

BANNED_FILE = os.path.join(BASE_DIR, "banned_ips.json")
MAX_BAN_HISTORY = 500

_ip_ban_lock = threading.RLock()
_ip_ban_cache: dict[str, Any] = {
    "sig": None,
    "rules": [],  # list[tuple[str, ipaddress.IPv4Network | ipaddress.IPv6Network, dict]]
    "has_muted": False,
}
_ip_ban_hits: dict[str, int] = {}
_LOG_IP_CANDIDATE_RE = re.compile(
    r"(?:\d{1,3}\.){3}\d{1,3}|(?:[0-9a-fA-F]{0,4}:){2,7}[0-9a-fA-F]{0,4}"
)

_DURATION_PART_RE = re.compile(r"(\d+)\s*([smhdw])", re.IGNORECASE)
_DURATION_UNITS = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}


def format_duration_short(seconds: float | int | None) -> str:
    if seconds is None:
        return "permanent"
    total = max(0, int(round(seconds)))
    if total == 0:
        return "0s"
    parts: list[str] = []
    for unit_name, unit_sec in (("w", 604800), ("d", 86400), ("h", 3600), ("m", 60), ("s", 1)):
        if total >= unit_sec:
            qty, total = divmod(total, unit_sec)
            parts.append(f"{qty}{unit_name}")
            if len(parts) >= 2:
                break
    return "".join(parts) or "0s"


def parse_ban_duration(raw: str) -> tuple[int | None, str]:
    """
    Parses a ban duration string into (duration_seconds | None, human_label).
    Accepts: '30m', '2h', '7d', '1w', '1h30m', '90s', bare integer (minutes), or 'perm'/'permanent'/'0'.
    """
    token = (raw or "").strip().lower()
    if not token:
        raise ValueError("Duration is required (e.g. 30m, 2h, 7d, 1h30m, or perm).")
    if token in ("perm", "permanent", "forever", "inf", "infinite", "none", "0"):
        return None, "permanent"
    if token.isdigit():
        mins = int(token)
        if mins <= 0:
            return None, "permanent"
        return mins * 60, format_duration_short(mins * 60)

    matches = list(_DURATION_PART_RE.finditer(token))
    if not matches or "".join(m.group(0) for m in matches).replace(" ", "") != token.replace(" ", ""):
        raise ValueError(f"Invalid duration '{raw}'. Use formats like 30m, 2h, 7d, 1h30m, or perm.")

    total_seconds = 0
    for m in matches:
        total_seconds += int(m.group(1)) * _DURATION_UNITS[m.group(2).lower()]
    if total_seconds <= 0:
        raise ValueError("Duration must be greater than zero (or 'perm').")
    return total_seconds, format_duration_short(total_seconds)


def _parse_client_ip_obj(raw_ip: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    s = (raw_ip or "").strip()
    if not s or s.lower() == "unknown":
        return None
    if s.startswith("["):
        end = s.find("]")
        if end > 1:
            s = s[1:end]
    elif s.count(":") == 1 and "." in s:
        # IPv4 with port, e.g. 1.2.3.4:5678
        s = s.split(":", 1)[0]
    if "%" in s:
        # IPv6 zone index, e.g. fe80::1%eth0
        s = s.split("%", 1)[0]
    try:
        addr = ipaddress.ip_address(s)
        if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
            return addr.ipv4_mapped
        return addr
    except ValueError:
        return None


def normalize_ip_ban_target(raw: str) -> tuple[str, ipaddress.IPv4Network | ipaddress.IPv6Network, bool]:
    """
    Normalizes an IPv4/IPv6 address, CIDR, or bare prefix (e.g. '2a03:2880:f814' -> '2a03:2880:f814::/48',
    '198.51.100' -> '198.51.100.0/24') into (canonical_key, ip_network, is_prefix).
    """
    s = (raw or "").strip()
    if s.startswith("[") and s.endswith("]"):
        s = s[1:-1].strip()
    if not s or s.lower() in ("unknown", "localhost"):
        raise ValueError(f"Invalid or protected IP/prefix target: '{raw}'.")

    net: ipaddress.IPv4Network | ipaddress.IPv6Network
    is_prefix = False

    if "/" in s:
        try:
            net = ipaddress.ip_network(s, strict=False)
        except ValueError as exc:
            raise ValueError(f"Invalid CIDR network '{raw}': {exc}") from exc
        if net.prefixlen == 0:
            raise ValueError("Refusing to block /0 (entire internet).")
        if (isinstance(net, ipaddress.IPv4Network) and net.prefixlen == 32) or (
            isinstance(net, ipaddress.IPv6Network) and net.prefixlen == 128
        ):
            canonical_key = str(net.network_address)
            is_prefix = False
        else:
            canonical_key = str(net)
            is_prefix = True
    elif ":" in s:
        # IPv6 exact address OR bare prefix like '2a03:2880:f814', '2a03:2880:f814:', '2a03:2880:f814::'
        if s.endswith("::") and s != "::":
            lead = s[:-2]
            groups = [g for g in lead.split(":") if g != ""]
            if 1 <= len(groups) <= 7 and all(re.fullmatch(r"[0-9a-fA-F]{1,4}", g) for g in groups):
                prefix_len = len(groups) * 16
                net = ipaddress.IPv6Network(f"{':'.join(groups)}::/{prefix_len}", strict=False)
                canonical_key = str(net)
                is_prefix = True
            else:
                raise ValueError(f"Invalid IPv6 prefix '{raw}'.")
        elif "::" not in s:
            trimmed = s.rstrip(":")
            groups = trimmed.split(":")
            if 1 <= len(groups) <= 7 and all(re.fullmatch(r"[0-9a-fA-F]{1,4}", g) for g in groups):
                prefix_len = len(groups) * 16
                net = ipaddress.IPv6Network(f"{':'.join(groups)}::/{prefix_len}", strict=False)
                canonical_key = str(net)
                is_prefix = True
            else:
                try:
                    addr6 = ipaddress.IPv6Address(s)
                except ValueError as exc:
                    raise ValueError(f"Invalid IPv6 address or prefix '{raw}': {exc}") from exc
                if addr6.ipv4_mapped is not None:
                    addr4 = addr6.ipv4_mapped
                    net = ipaddress.IPv4Network(f"{addr4}/32", strict=False)
                    canonical_key = str(addr4)
                else:
                    net = ipaddress.IPv6Network(f"{addr6}/128", strict=False)
                    canonical_key = str(addr6)
                is_prefix = False
        else:
            try:
                addr6 = ipaddress.IPv6Address(s)
            except ValueError as exc:
                raise ValueError(f"Invalid IPv6 address '{raw}': {exc}") from exc
            if addr6.ipv4_mapped is not None:
                addr4 = addr6.ipv4_mapped
                net = ipaddress.IPv4Network(f"{addr4}/32", strict=False)
                canonical_key = str(addr4)
            else:
                net = ipaddress.IPv6Network(f"{addr6}/128", strict=False)
                canonical_key = str(addr6)
            is_prefix = False
    else:
        # IPv4 exact address OR bare prefix like '198.51.100' or '198.51.100.'
        try:
            addr4 = ipaddress.IPv4Address(s)
            net = ipaddress.IPv4Network(f"{addr4}/32", strict=False)
            canonical_key = str(addr4)
            is_prefix = False
        except ValueError:
            trimmed = s.rstrip(".")
            parts = trimmed.split(".")
            if 1 <= len(parts) <= 3 and all(p.isdigit() and 0 <= int(p) <= 255 for p in parts):
                padded = parts + ["0"] * (4 - len(parts))
                prefix_len = len(parts) * 8
                net = ipaddress.IPv4Network(f"{'.'.join(padded)}/{prefix_len}", strict=False)
                canonical_key = str(net)
                is_prefix = True
            else:
                raise ValueError(f"Invalid IP address or prefix '{raw}'.")

    # Never allow blocking loopback addresses
    if isinstance(net, ipaddress.IPv4Network) and ipaddress.IPv4Address("127.0.0.1") in net:
        raise ValueError("Refusing to block loopback address 127.0.0.1.")
    if isinstance(net, ipaddress.IPv6Network) and ipaddress.IPv6Address("::1") in net:
        raise ValueError("Refusing to block loopback address ::1.")

    return canonical_key, net, is_prefix


def _banned_file_sig() -> tuple[int, int] | None:
    try:
        st = os.stat(BANNED_FILE)
        return (st.st_mtime_ns, st.st_size)
    except OSError:
        return None


def load_banned_ips_data() -> dict[str, Any]:
    with _ip_ban_lock:
        if not os.path.exists(BANNED_FILE):
            return {"banned": {}, "history": []}
        try:
            with open(BANNED_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                return {"banned": {}, "history": []}
            if not isinstance(data.get("banned"), dict):
                data["banned"] = {}
            if not isinstance(data.get("history"), list):
                data["history"] = []
            return data
        except Exception:
            return {"banned": {}, "history": []}


def save_banned_ips_data(data: dict[str, Any]) -> None:
    with _ip_ban_lock:
        if not isinstance(data.get("banned"), dict):
            data["banned"] = {}
        if not isinstance(data.get("history"), list):
            data["history"] = []
        if len(data["history"]) > MAX_BAN_HISTORY:
            data["history"] = data["history"][-MAX_BAN_HISTORY:]
        tmp_path = f"{BANNED_FILE}.tmp.{os.getpid()}"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4)
        os.replace(tmp_path, BANNED_FILE)
        _ip_ban_cache["sig"] = None


def _append_ban_history(
    data: dict[str, Any],
    target_key: str,
    ban_info: dict[str, Any],
    *,
    end_reason: str,
    ended_by: str,
    ended_at: str | None = None,
) -> None:
    history = data.setdefault("history", [])
    history.append({
        "target": target_key,
        "original_input": ban_info.get("original_input") or target_key,
        "is_prefix": bool(ban_info.get("is_prefix", "/" in target_key)),
        "scope": ban_info.get("scope") or "tickets",
        "banned_by": ban_info.get("banned_by") or "unknown",
        "banned_at": ban_info.get("banned_at"),
        "expires_at": ban_info.get("expires_at"),
        "reason": ban_info.get("reason") or "No reason provided",
        "hide_logs": bool(ban_info.get("hide_logs", False)),
        "ended_at": ended_at or datetime.now(timezone.utc).isoformat(),
        "end_reason": end_reason,
        "ended_by": ended_by,
    })
    if len(history) > MAX_BAN_HISTORY:
        del history[:-MAX_BAN_HISTORY]


def _is_entry_expired(ban_info: dict[str, Any], now: datetime) -> bool:
    expires_at_str = ban_info.get("expires_at")
    if not expires_at_str:
        return False
    try:
        expires_at = datetime.fromisoformat(str(expires_at_str))
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        return now >= expires_at
    except Exception:
        return False


def prune_expired_bans(data: dict[str, Any], now: datetime | None = None) -> list[str]:
    now_dt = now or datetime.now(timezone.utc)
    banned = data.setdefault("banned", {})
    expired_keys = [k for k, info in list(banned.items()) if isinstance(info, dict) and _is_entry_expired(info, now_dt)]
    for k in expired_keys:
        info = banned.pop(k)
        _append_ban_history(
            data,
            k,
            info,
            end_reason="expired",
            ended_by="system",
            ended_at=info.get("expires_at") or now_dt.isoformat(),
        )
    return expired_keys


def _get_compiled_ban_rules() -> list[tuple[str, ipaddress.IPv4Network | ipaddress.IPv6Network, dict[str, Any]]]:
    sig = _banned_file_sig()
    with _ip_ban_lock:
        if _ip_ban_cache["sig"] == sig and sig is not None:
            return _ip_ban_cache["rules"]
        data = load_banned_ips_data()
        rules: list[tuple[str, ipaddress.IPv4Network | ipaddress.IPv6Network, dict[str, Any]]] = []
        for raw_key, info in data.get("banned", {}).items():
            if not isinstance(info, dict):
                continue
            try:
                _, net, _ = normalize_ip_ban_target(raw_key)
                rules.append((raw_key, net, info))
            except ValueError:
                continue
        _ip_ban_cache["sig"] = sig
        _ip_ban_cache["rules"] = rules
        _ip_ban_cache["has_muted"] = any(bool(info.get("hide_logs")) for _, _, info in rules)
        return rules


def record_ip_ban_hit(rule_key: str) -> int:
    with _ip_ban_lock:
        count = _ip_ban_hits.get(rule_key, 0) + 1
        _ip_ban_hits[rule_key] = count
        return count


def get_ip_ban_hits(rule_key: str) -> int:
    with _ip_ban_lock:
        return _ip_ban_hits.get(rule_key, 0)


def has_muted_ip_bans() -> bool:
    _get_compiled_ban_rules()
    return bool(_ip_ban_cache.get("has_muted", False))


def should_hide_logs_for_ip(ip: str) -> bool:
    if not has_muted_ip_bans():
        return False
    matched = match_ip_ban(ip)
    return bool(matched and matched[1].get("hide_logs"))


def set_ip_ban_hide_logs(raw_target: str, hide_logs: bool) -> tuple[str, dict[str, Any]] | None:
    cleaned = (raw_target or "").strip()
    if not cleaned:
        return None
    normalized_key: str | None = None
    try:
        normalized_key, _, _ = normalize_ip_ban_target(cleaned)
    except ValueError:
        normalized_key = None

    with _ip_ban_lock:
        data = load_banned_ips_data()
        pruned = prune_expired_bans(data)
        banned = data.setdefault("banned", {})

        match_key: str | None = None
        if cleaned in banned:
            match_key = cleaned
        elif normalized_key and normalized_key in banned:
            match_key = normalized_key
        else:
            for k, info in banned.items():
                if isinstance(info, dict) and str(info.get("original_input") or "").strip().lower() == cleaned.lower():
                    match_key = k
                    break

        if not match_key or not isinstance(banned.get(match_key), dict):
            if pruned:
                save_banned_ips_data(data)
            return None

        banned[match_key]["hide_logs"] = bool(hide_logs)
        save_banned_ips_data(data)
        return match_key, banned[match_key]


class MutedBannedIPFilter(logging.Filter):
    """Suppresses log records mentioning an IP that matches an active ban with hide_logs=True."""

    def filter(self, record: logging.LogRecord) -> bool:
        if not has_muted_ip_bans():
            return True
        client_ip = getattr(record, "client_ip", None)
        if client_ip and should_hide_logs_for_ip(str(client_ip)):
            return False
        try:
            msg = record.getMessage()
        except Exception:
            return True
        if msg.startswith("[BAN]"):
            return True
        for token in _LOG_IP_CANDIDATE_RE.findall(msg):
            if should_hide_logs_for_ip(token):
                return False
        return True


def add_ip_ban(
    raw_target: str,
    duration_seconds: int | None,
    *,
    reason: str = "",
    banned_by: str = "cli",
    scope: str = "site",
    hide_logs: bool = False,
) -> tuple[str, dict[str, Any]]:
    canonical_key, _, is_prefix = normalize_ip_ban_target(raw_target)
    now = datetime.now(timezone.utc)
    expires_at = (now + timedelta(seconds=duration_seconds)).isoformat() if duration_seconds else None

    with _ip_ban_lock:
        data = load_banned_ips_data()
        prune_expired_bans(data, now)
        banned = data.setdefault("banned", {})
        if canonical_key in banned and isinstance(banned[canonical_key], dict):
            _append_ban_history(
                data,
                canonical_key,
                banned[canonical_key],
                end_reason="replaced",
                ended_by=banned_by,
                ended_at=now.isoformat(),
            )
        entry = {
            "banned_by": banned_by,
            "banned_at": now.isoformat(),
            "expires_at": expires_at,
            "duration_seconds": duration_seconds,
            "reason": (reason or "").strip() or "No reason provided",
            "scope": scope,
            "is_prefix": is_prefix,
            "original_input": raw_target.strip(),
            "hide_logs": bool(hide_logs),
        }
        banned[canonical_key] = entry
        _ip_ban_hits[canonical_key] = 0
        save_banned_ips_data(data)
        return canonical_key, entry


def remove_ip_ban(raw_target: str, *, ended_by: str = "cli") -> tuple[str, dict[str, Any]] | None:
    cleaned = (raw_target or "").strip()
    if not cleaned:
        return None
    normalized_key: str | None = None
    try:
        normalized_key, _, _ = normalize_ip_ban_target(cleaned)
    except ValueError:
        normalized_key = None

    with _ip_ban_lock:
        data = load_banned_ips_data()
        pruned = prune_expired_bans(data)
        banned = data.setdefault("banned", {})

        match_key: str | None = None
        if cleaned in banned:
            match_key = cleaned
        elif normalized_key and normalized_key in banned:
            match_key = normalized_key
        else:
            for k, info in banned.items():
                if isinstance(info, dict) and str(info.get("original_input") or "").strip().lower() == cleaned.lower():
                    match_key = k
                    break

        if not match_key:
            if pruned:
                save_banned_ips_data(data)
            return None

        removed = banned.pop(match_key)
        if isinstance(removed, dict):
            _append_ban_history(data, match_key, removed, end_reason="unbanned", ended_by=ended_by)
        save_banned_ips_data(data)
        return match_key, removed


_DEFAULT_TRUSTED_PROXY_NETS = (
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("fc00::/7"),
)


def _is_trusted_proxy_ip(ip_str: str) -> bool:
    addr = _parse_client_ip_obj(ip_str)
    if addr is None:
        return False
    for net in _DEFAULT_TRUSTED_PROXY_NETS:
        if addr.version == net.version and addr in net:
            return True
    extra = os.environ.get("TRUSTED_PROXY_IPS", "").strip()
    if extra:
        for token in extra.split(","):
            t = token.strip()
            if not t:
                continue
            try:
                net = ipaddress.ip_network(t, strict=False)
                if addr.version == net.version and addr in net:
                    return True
            except ValueError:
                pass
    return False


def extract_client_ip(
    remote_addr: str | None,
    *,
    cf_connecting_ip: str | None = None,
    x_forwarded_for: str | None = None,
    x_real_ip: str | None = None,
) -> str:
    peer = (remote_addr or "").strip()
    if not peer:
        return "unknown"
    if not _is_trusted_proxy_ip(peer):
        return peer

    cf = (cf_connecting_ip or "").strip()
    if cf and _parse_client_ip_obj(cf) is not None:
        return cf

    if x_forwarded_for:
        hops = [h.strip() for h in x_forwarded_for.split(",") if h.strip()]
        for hop in reversed(hops):
            if _parse_client_ip_obj(hop) is not None and not _is_trusted_proxy_ip(hop):
                return hop
        for hop in reversed(hops):
            if _parse_client_ip_obj(hop) is not None:
                return hop

    real = (x_real_ip or "").strip()
    if real and _parse_client_ip_obj(real) is not None:
        return real

    return peer


def match_ip_ban(ip: str, *, scope: str | None = None) -> tuple[str, dict[str, Any]] | None:
    """
    Returns (matched_rule_key, ban_info) if `ip` matches an active ban rule (exact IP or IPv4/IPv6 prefix/CIDR).
    When `scope` is 'site', only site-wide bans match; when `scope` is None, all active bans match.
    """
    addr = _parse_client_ip_obj(ip)
    if addr is None or addr.is_loopback:
        return None

    rules = _get_compiled_ban_rules()
    if not rules:
        return None

    now = datetime.now(timezone.utc)
    found_expired = False

    for key, net, info in rules:
        if addr.version != net.version:
            continue
        if addr not in net:
            continue
        if _is_entry_expired(info, now):
            found_expired = True
            continue
        rule_scope = info.get("scope") or "tickets"
        if scope is not None and rule_scope != scope:
            continue
        if found_expired:
            with _ip_ban_lock:
                data = load_banned_ips_data()
                if prune_expired_bans(data, now):
                    save_banned_ips_data(data)
        return key, info

    if found_expired:
        with _ip_ban_lock:
            data = load_banned_ips_data()
            if prune_expired_bans(data, now):
                save_banned_ips_data(data)
    return None


def list_ip_bans(history_limit: int = 25) -> dict[str, list[dict[str, Any]]]:
    """Prunes expired bans into history and returns current active bans + recent previous bans."""
    now = datetime.now(timezone.utc)
    with _ip_ban_lock:
        data = load_banned_ips_data()
        if prune_expired_bans(data, now):
            save_banned_ips_data(data)

        active: list[dict[str, Any]] = []
        for key, info in data.get("banned", {}).items():
            if not isinstance(info, dict):
                continue
            rem_sec: int | None = None
            if info.get("expires_at"):
                try:
                    exp = datetime.fromisoformat(str(info["expires_at"]))
                    if exp.tzinfo is None:
                        exp = exp.replace(tzinfo=timezone.utc)
                    rem_sec = max(0, int((exp - now).total_seconds()))
                except Exception:
                    rem_sec = None
            active.append({
                "target": key,
                "original_input": info.get("original_input") or key,
                "is_prefix": bool(info.get("is_prefix", "/" in key)),
                "scope": info.get("scope") or "tickets",
                "banned_by": info.get("banned_by") or "unknown",
                "banned_at": info.get("banned_at") or "",
                "expires_at": info.get("expires_at"),
                "remaining_seconds": rem_sec,
                "remaining_str": format_duration_short(rem_sec),
                "reason": info.get("reason") or "No reason provided",
                "hide_logs": bool(info.get("hide_logs", False)),
                "hits": _ip_ban_hits.get(key, 0),
            })
        active.sort(key=lambda x: x.get("banned_at") or "", reverse=True)

        history_raw = [h for h in data.get("history", []) if isinstance(h, dict)]
        history_raw.sort(key=lambda x: x.get("ended_at") or x.get("banned_at") or "", reverse=True)
        if history_limit > 0:
            history_raw = history_raw[:history_limit]

        return {"active": active, "history": history_raw}
