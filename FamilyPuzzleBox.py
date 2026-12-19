from __future__ import annotations

import json
import uuid
from datetime import date
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import streamlit as st

DEFAULT_GIST_ID = "82da18c49c639ff8886f7e2d674eef27"
PREFERRED_GIST_FILENAMES = ("puzzle_box_data.json", "family_puzzle_box.json", "data.json")

ROWS, COLS = 6, 7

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

PUZZLES = [
    {"id": "quick_tally", "title": "Quick Tally", "desc": "Log a solo round and verify Gist saves."},
    {"id": "connect4_local", "title": "Connect 4", "desc": "Jump into a saved 2-player match from Matches."},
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


def _pick_gist_file(files: dict[str, Any]) -> tuple[str, dict[str, Any] | None]:
    if not isinstance(files, dict) or not files:
        return PREFERRED_GIST_FILENAMES[0], None
    for name in PREFERRED_GIST_FILENAMES:
        if name in files and isinstance(files[name], dict):
            return name, files[name]
    for name, meta in files.items():
        if isinstance(meta, dict) and str(name).lower().endswith(".json"):
            return name, meta
    first_name, first_meta = next(iter(files.items()))
    return first_name, first_meta if isinstance(first_meta, dict) else None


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


def new_board() -> list[list[str]]:
    return [["" for _ in range(COLS)] for _ in range(ROWS)]


def drop_piece(board: list[list[str]], col: int, mark: str) -> int | None:
    for r in range(ROWS - 1, -1, -1):
        if board[r][col] == "":
            board[r][col] = mark
            return r
    return None


def check_winner(board: list[list[str]], mark: str) -> bool:
    for r in range(ROWS):
        for c in range(COLS - 3):
            if all(board[r][c + i] == mark for i in range(4)):
                return True
    for r in range(ROWS - 3):
        for c in range(COLS):
            if all(board[r + i][c] == mark for i in range(4)):
                return True
    for r in range(ROWS - 3):
        for c in range(COLS - 3):
            if all(board[r + i][c + i] == mark for i in range(4)):
                return True
    for r in range(3, ROWS):
        for c in range(COLS - 3):
            if all(board[r - i][c + i] == mark for i in range(4)):
                return True
    return False


def board_full(board: list[list[str]]) -> bool:
    return all(board[0][c] != "" for c in range(COLS))


def migrate_data(data: dict[str, Any]) -> dict[str, Any]:
    raw_players = data.get("players")
    if not isinstance(raw_players, dict):
        raw_players = {}

    new_players: dict[str, dict[str, Any]] = {}
    name_to_pid: dict[str, str] = {}

    for key, val in raw_players.items():
        if isinstance(val, dict) and "display_name" in val:
            pid = str(key)
            profile = dict(val)
            if not isinstance(profile.get("color_idx"), int):
                profile["color_idx"] = assign_player_dot(new_players)
            profile.setdefault("stats", {"plays": 0, "wins": 0})
            new_players[pid] = profile
            name_to_pid[str(profile["display_name"]).strip().lower()] = pid
        else:
            display_name = str(key).strip()
            slug = "".join(ch if ch.isalnum() else "_" for ch in display_name.lower()).strip("_") or "player"
            pid = f"{slug}_{uuid.uuid4().hex[:4]}"
            profile = val if isinstance(val, dict) else {}
            new_players[pid] = {
                "display_name": display_name,
                "pin": str(profile.get("pin", "")).strip(),
                "color_idx": (
                    profile.get("color_idx")
                    if isinstance(profile.get("color_idx"), int)
                    else assign_player_dot(new_players)
                ),
                "created": str(profile.get("created") or date.today()),
                "stats": profile.get("stats") if isinstance(profile.get("stats"), dict) else {"plays": 0, "wins": 0},
            }
            name_to_pid[display_name.lower()] = pid

    matches = data.get("matches") if isinstance(data.get("matches"), list) else []
    for m in matches:
        if isinstance(m, dict):
            for field in ("red", "yellow", "turn", "winner"):
                val = m.get(field)
                if isinstance(val, str) and val not in new_players:
                    mapped = name_to_pid.get(val.strip().lower())
                    if mapped:
                        m[field] = mapped
            if not isinstance(m.get("board"), list):
                m["board"] = new_board()

    results = data.get("results") if isinstance(data.get("results"), list) else []
    return {"players": new_players, "matches": matches, "results": results}


def load_data() -> dict[str, Any]:
    token, gist_id = _get_gist_config()
    if not token:
        raise RuntimeError("Missing GITHUB_TOKEN in Streamlit Secrets.")

    req = Request(
        f"https://api.github.com/gists/{gist_id}",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "family-puzzle-box",
        },
        method="GET",
    )
    try:
        with urlopen(req, timeout=15) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Failed to load Gist data: {exc}") from exc

    files = payload.get("files") or {}
    filename, target = _pick_gist_file(files)
    st.session_state["gist_filename"] = filename

    if not target or not target.get("content"):
        return {"players": {}, "matches": [], "results": []}

    try:
        parsed = json.loads(target["content"])
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Invalid JSON in Gist file '{filename}': {exc}") from exc

    if not isinstance(parsed, dict):
        return {"players": {}, "matches": [], "results": []}
    return migrate_data(parsed)


def save_data(data: dict[str, Any]) -> None:
    token, gist_id = _get_gist_config()
    if not token:
        raise RuntimeError("Missing GITHUB_TOKEN in Streamlit Secrets.")

    filename = str(st.session_state.get("gist_filename") or PREFERRED_GIST_FILENAMES[0])
    migrated = migrate_data(data)
    body = json.dumps(
        {"files": {filename: {"content": json.dumps(migrated, indent=2, sort_keys=True)}}}
    ).encode("utf-8")
    req = Request(
        f"https://api.github.com/gists/{gist_id}",
        data=body,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "User-Agent": "family-puzzle-box",
        },
        method="PATCH",
    )
    try:
        with urlopen(req, timeout=15) as resp:
            resp.read()
    except (HTTPError, URLError, TimeoutError) as exc:
        raise RuntimeError(f"Failed to save Gist data: {exc}") from exc


def clear_game_cache() -> None:
    for key in ("active_game", "active_match_id", "auth_error"):
        st.session_state.pop(key, None)


def _set_query_params(pid: str, pin: str) -> None:
    try:
        st.query_params["pid"] = pid
        st.query_params["pin"] = pin
    except Exception:
        pass


def _clear_query_params() -> None:
    try:
        st.query_params.clear()
    except Exception:
        pass


def player_name(players: dict[str, Any], pid: str) -> str:
    return str((players.get(pid) or {}).get("display_name") or pid)


def player_dot_html(players: dict[str, Any], pid: str, show_tag: bool = False) -> str:
    profile = players.get(pid) or {}
    idx = profile.get("color_idx")
    if isinstance(idx, int) and 0 <= idx < len(PLAYER_DOTS):
        hex_color = PLAYER_DOTS[idx][0]
    else:
        hex_color = PLAYER_DOTS[sum(ord(ch) for ch in pid) % len(PLAYER_DOTS)][0]
    name = player_name(players, pid)
    tag = f' <span style="opacity:0.65;font-size:0.82em;">#{pid.split("_")[-1][:4]}</span>' if show_tag else ""
    return (
        f'<span style="display:inline-flex;align-items:center;gap:7px;font-weight:600;">'
        f'<span style="width:10px;height:10px;border-radius:50%;background:{hex_color};display:inline-block;flex-shrink:0;"></span>'
        f"<span>{name}</span>{tag}"
        f"</span>"
    )


def _find_players_by_name_and_pin(players: dict[str, Any], name: str, pin: str) -> list[tuple[str, dict[str, Any]]]:
    target = name.strip().lower()
    pin_clean = pin.strip()
    out: list[tuple[str, dict[str, Any]]] = []
    for pid, profile in players.items():
        if not isinstance(profile, dict):
            continue
        disp = str(profile.get("display_name") or pid).strip().lower()
        stored_pin = str(profile.get("pin", "")).strip()
        if disp == target and stored_pin == pin_clean:
            out.append((pid, profile))
    return out


def _persist(data: dict[str, Any], latest_data: dict[str, Any]) -> bool:
    try:
        save_data(latest_data)
    except RuntimeError as exc:
        st.error(str(exc))
        return False
    data.clear()
    data.update(latest_data)
    return True


def handle_auth(data: dict[str, Any]) -> str | None:
    qp = st.query_params
    url_pid = str(qp.get("pid", "") or qp.get("player", "") or "").strip()
    url_pin = str(qp.get("pin", "") or "").strip()
    url_game = str(qp.get("game", "") or "").strip()
    players = data.setdefault("players", {})

    logged_out = bool(st.session_state.get("logged_out"))
    current_pid = None if logged_out else st.session_state.get("current_pid")
    if isinstance(current_pid, str) and current_pid in players:
        return current_pid

    if not logged_out and url_pid and url_pin:
        if url_pid in players and str(players[url_pid].get("pin", "")).strip() == url_pin:
            st.session_state["current_pid"] = url_pid
            if url_game in {p["id"] for p in PUZZLES}:
                st.session_state["active_game"] = url_game
            return url_pid
        legacy_matches = _find_players_by_name_and_pin(players, url_pid, url_pin)
        if len(legacy_matches) == 1:
            pid = legacy_matches[0][0]
            st.session_state["current_pid"] = pid
            _set_query_params(pid, url_pin)
            return pid

    st.subheader("🔐 Family Puzzle Box")
    st.caption("Sign in once, then tap **Add to Home Screen** on your phone to stay logged in automatically.")

    tab_login, tab_new = st.tabs(["Existing Player", "New Player"])

    with tab_login:
        with st.form("login_form", clear_on_submit=False):
            name_input = st.text_input("First Name", placeholder="e.g., James", key="login_name").strip()
            pin_input = st.text_input("4-Digit PIN", type="password", max_chars=4, key="login_pin").strip()
            submitted = st.form_submit_button("Unlock", use_container_width=True, type="primary")

        if submitted:
            if not name_input or not pin_input:
                st.error("Enter both your first name and 4-digit PIN.")
            else:
                matches = _find_players_by_name_and_pin(players, name_input, pin_input)
                if len(matches) == 1:
                    pid = matches[0][0]
                    clear_game_cache()
                    st.session_state.pop("logged_out", None)
                    st.session_state["current_pid"] = pid
                    _set_query_params(pid, pin_input)
                    st.rerun()
                elif len(matches) > 1:
                    st.session_state["pending_matches"] = [pid for pid, _ in matches]
                    st.session_state["pending_pin"] = pin_input
                    st.rerun()
                else:
                    st.error("Name or PIN didn't match.")

        pending = st.session_state.get("pending_matches") or []
        if pending:
            st.info("Multiple profiles match that name and PIN. Pick yours:")
            for pid in pending:
                if pid not in players:
                    continue
                c1, c2 = st.columns([3, 1])
                with c1:
                    st.markdown(player_dot_html(players, pid, show_tag=True), unsafe_allow_html=True)
                with c2:
                    if st.button("Select", key=f"pick_{pid}", use_container_width=True):
                        pin_val = st.session_state.get("pending_pin", "")
                        st.session_state.pop("pending_matches", None)
                        st.session_state.pop("pending_pin", None)
                        st.session_state.pop("logged_out", None)
                        clear_game_cache()
                        st.session_state["current_pid"] = pid
                        _set_query_params(pid, pin_val)
                        st.rerun()

    with tab_new:
        with st.form("new_player_form", clear_on_submit=False):
            new_name = st.text_input("First Name", placeholder="e.g., James", key="new_name").strip()
            new_pin = st.text_input("Choose a 4-Digit PIN", type="password", max_chars=4, key="new_pin").strip()
            confirm_pin = st.text_input("Confirm 4-Digit PIN", type="password", max_chars=4, key="confirm_pin").strip()
            created = st.form_submit_button("Create Profile & Start", use_container_width=True, type="primary")

        if created:
            if not new_name:
                st.error("Please enter your name.")
            elif not (new_pin.isdigit() and len(new_pin) == 4):
                st.error("PIN must be exactly 4 digits.")
            elif new_pin != confirm_pin:
                st.error("PINs don't match.")
            else:
                try:
                    latest_data = load_data()
                except RuntimeError as exc:
                    st.error(str(exc))
                    return None
                latest_players = latest_data.setdefault("players", {})
                if _find_players_by_name_and_pin(latest_players, new_name, new_pin):
                    st.error("A profile with that exact name and PIN already exists. Try Existing Player.")
                else:
                    slug = "".join(ch if ch.isalnum() else "_" for ch in new_name.lower()).strip("_") or "player"
                    pid = f"{slug}_{uuid.uuid4().hex[:4]}"
                    latest_players[pid] = {
                        "display_name": new_name,
                        "pin": new_pin,
                        "color_idx": assign_player_dot(latest_players),
                        "created": str(date.today()),
                        "stats": {"plays": 0, "wins": 0},
                    }
                    if not _persist(data, latest_data):
                        return None
                    clear_game_cache()
                    st.session_state.pop("logged_out", None)
                    st.session_state["current_pid"] = pid
                    _set_query_params(pid, new_pin)
                    st.rerun()

    return None


def render_connect4(data: dict[str, Any], current_pid: str, match_id: str) -> None:
    players = data.setdefault("players", {})
    matches = data.setdefault("matches", [])
    match = next((m for m in matches if m.get("id") == match_id), None)
    if not match:
        st.session_state.pop("active_match_id", None)
        st.rerun()

    if st.button("← Back to Saves"):
        st.session_state.pop("active_match_id", None)
        st.rerun()

    red_pid = match.get("red", "")
    yellow_pid = match.get("yellow")
    status = match.get("status", "playing")
    turn_pid = match.get("turn", "")

    st.markdown(f"### {match.get('label')} · `{match_id}`")
    red_html = player_dot_html(players, red_pid, show_tag=True) if red_pid in players else "Unknown"
    yellow_html = player_dot_html(players, yellow_pid, show_tag=True) if yellow_pid in players else "Waiting..."
    st.markdown(f"🔴 {red_html} &nbsp;vs&nbsp; 🟡 {yellow_html}", unsafe_allow_html=True)

    if status == "finished":
        winner_pid = match.get("winner", "")
        st.success(f"Winner: {player_name(players, winner_pid)} #{winner_pid.split('_')[-1][:4]}")
    elif status == "draw":
        st.info("Match ended in a draw.")
    elif status == "waiting":
        st.warning("Waiting for a second player to join with code " + match_id)
    else:
        st.info(f"Turn: {player_name(players, turn_pid)} #{turn_pid.split('_')[-1][:4]}")

    board = match.get("board") or new_board()
    can_move = status == "playing" and current_pid in {red_pid, yellow_pid} and current_pid == turn_pid

    cols = st.columns(COLS)
    for c in range(COLS):
        with cols[c]:
            if st.button(f"↓ {c + 1}", key=f"drop_{match_id}_{c}", disabled=not can_move, use_container_width=True):
                try:
                    latest_data = load_data()
                except RuntimeError as exc:
                    st.error(str(exc))
                    continue
                latest_match = next((m for m in latest_data.setdefault("matches", []) if m.get("id") == match_id), None)
                if not latest_match:
                    continue
                b = latest_match.get("board") or new_board()
                mark = "R" if latest_match.get("turn") == latest_match.get("red") else "Y"
                if drop_piece(b, c, mark) is not None:
                    latest_match["board"] = b
                    latest_match["moves"] = int(latest_match.get("moves", 0)) + 1
                    if check_winner(b, mark):
                        latest_match["status"] = "finished"
                        latest_match["winner"] = current_pid
                        st_obj = latest_data["players"].setdefault(current_pid, {}).setdefault("stats", {"plays": 0, "wins": 0})
                        st_obj["wins"] = int(st_obj.get("wins", 0)) + 1
                        for p_id in (latest_match.get("red"), latest_match.get("yellow")):
                            if p_id in latest_data["players"]:
                                p_st = latest_data["players"][p_id].setdefault("stats", {"plays": 0, "wins": 0})
                                p_st["plays"] = int(p_st.get("plays", 0)) + 1
                    elif board_full(b):
                        latest_match["status"] = "draw"
                    else:
                        latest_match["turn"] = yellow_pid if current_pid == red_pid else red_pid
                    if _persist(data, latest_data):
                        st.rerun()

    grid_html = ['<div style="display:grid;grid-template-columns:repeat(7,1fr);gap:6px;background:#1d4ea3;padding:10px;border-radius:12px;">']
    for r in range(ROWS):
        for c in range(COLS):
            cell = board[r][c]
            bg = "#ef4444" if cell == "R" else "#eab308" if cell == "Y" else "#11141a"
            grid_html.append(
                f'<div style="aspect-ratio:1/1;border-radius:50%;background:{bg};border:2px solid rgba(255,255,255,0.12);"></div>'
            )
    grid_html.append("</div>")
    st.markdown("".join(grid_html), unsafe_allow_html=True)


def main() -> None:
    st.set_page_config(page_title="Family Puzzle Box", page_icon="🔐", layout="centered")
    try:
        data = load_data()
    except RuntimeError as exc:
        st.error(str(exc))
        st.stop()

    current_pid = handle_auth(data)
    if not current_pid:
        st.stop()

    players = data.setdefault("players", {})
    c1, c2 = st.columns([3, 1])
    with c1:
        st.markdown(player_dot_html(players, current_pid, show_tag=True), unsafe_allow_html=True)
    with c2:
        if st.button("Switch", use_container_width=True):
            clear_game_cache()
            st.session_state.pop("current_pid", None)
            st.session_state["logged_out"] = True
            _clear_query_params()
            st.rerun()

    st.divider()

    active_match_id = st.session_state.get("active_match_id")
    if isinstance(active_match_id, str) and active_match_id:
        render_connect4(data, current_pid, active_match_id)
        st.stop()

    tab_play, tab_matches, tab_players = st.tabs(["Play", "Matches", "Players"])

    with tab_play:
        for puzzle in PUZZLES:
            with st.container(border=True):
                st.markdown(f"**{puzzle['title']}**")
                st.caption(puzzle["desc"])
                if st.button("Log Quick Play", key=f"play_{puzzle['id']}"):
                    try:
                        latest_data = load_data()
                    except RuntimeError as exc:
                        st.error(str(exc))
                        continue
                    stats = latest_data.setdefault("players", {}).setdefault(current_pid, {}).setdefault(
                        "stats", {"plays": 0, "wins": 0}
                    )
                    stats["plays"] = int(stats.get("plays", 0)) + 1
                    latest_data.setdefault("results", []).append(
                        {"pid": current_pid, "game": puzzle["id"], "date": str(date.today())}
                    )
                    if _persist(data, latest_data):
                        st.toast("Saved to Gist!")
                        st.rerun()

    with tab_matches:
        other_pids = [pid for pid in players if pid != current_pid]
        with st.form("create_match_form"):
            label = st.text_input("Save Name (optional)", placeholder="e.g., Lunch Match")
            opp = st.selectbox(
                "Opponent",
                options=["open"] + other_pids,
                format_func=lambda x: "Open Seat (Join by Code)" if x == "open" else f"{player_name(players, x)} #{x.split('_')[-1][:4]}",
            )
            create_btn = st.form_submit_button("Start Match", type="primary")
        if create_btn:
            try:
                latest_data = load_data()
            except RuntimeError as exc:
                st.error(str(exc))
            else:
                match_id = uuid.uuid4().hex[:6].upper()
                latest_data.setdefault("matches", []).append(
                    {
                        "id": match_id,
                        "label": label.strip() or f"Match #{match_id}",
                        "red": current_pid,
                        "yellow": None if opp == "open" else opp,
                        "turn": current_pid,
                        "board": new_board(),
                        "moves": 0,
                        "status": "waiting" if opp == "open" else "playing",
                        "winner": None,
                        "created": str(date.today()),
                    }
                )
                if _persist(data, latest_data):
                    st.session_state["active_match_id"] = match_id
                    st.rerun()

        join_code = st.text_input("Join Open Match by Code", placeholder="e.g., 7K9P2A").strip().upper()
        if st.button("Join Match") and join_code:
            try:
                latest_data = load_data()
            except RuntimeError as exc:
                st.error(str(exc))
            else:
                joined = False
                for m in latest_data.setdefault("matches", []):
                    if m.get("id") == join_code and m.get("yellow") is None and m.get("red") != current_pid:
                        m["yellow"] = current_pid
                        m["status"] = "playing"
                        joined = True
                        break
                if joined and _persist(data, latest_data):
                    st.session_state["active_match_id"] = join_code
                    st.rerun()
                elif not joined:
                    st.warning("No open match found with that code.")

        for m in reversed((data.get("matches") or [])[-10:]):
            with st.container(border=True):
                st.markdown(f"**{m.get('label')}** · `{m.get('id')}` · *{m.get('status')}*")
                red_html = player_dot_html(players, m.get("red", ""), show_tag=True) if m.get("red") in players else "Unknown"
                yellow_html = player_dot_html(players, m.get("yellow", ""), show_tag=True) if m.get("yellow") in players else "Waiting..."
                st.markdown(f"{red_html} vs {yellow_html}", unsafe_allow_html=True)
                if st.button("Open Match", key=f"open_{m.get('id')}"):
                    st.session_state["active_match_id"] = m.get("id")
                    st.rerun()

    with tab_players:
        rows = []
        for pid, prof in players.items():
            if isinstance(prof, dict):
                st_obj = prof.get("stats") or {}
                rows.append((pid, int(st_obj.get("wins", 0)), int(st_obj.get("plays", 0))))
        rows.sort(key=lambda r: (-r[1], -r[2]))
        for pid, wins, plays in rows:
            c_l, c_r = st.columns([3, 1])
            with c_l:
                st.markdown(player_dot_html(players, pid, show_tag=True), unsafe_allow_html=True)
            with c_r:
                st.caption(f"{wins}W / {plays}P")


if __name__ == "__main__":
    main()
