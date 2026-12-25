from copy import deepcopy
from datetime import date, timedelta
import importlib.util
import json
import os
from pathlib import Path
import streamlit as st

from Mastermind import render_mastermind
from LightsOut import render_lights_out
from Othello import render_othello
from ConnectFour import render_connect4
from Mahjong import render_mahjong


def _load_render_sudoku():
    base_dir = Path(__file__).resolve().parent
    for candidate in (base_dir / "Sudoku.py", base_dir / "Sudoku py"):
        if candidate.exists():
            spec = importlib.util.spec_from_file_location("Sudoku", candidate)
            if spec and spec.loader:
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                if hasattr(mod, "render_sudoku"):
                    return mod.render_sudoku

    def _missing_sudoku(player: str | None = None) -> None:
        st.error("Sudoku module file (`Sudoku.py` or `Sudoku py`) was not found next to the main app.")

    return _missing_sudoku


render_sudoku = _load_render_sudoku()

try:
    from storage import load_data, save_data
except ImportError:
    DATA_FILE = os.environ.get("PUZZLE_DATA_FILE", "mastermind_data.json")
    DEFAULT_DATA = {
        "players": {},
        "challenges": [],
        "othello_matches": [],
        "connect4_matches": [],
        "mahjong_challenges": [],
        "sudoku_challenges": [],
        "results": [],
    }

    def load_data() -> dict:
        base = deepcopy(DEFAULT_DATA)
        if not os.path.exists(DATA_FILE):
            return base
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                raw = json.load(f)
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
        except (json.JSONDecodeError, OSError):
            return base

    def save_data(data: dict) -> None:
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

PUZZLES = [
    {"id": "mastermind", "title": "🧠 Mastermind", "subtitle": "Code & pegs", "ready": True},
    {"id": "lights_out", "title": "💡 Lights Out", "subtitle": "Flip 5×5 grid", "ready": True},
    {"id": "othello", "title": "⚫ Othello", "subtitle": "Flip 8×8 discs", "ready": True},
    {"id": "connect4", "title": "🔴 Connect Four", "subtitle": "Drop 4-in-a-row", "ready": True},
    {"id": "mahjong", "title": "🀄 Mahjong", "subtitle": "Match 3D tiles", "ready": True},
    {"id": "sudoku", "title": "🧩 Sudoku", "subtitle": "6×6 logic grid", "ready": True},
]

GAME_BADGES = {
    "mastermind": "🧠",
    "lights_out": "💡",
    "othello": "⚫",
    "connect4": "🔴",
    "mahjong": "🀄",
    "sudoku": "🧩",
}


def clear_game_cache(player: str | None = None) -> None:
    prefixes = (
        "solo_game",
        "solo_draft",
        "create_challenge_draft",
        "match_draft_",
        "lo_game",
        "oth_solo",
        "c4_solo",
        "mj_solo",
        "mj_ch_board",
        "mj_active_ch",
        "sdk_solo",
        "sdk_ch_board",
        "sdk_active_ch",
    )
    keys_to_remove = [
        k
        for k in st.session_state
        if isinstance(k, str)
        and k.startswith(prefixes)
        and (
            player is None
            or player in k
            or k
            in (
                "solo_game",
                "solo_draft",
                "create_challenge_draft",
                "lo_game",
                "oth_solo",
                "c4_solo",
                "mj_solo",
                "sdk_solo",
            )
        )
    ]
    for k in keys_to_remove:
        st.session_state.pop(k, None)


def _sync_game_view_state(player: str, game_id: str, view: str, data: dict) -> None:
    if game_id == "connect4":
        turn_cnt = sum(
            1
            for m in data.get("connect4_matches", [])
            if m.get("status") == "playing" and m.get("turn") == player
        )
        st.session_state["c4_view"] = view
        st.session_state[f"c4_view_radio_{player}_{turn_cnt}"] = view
    elif game_id == "othello":
        turn_cnt = sum(
            1
            for m in data.get("othello_matches", [])
            if m.get("status") == "playing" and m.get("turn") == player
        )
        st.session_state["oth_view"] = view
        st.session_state[f"oth_view_radio_{player}_{turn_cnt}"] = view


def get_weekly_badges(data: dict, player: str) -> str:
    today = date.today()
    monday = today - timedelta(days=today.weekday())
    monday_str = str(monday)

    week_rows = [
        r
        for r in data.get("results", [])
        if str(r.get("date", "")) >= monday_str and r.get("won") is True
    ]
    if not week_rows:
        return ""

    earned: list[str] = []
    for game_id, emoji in GAME_BADGES.items():
        counts: dict[str, int] = {}
        for r in week_rows:
            if r.get("game") == game_id and r.get("player"):
                p_name = r["player"]
                counts[p_name] = counts.get(p_name, 0) + 1
        if counts:
            top_wins = max(counts.values())
            leaders = [p for p, cnt in counts.items() if cnt == top_wins]
            if player in leaders:
                earned.append(emoji)

    return " ".join(earned)


def _is_player_turn(match: dict, player: str) -> bool:
    status = str(match.get("status", "active")).lower()
    if status in ("finished", "completed", "done", "closed"):
        return False
    turn = match.get("turn") or match.get("current_turn")
    return turn == player


def get_waiting_matches(data: dict, player: str) -> dict[str, list[dict]]:
    waiting: dict[str, list[dict]] = {"connect4": [], "othello": []}

    for m in data.get("connect4_matches", []):
        if isinstance(m, dict) and _is_player_turn(m, player):
            waiting["connect4"].append(m)

    for m in data.get("othello_matches", []):
        if isinstance(m, dict) and _is_player_turn(m, player):
            waiting["othello"].append(m)

    return waiting


def get_active_match_counts(data: dict, player: str) -> dict[str, int]:
    c4_active = sum(
        1
        for m in data.get("connect4_matches", [])
        if isinstance(m, dict)
        and m.get("status") == "playing"
        and player in (m.get("red"), m.get("yellow"))
    )
    oth_active = sum(
        1
        for m in data.get("othello_matches", [])
        if isinstance(m, dict)
        and m.get("status") == "playing"
        and player in (m.get("black"), m.get("white"))
    )
    return {"connect4": c4_active, "othello": oth_active}


def handle_auth(data: dict) -> str | None:
    qp = st.query_params
    url_player = qp.get("player", "").strip()
    url_pin = qp.get("pin", "").strip()
    url_game = qp.get("game", "").strip()

    players = data.setdefault("players", {})

    if "current_player" in st.session_state:
        player = st.session_state["current_player"]
        if player in players:
            return player

    if url_player and url_pin:
        matched_name = next(
            (name for name in players if name.lower() == url_player.lower()),
            None,
        )
        if matched_name and players[matched_name].get("pin") == url_pin:
            st.session_state["current_player"] = matched_name
            if url_game in {p["id"] for p in PUZZLES}:
                st.session_state["active_game"] = url_game
            st.query_params["player"] = matched_name
            st.query_params["pin"] = url_pin
            return matched_name

    st.subheader("🔐 Puzzle Box")
    st.caption("Enter your first name and 4-digit PIN. Sign in once, then tap **Add to Home Screen** to stay logged in.")

    name_input = st.text_input("First Name", value=url_player, key="auth_name").strip()
    pin_input = st.text_input("4-Digit PIN", type="password", max_chars=4, key="auth_pin").strip()

    col_login, col_create = st.columns(2)
    with col_login:
        unlock_clicked = st.button("Unlock", use_container_width=True, type="primary")
    with col_create:
        create_clicked = st.button("Create Profile", use_container_width=True)

    if unlock_clicked:
        if not name_input:
            st.error("Please enter your first name.")
        elif not (pin_input.isdigit() and len(pin_input) == 4):
            st.error("PIN must be exactly 4 digits.")
        else:
            matched_name = next(
                (name for name in players if name.lower() == name_input.lower()),
                None,
            )
            if matched_name and players[matched_name].get("pin") == pin_input:
                clear_game_cache()
                st.session_state["current_player"] = matched_name
                st.query_params["player"] = matched_name
                st.query_params["pin"] = pin_input
                st.rerun()
            else:
                st.error("Name or PIN didn't match. Check spelling or tap Create Profile.")

    if create_clicked:
        if not name_input:
            st.error("Please enter your first name.")
        elif not (pin_input.isdigit() and len(pin_input) == 4):
            st.error("PIN must be exactly 4 digits.")
        else:
            latest_data = load_data()
            latest_players = latest_data.setdefault("players", {})
            if any(n.lower() == name_input.lower() for n in latest_players):
                st.error("That name already exists. Enter its PIN and tap Unlock.")
            else:
                latest_players[name_input] = {"pin": pin_input, "created": str(date.today())}
                try:
                    save_data(latest_data)
                except RuntimeError as exc:
                    st.error(str(exc))
                    return None
                data.clear()
                data.update(latest_data)
                clear_game_cache()
                st.session_state["current_player"] = name_input
                st.query_params["player"] = name_input
                st.query_params["pin"] = pin_input
                st.rerun()

    return None


def _opponent_label(match: dict, player: str) -> str:
    p1 = match.get("player1") or match.get("p1") or match.get("white") or match.get("red")
    p2 = match.get("player2") or match.get("p2") or match.get("black") or match.get("yellow")
    if p1 == player and p2:
        return p2
    if p2 == player and p1:
        return p1
    for key in ("opponent", "challenger"):
        if match.get(key) and match.get(key) != player:
            return match[key]
    return "Opponent"


def render_game_list(data: dict, player: str) -> None:
    waiting = get_waiting_matches(data, player)
    active_counts = get_active_match_counts(data, player)
    total_waiting = sum(len(v) for v in waiting.values())

    if total_waiting > 0:
        st.markdown(f"**⏳ Your Turn ({total_waiting})**")
        for game_id, label_prefix, active_key in (
            ("connect4", "🔴 Connect Four", "c4_active_match_id"),
            ("othello", "⚫ Othello", "oth_active_match_id"),
        ):
            for idx, match in enumerate(waiting.get(game_id, [])):
                opp = _opponent_label(match, player)
                match_id = match.get("id") or match.get("match_id")
                col_txt, col_btn = st.columns([3, 1])
                col_txt.write(f"{label_prefix} vs **{opp}**")
                if col_btn.button(
                    "Play",
                    key=f"hub_play_{game_id}_{match_id or idx}_{idx}",
                    use_container_width=True,
                ):
                    clear_game_cache(player)
                    st.session_state["active_game"] = game_id
                    if match_id is not None:
                        st.session_state[active_key] = match_id
                    _sync_game_view_state(player, game_id, "Match", data)
                    st.query_params["game"] = game_id
                    st.rerun()

    st.markdown("**🎮 Game List**")
    st.caption("Pick a puzzle to play")

    for i in range(0, len(PUZZLES), 2):
        left_col, right_col = st.columns(2)
        for col, item in zip((left_col, right_col), PUZZLES[i : i + 2]):
            game_id = item["id"]
            wait_count = len(waiting.get(game_id, []))
            active_count = active_counts.get(game_id, 0)
            subtitle = f"⏳ {wait_count} waiting" if wait_count > 0 else item["subtitle"]
            button_label = f"{item['title']}\n{subtitle}"

            if item["ready"]:
                if col.button(
                    button_label,
                    key=f"open_{game_id}",
                    use_container_width=True,
                ):
                    clear_game_cache(player)
                    st.session_state["active_game"] = game_id
                    if game_id in ("connect4", "othello"):
                        target_view = "Match" if (wait_count > 0 or active_count > 0) else "Solo"
                        _sync_game_view_state(player, game_id, target_view, data)
                    st.query_params["game"] = game_id
                    st.rerun()
            else:
                col.button(
                    button_label,
                    key=f"locked_{game_id}",
                    use_container_width=True,
                    disabled=True,
                )


def main() -> None:
    st.set_page_config(
        page_title="Puzzle Box",
        page_icon="🧩",
        layout="centered",
    )

    st.markdown(
        """
        <style>
        .block-container { padding-top: 2.75rem; padding-bottom: 3.5rem; }
        div[data-testid="stVerticalBlock"] > div { gap: 0.35rem; }
        div[data-testid="stHorizontalBlock"] {
            flex-wrap: nowrap !important;
            gap: 0.25rem !important;
            align-items: center !important;
        }
        div[data-testid="stHorizontalBlock"] > div {
            flex: 1 1 0 !important;
            min-width: 0 !important;
        }
        div[data-testid="stHorizontalBlock"] button {
            padding: 0.3rem 0.15rem !important;
            font-size: 0.88rem !important;
        }
        .mm-guess-row {
            white-space: nowrap;
            overflow-x: auto;
            font-size: 0.92rem;
            padding: 0.15rem 0;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    data = load_data()
    player = handle_auth(data)
    if player is None:
        return

    st.session_state.setdefault("active_game", None)
    active_game = st.session_state["active_game"]

    badges = get_weekly_badges(data, player)
    badge_suffix = f" {badges}" if badges else ""

    st.markdown(f"**Puzzle Box** · 🧩 {player}{badge_suffix}")

    status = st.session_state.get("gist_status")
    if status and status != "connected":
        st.caption(f"Storage status: {status}")

    if active_game is None:
        render_game_list(data, player)
        return

    game_labels = {
        "mastermind": "**🧠 Mastermind**",
        "lights_out": "**💡 Lights Out**",
        "othello": "**⚫ Othello**",
        "connect4": "**🔴 Connect Four**",
        "mahjong": "**🀄 Mahjong**",
        "sudoku": "**🧩 Sudoku**",
    }
    nav_left, nav_right = st.columns(2)
    if nav_left.button("← Games", key="back_to_games_btn", use_container_width=True):
        clear_game_cache(player)
        st.session_state["active_game"] = None
        if "game" in st.query_params:
            del st.query_params["game"]
        st.rerun()
    nav_right.markdown(game_labels.get(active_game, ""))

    if active_game == "mastermind":
        render_mastermind(player=player)
    elif active_game == "lights_out":
        render_lights_out(player=player)
    elif active_game == "othello":
        render_othello(player=player)
    elif active_game == "connect4":
        render_connect4(player=player)
    elif active_game == "mahjong":
        render_mahjong(player=player)
    elif active_game == "sudoku":
        render_sudoku(player=player)


if __name__ == "__main__":
    main()
