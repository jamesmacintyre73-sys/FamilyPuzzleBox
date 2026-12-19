from __future__ import annotations

import json
import uuid
from datetime import date
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import streamlit as st

DEFAULT_GIST_ID = "82da18c49c639ff8886f7e2d674eef27"
GIST_FILENAME = "puzzle_box_data.json"

PLAYER_DOTS: list[tuple[str, str]] = [
    ("#ef4444", "red"),
    ("#eab308", "yellow"),
    ("#3b82f6", "blue"),
    ("#22c55e", "green"),
    ("#a855f7", "purple"),
    ("#f97316", "orange"),
    ("#e5e7eb", "white"),
    ("#64748b", "slate"),
]


def _get_gist_config() -> tuple[str, str]:
    token = ""
    gist_id = DEFAULT_GIST_ID
    try:
        secrets = st.secrets
        token = str(secrets.get("GITHUB_TOKEN", "") or "").strip()
        raw_gist_id = str(secrets.get("GIST_ID", DEFAULT_GIST_ID) or "").strip()
        if raw_gist_id:
            gist_id = raw_gist_id
    except Exception:
        pass
    return token, gist_id


def assign_player_dot(players: dict[str, Any]) -> int:
    used = {i: 0 for i in range(len(PLAYER_DOTS))}
    for profile in (players or {}).values():
        if not isinstance(profile, dict):
            continue
        idx = profile.get("color_idx")
        if isinstance(idx, int) and idx in used:
            used[idx] += 1

    for idx in range(len(PLAYER_DOTS)):
        if used[idx] == 0:
            return idx

    return min(used, key=lambda i: used[i])


def migrate_players_schema(data: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    """Upgrade legacy string-keyed players[name] = {...} into UID-keyed profiles."""
    changed = False
    raw_players = data.get("players")
    if not isinstance(raw_players, dict):
        data["players"] = {}
        return data, True

    new_players: dict[str, dict[str, Any]] = {}
    name_to_pid: dict[str, str] = {}

    for key, val in raw_players.items():
        if isinstance(val, dict) and "display_name" in val:
            pid = str(key)
            profile = dict(val)
            if not isinstance(profile.get("color_idx"), int):
                profile["color_idx"] = assign_player_dot(new_players)
                changed = True
            new_players[pid] = profile
            name_to_pid[str(profile["display_name"]).strip().lower()] = pid
        else:
            changed = True
            display_name = str(key).strip()
            slug = "".join(ch if ch.isalnum() else "_" for ch in display_name.lower()).strip("_") or "player"
            pid = f"{slug}_{uuid.uuid4().hex[:4]}"
            profile = val if isinstance(val, dict) else {}
            migrated = {
                "display_name": display_name,
                "pin": str(profile.get("pin", "0000")),
                "color_idx": (
                    profile.get("color_idx")
                    if isinstance(profile.get("color_idx"), int)
                    else assign_player_dot(new_players)
                ),
                "created": str(profile.get("created") or date.today()),
                "stats": (
                    profile.get("stats")
                    if isinstance(profile.get("stats"), dict)
                    else {"plays": 0, "wins": 0}
                ),
            }
            new_players[pid] = migrated
            name_to_pid[display_name.lower()] = pid

    matches = data.get("matches")
    if isinstance(matches, list):
        for m in matches:
            if not isinstance(m, dict):
                continue
            for field in ("red", "yellow", "turn", "winner"):
                val = m.get(field)
                if isinstance(val, str) and val not in new_players:
                    mapped = name_to_pid.get(val.strip().lower())
                    if mapped:
                        m[field] = mapped
                        changed = True

    data["players"] = new_players
    if not isinstance(data.get("matches"), list):
        data["matches"] = []
        changed = True
    if not isinstance(data.get("results"), list):
        data["results"] = []
        changed = True
    return data, changed


def _default_data() -> dict[str, Any]:
    return {"players": {}, "matches": [], "results": []}


def load_data() -> dict[str, Any]:
    token, gist_id = _get_gist_config()
    if not token:
        raise RuntimeError("Missing GITHUB_TOKEN in Streamlit Secrets.")

    url = f"https://api.github.com/gists/{gist_id}"
    req = Request(
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "puzzle-box-app",
        },
        method="GET",
    )

    try:
        with urlopen(req, timeout=15) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Failed to load Gist data: {exc}") from exc

    files = payload.get("files") or {}
    target_file = files.get(GIST_FILENAME) or next(iter(files.values()), None)
    if not target_file or not target_file.get("content"):
        return _default_data()

    try:
        parsed = json.loads(target_file["content"])
    except json.JSONDecodeError:
        return _default_data()

    if not isinstance(parsed, dict):
        return _default_data()

    migrated, _ = migrate_players_schema(parsed)
    return migrated


def save_data(data: dict[str, Any]) -> None:
    token, gist_id = _get_gist_config()
    if not token:
        raise RuntimeError("Missing GITHUB_TOKEN in Streamlit Secrets.")

    migrated, _ = migrate_players_schema(data)
    url = f"https://api.github.com/gists/{gist_id}"
    body = json.dumps(
        {
            "files": {
                GIST_FILENAME: {
                    "content": json.dumps(migrated, indent=2, sort_keys=True),
                }
            }
        }
    ).encode("utf-8")

    req = Request(
        url,
        data=body,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "User-Agent": "puzzle-box-app",
        },
        method="PATCH",
    )

    try:
        with urlopen(req, timeout=15) as resp:
            resp.read()
    except (HTTPError, URLError, TimeoutError) as exc:
        raise RuntimeError(f"Failed to save Gist data: {exc}") from exc
