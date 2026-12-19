import json
import os
import tempfile
import threading
from copy import deepcopy
from datetime import date, timedelta
import streamlit as st
from Mastermind import render_mastermind
from LightsOut import render_lights_out
from Othello import render_othello
from ConnectFour import render_connect4
from Mahjong import render_mahjong

DATA_FILE = os.environ.get("PUZZLE_DATA_FILE", "mastermind_data.json")
_DATA_LOCK = threading.Lock()

DEFAULT_DATA = {
    "players": {},
    "challenges": [],
    "othello_matches": [],
    "connect4_matches": [],
    "mahjong_challenges": [],
    "results": [],
}

PUZZLES = [
    {"id": "mastermind", "title": "🧠 Mastermind", "subtitle": "Code & pegs", "ready": True},
    {"id": "lights_out", "title": "💡 Lights Out", "subtitle": "Flip 5×5 grid", "ready": True},
    {"id": "othello", "title": "⚫ Othello", "subtitle": "Flip 8×8 discs", "ready": True},
    {"id": "connect4", "title": "🔴 Connect Four", "subtitle": "Drop 4-in-a-row", "ready": True},
    {"id": "mahjong", "title": "🀄 Mahjong", "subtitle": "Match 3D tiles", "ready": True},
]

GAME_BADGES = {
    "mastermind": "🧠",
    "lights_out": "💡",
    "othello": "⚫",
    "connect4": "🔴",
    "mahjong": "🀄",
}


def _normalize_schema(raw: object) -> dict:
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


def load_data() -> dict:
    with _DATA_LOCK:
        if not os.path.exists(DATA_FILE):
            return deepcopy(DEFAULT_DATA)
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                return _normalize_schema(json.load(f))
        except (json.JSONDecodeError, OSError):
            bak = f"{DATA_FILE}.bak"
            if os.path.exists(bak):
                try:
                    with open(bak, "r", encoding="utf-8") as f:
                        return _normalize_schema(json.load(f))
                except (json.JSONDecodeError, OSError):
                    pass
            return deepcopy(DEFAULT_DATA)


def save_data(data: dict) -> None:
    clean = _normalize_schema(data)
    parent = os.path.dirname(os.path.abspath(DATA_FILE))
    os.makedirs(parent, exist_ok=True)
    with _DATA_LOCK:
        if os.path.exists(DATA_FILE):
            try:
                with open(DATA_FILE, "rb") as src, open(f"{DATA_FILE}.bak", "wb") as dst:
                    dst.write(src.read())
            except OSError:
                pass
        fd, tmp_path = tempfile.mkstemp(prefix=".pb_", suffix=".tmp", dir=parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(clean, f, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_path, DATA_FILE)
        except Exception:
            if os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass
            raise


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
            )
        )
    ]
    for k in keys_to_remove:
        st.session_state.pop(k, None)


def get_weekly_badges(data: dict, player: str) -> str:
    """Return weekly champion emojis earned by `player` since most recent Monday."""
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


def handle_auth(data: dict) -> str | None:
    qp = st.query_params
    url_player = qp.get("player", "").strip()
    url_pin = qp.get("pin", "").strip()
    url_game = qp.get("game", "").strip()

    if "current_player" in st.session_state:
        player = st.session_state["current_player"]
        if player in data["players"]:
            return player

    if url_player and url_pin:
        matched_name = next(
            (name for name in data["players"] if name.lower() == url_player.lower()),
            None,
        )
        if matched_name and data["players"][matched_name]["pin"] == url_pin:
            st.session_state["current_player"] = matched_name
            if url_game in {p["id"] for p in PUZZLES}:
                st.session_state["active_game"] = url_game
            st.query_params["player"] = matched_name
            st.query_params["pin"] = url_pin
            return matched_name

    st.subheader("🔐 Puzzle Box")
    st.caption("Sign in once, then tap **Add to Home Screen** on your phone to stay logged in automatically.")

    existing_players = sorted(data["players"].keys())
    tab_login, tab_new = st.tabs(["Existing Player", "New Player"])

    with tab_login:
        if not existing_players:
            st.info("No players yet — create the first profile in the **New Player** tab!")
        else:
            default_idx = 0
            if url_player:
                for i, name in enumerate(existing_players):
                    if name.lower() == url_player.lower():
                        default_idx = i
                        break
            selected_name = st.selectbox("Who's playing?", existing_players, index=default_idx)
            pin_input = st.text_input("4-Digit PIN", type="password", max_chars=4, key="login_pin")
            if st.button("Unlock", use_container_width=True, type="primary"):
                if data["players"][selected_name]["pin"] == pin_input.strip():
                    clear_game_cache()
                    st.session_state["current_player"] = selected_name
                    st.query_params["player"] = selected_name
                    st.query_params["pin"] = pin_input.strip()
                    st.rerun()
                else:
                    st.error("Incorrect PIN.")

    with tab_new:
        new_name = st.text_input("First Name (e.g., James, Jennifer)").strip()
        new_pin = st.text_input("Choose a 4-Digit PIN", type="password", max_chars=4, key="new_pin").strip()
        if st.button("Create Profile & Start", use_container_width=True, type="primary"):
            if not new_name:
                st.error("Please enter your name.")
            elif not (new_pin.isdigit() and len(new_pin) == 4):
                st.error("PIN must be exactly 4 digits.")
            elif any(n.lower() == new_name.lower() for n in data["players"]):
                st.error("That name already exists. Use the Existing Player tab.")
            else:
                latest_data = load_data()
                if any(n.lower() == new_name.lower() for n in latest_data["players"]):
                    st.error("That name already exists. Use the Existing Player tab.")
                else:
                    latest_data["players"][new_name] = {"pin": new_pin, "created": str(date.today())}
                    save_data(latest_data)
                    data.clear()
                    data.update(latest_data)
                    clear_game_cache()
                    st.session_state["current_player"] = new_name
                    st.query_params["player"] = new_name
                    st.query_params["pin"] = new_pin
                    st.rerun()

    return None


def render_game_list(player: str) -> None:
    st.markdown("**🎮 Game List**")
    st.caption("Pick a puzzle to play")

    for i in range(0, len(PUZZLES), 2):
        left_col, right_col = st.columns(2)
        for col, item in zip((left_col, right_col), PUZZLES[i : i + 2]):
            if item["ready"]:
                if col.button(
                    f"{item['title']}\n{item['subtitle']}",
                    key=f"open_{item['id']}",
                    use_container_width=True,
                ):
                    clear_game_cache(player)
                    st.session_state["active_game"] = item["id"]
                    st.query_params["game"] = item["id"]
                    st.rerun()
            else:
                col.button(
                    f"{item['title']}\n{item['subtitle']}",
                    key=f"locked_{item['id']}",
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

    h_left, h_right = st.columns(2)
    h_left.markdown(f"**Puzzle Box** · 🧩 {player}{badge_suffix}")
    if h_right.button("Switch", key="hub_switch_player_btn", use_container_width=True):
        clear_game_cache()
        st.session_state.pop("current_player", None)
        st.session_state["active_game"] = None
        st.query_params.clear()
        st.rerun()

    if active_game is None:
        render_game_list(player)
        return

    game_labels = {
        "mastermind": "**🧠 Mastermind**",
        "lights_out": "**💡 Lights Out**",
        "othello": "**⚫ Othello**",
        "connect4": "**🔴 Connect Four**",
        "mahjong": "**🀄 Mahjong**",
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


if __name__ == "__main__":
    main()
