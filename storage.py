import json
import os
import threading
import urllib.error
import urllib.request
from copy import deepcopy

try:
    import streamlit as st
except ImportError:
    st = None

DATA_FILE = "puzzle_box_data.json"
GIST_FILENAME = "puzzle_box_data.json"
_LOCK = threading.Lock()

DEFAULT_DATA = {
    "players": {},
    "challenges": [],
    "othello_matches": [],
    "connect4_matches": [],
    "mahjong_challenges": [],
    "results": [],
}


def _normalize(raw: object) -> dict:
    base = deepcopy(DEFAULT_DATA)
    if not isinstance(raw, dict):
        return base
    for key, default_val in base.items():
        val = raw.get(key, default_val)
        if isinstance(default_val, dict) and not isinstance(val, dict):
            val = deepcopy(default_val)
        elif isinstance(default_val, list) and not isinstance(val, list):
            val = deepcopy(default_val)
        base[key] = val
    return base


def _get_gist_config() -> tuple[str | None, str | None]:
    token = os.environ.get("GITHUB_TOKEN")
    gist_id = os.environ.get("GIST_ID")
    if st is not None:
        try:
            if not token:
                token = st.secrets.get("GITHUB_TOKEN")
            if not gist_id:
                gist_id = st.secrets.get("GIST_ID")
        except Exception:
            pass
    token = (token or "").strip() or None
    gist_id = (gist_id or "").strip() or None
    return token, gist_id


def _load_local() -> dict:
    if not os.path.exists(DATA_FILE):
        return deepcopy(DEFAULT_DATA)
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return _normalize(json.load(f))
    except (json.JSONDecodeError, OSError):
        return deepcopy(DEFAULT_DATA)


def _save_local(data: dict) -> None:
    try:
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except OSError:
        pass


def load_data() -> dict:
    """Load Puzzle Box data from GitHub Gist (falls back to local JSON if unset/offline)."""
    token, gist_id = _get_gist_config()
    if not token or not gist_id:
        with _LOCK:
            if st is not None:
                st.session_state["gist_status"] = "local_only"
            return _load_local()

    url = f"https://api.github.com/gists/{gist_id}"
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "FamilyPuzzleBox",
        },
        method="GET",
    )
    with _LOCK:
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            files = payload.get("files") or {}
            entry = files.get(GIST_FILENAME) or (next(iter(files.values())) if files else None)
            if entry and "content" in entry:
                data = _normalize(json.loads(entry["content"]))
                _save_local(data)
                if st is not None:
                    st.session_state["gist_status"] = "connected"
                return data
        except urllib.error.HTTPError as e:
            if st is not None:
                st.session_state["gist_status"] = f"HTTP {e.code}"
        except (urllib.error.URLError, json.JSONDecodeError, OSError, KeyError) as e:
            if st is not None:
                st.session_state["gist_status"] = type(e).__name__
        return _load_local()


def save_data(data: dict) -> None:
    """Save Puzzle Box data to local JSON and push the update to the GitHub Gist."""
    clean = _normalize(data)
    token, gist_id = _get_gist_config()

    with _LOCK:
        _save_local(clean)
        if not token or not gist_id:
            return

        url = f"https://api.github.com/gists/{gist_id}"
        body = json.dumps(
            {
                "files": {
                    GIST_FILENAME: {
                        "content": json.dumps(clean, indent=2),
                    }
                }
            }
        ).encode("utf-8")

        req = urllib.request.Request(
            url,
            data=body,
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "Content-Type": "application/json",
                "User-Agent": "FamilyPuzzleBox",
            },
            method="PATCH",
        )
        try:
            with urllib.request.urlopen(req, timeout=10):
                pass
            if st is not None:
                st.session_state["gist_status"] = "connected"
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", errors="replace")[:200]
            if st is not None:
                st.session_state["gist_status"] = f"HTTP {e.code}"
            raise RuntimeError(f"GitHub Gist save failed (HTTP {e.code}): {detail}") from e
        except (urllib.error.URLError, OSError) as e:
            if st is not None:
                st.session_state["gist_status"] = type(e).__name__
            raise RuntimeError(f"GitHub Gist save failed: {e}") from e
