import json
import os
import random
import uuid
from datetime import date
import streamlit as st

try:
    from storage import load_data, save_data
except ImportError:
    DATA_FILE = "mastermind_data.json"

    def load_data() -> dict:
        default = {
            "players": {},
            "challenges": [],
            "othello_matches": [],
            "connect4_matches": [],
            "mahjong_challenges": [],
            "results": [],
        }
        if not os.path.exists(DATA_FILE):
            return default
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                return default
            for key, val in default.items():
                data.setdefault(key, json.loads(json.dumps(val)))
            return data
        except (json.JSONDecodeError, OSError):
            return default

    def save_data(data: dict) -> None:
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

COLORS = {
    "Red": "🔴",
    "Blue": "🔵",
    "Green": "🟢",
    "Yellow": "🟡",
    "Purple": "🟣",
    "Orange": "🟠",
}
COLOR_NAMES = list(COLORS.keys())
CODE_LENGTH = 4
MAX_GUESSES = 10

MODE_RACE = "race"
MODE_CODE_MAKER = "code_maker"


def _mode_badge(challenge_type: str) -> str:
    if challenge_type == MODE_CODE_MAKER:
        return "🕵️ Code Maker"
    return "🏁 Race"


def _mode_description(challenge_type: str, creator: str, is_creator: bool) -> str:
    if challenge_type == MODE_CODE_MAKER:
        if is_creator:
            return "🕵️ **Code Maker Mode** — You picked a custom 4-color code for your opponent to crack."
        return f"🕵️ **Code Maker Mode** — **{creator}** set a custom 4-color code for you to crack."
    return "🏁 **Race Mode** — Both players crack the same random code. Fewest guesses wins."


def evaluate_guess(secret: list[str], guess: list[str]) -> tuple[int, int]:
    black = sum(s == g for s, g in zip(secret, guess))
    secret_rem = [s for s, g in zip(secret, guess) if s != g]
    guess_rem = [g for s, g in zip(secret, guess) if s != g]

    white = 0
    for g in guess_rem:
        if g in secret_rem:
            white += 1
            secret_rem.remove(g)
    return black, white


def format_pegs(code: list[str]) -> str:
    return "".join(COLORS[c] for c in code)


def format_slots(draft: list[str]) -> str:
    slots = [COLORS[draft[i]] if i < len(draft) else "⬜" for i in range(CODE_LENGTH)]
    return " ".join(slots)


def format_feedback_html(black: int, white: int) -> str:
    pegs = ("⚫" * black) + ("⚪" * white)
    if not pegs:
        return "<i>No pegs</i>"
    return f"<b>{pegs}</b>"


def handle_auth(data: dict) -> str | None:
    qp = st.query_params
    url_player = qp.get("player", "").strip()
    url_pin = qp.get("pin", "").strip()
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
            st.query_params["player"] = matched_name
            st.query_params["pin"] = url_pin
            return matched_name

    st.subheader("🔐 Family Sign-In")
    st.caption("Sign in once, then tap **Add to Home Screen** on your phone to stay logged in automatically.")

    existing_players = sorted(players.keys())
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
                if players[selected_name].get("pin") == pin_input.strip():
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
            elif any(n.lower() == new_name.lower() for n in players):
                st.error("That name already exists. Use the Existing Player tab.")
            else:
                latest_data = load_data()
                latest_data.setdefault("players", {})[new_name] = {
                    "pin": new_pin,
                    "created": str(date.today()),
                }
                save_data(latest_data)
                st.session_state["current_player"] = new_name
                st.query_params["player"] = new_name
                st.query_params["pin"] = new_pin
                st.rerun()

    return None


def render_tap_picker(draft_key: str, submit_label: str) -> list[str] | None:
    """Compact 2-column tap-to-fill 4-color picker for mobile screens."""
    draft = st.session_state.setdefault(draft_key, [])

    st.markdown(f"**Code:** {format_slots(draft)} &nbsp; `({len(draft)}/{CODE_LENGTH})`")

    for row_start in range(0, len(COLOR_NAMES), 2):
        c_left, c_right = st.columns(2)
        for col, cname in zip((c_left, c_right), COLOR_NAMES[row_start : row_start + 2]):
            if col.button(
                f"{COLORS[cname]} {cname}",
                key=f"{draft_key}_pick_{cname}",
                use_container_width=True,
            ):
                if len(draft) < CODE_LENGTH:
                    draft.append(cname)
                    st.session_state[draft_key] = draft
                    st.rerun()

    b_left, b_right = st.columns(2)
    if b_left.button("⌫ Back", key=f"{draft_key}_back", use_container_width=True):
        if draft:
            draft.pop()
            st.session_state[draft_key] = draft
            st.rerun()

    if b_right.button("Clear", key=f"{draft_key}_clear", use_container_width=True):
        st.session_state[draft_key] = []
        st.rerun()

    ready = len(draft) == CODE_LENGTH
    if st.button(
        submit_label,
        key=f"{draft_key}_submit",
        type="primary",
        use_container_width=True,
        disabled=not ready,
    ):
        submitted = list(draft)
        st.session_state[draft_key] = []
        return submitted

    return None


def render_history(guesses: list[list[str]], secret: list[str], status: str) -> None:
    if status == "won":
        st.success(f"🎉 Cracked in **{len(guesses)}**! Secret: {format_pegs(secret)}")
    elif status == "lost":
        st.error(f"Out of guesses! Secret: {format_pegs(secret)}")
    elif guesses:
        last_g = guesses[-1]
        b_last, w_last = evaluate_guess(secret, last_g)
        st.caption(
            f"Last guess `#{len(guesses)}`: {format_pegs(last_g)} → {format_feedback_html(b_last, w_last)}"
        )

    with st.expander(f"📜 Guesses ({len(guesses)}/{MAX_GUESSES})", expanded=True):
        if not guesses:
            st.caption("Tap 4 colors above and submit.")
            return

        for idx, g in reversed(list(enumerate(guesses, start=1))):
            black, white = evaluate_guess(secret, g)
            st.markdown(
                f"<div class='mm-guess-row'><code>#{idx}</code> {format_pegs(g)} → {format_feedback_html(black, white)}</div>",
                unsafe_allow_html=True,
            )


def render_solo_mode(player: str, data: dict) -> None:
    state_key = f"solo_game_{player}"
    draft_key = f"solo_draft_{player}"
    if state_key not in st.session_state:
        st.session_state[state_key] = {
            "secret": [random.choice(COLOR_NAMES) for _ in range(CODE_LENGTH)],
            "guesses": [],
            "status": "playing",
            "saved": False,
        }

    game = st.session_state[state_key]

    h_left, h_right = st.columns(2)
    h_left.markdown("**🧩 Solo Codebreaker**")
    if h_right.button("🔄 New Code", key=f"mm_new_solo_{player}", use_container_width=True):
        st.session_state[state_key] = {
            "secret": [random.choice(COLOR_NAMES) for _ in range(CODE_LENGTH)],
            "guesses": [],
            "status": "playing",
            "saved": False,
        }
        st.session_state[draft_key] = []
        st.rerun()

    st.caption("Duplicates OK · ⚫ Exact color & spot · ⚪ Right color, wrong spot")

    if game["status"] == "playing":
        guess = render_tap_picker(draft_key, "Submit Guess")
        if guess is not None:
            game["guesses"].append(guess)
            black, _ = evaluate_guess(game["secret"], guess)
            if black == CODE_LENGTH:
                game["status"] = "won"
            elif len(game["guesses"]) >= MAX_GUESSES:
                game["status"] = "lost"

            if game["status"] in ("won", "lost") and not game["saved"]:
                latest_data = load_data()
                latest_data.setdefault("results", []).append(
                    {
                        "game": "mastermind",
                        "mode": "solo",
                        "player": player,
                        "opponent": None,
                        "won": game["status"] == "won",
                        "guesses": len(game["guesses"]),
                        "codemaker_points": 0,
                        "date": str(date.today()),
                    }
                )
                save_data(latest_data)
                game["saved"] = True
            st.rerun()

    render_history(game["guesses"], game["secret"], game["status"])


def render_match_mode(player: str, data: dict) -> None:
    top_l, top_r = st.columns([3, 1])
    top_l.markdown("**⚔️ 2-Player Challenges**")
    if top_r.button("🔄 Refresh", key=f"mm_refresh_{player}", use_container_width=True):
        st.rerun()

    challenges = data.setdefault("challenges", [])
    incoming = [
        c for c in challenges
        if c["target"] == player and c["status"] == "playing"
    ]

    if incoming:
        st.markdown("**📬 Waiting for You**")
        challenge_labels = {
            c["id"]: (
                f"From {c['creator']} · {_mode_badge(c.get('challenge_type', MODE_RACE))} "
                f"({len(c['guesses'])}/{MAX_GUESSES})"
            )
            for c in incoming
        }
        ids = list(challenge_labels.keys())
        sel_key = f"mm_incoming_sel_{player}"
        if st.session_state.get(sel_key) not in ids:
            st.session_state[sel_key] = ids[0]
        selected_id = st.selectbox(
            "Active challenge:",
            ids,
            format_func=lambda cid: challenge_labels[cid],
            key=sel_key,
        )
        active = next(c for c in challenges if c["id"] == selected_id)
        ctype = active.get("challenge_type", MODE_RACE)

        st.info(_mode_description(ctype, active["creator"], is_creator=False))
        st.caption(f"Mode: **{_mode_badge(ctype)}** · Code by **{active['creator']}** · Saves after each guess")

        if active["status"] == "playing":
            guess = render_tap_picker(f"match_draft_{active['id']}", "Submit Guess")
            if guess is not None:
                latest_data = load_data()
                latest_active = next(
                    (c for c in latest_data.get("challenges", []) if c["id"] == active["id"]),
                    None,
                )
                if latest_active is None or latest_active["status"] != "playing":
                    st.warning("Challenge state updated — refreshing!")
                    st.rerun()

                latest_active["guesses"].append(guess)
                black, _ = evaluate_guess(latest_active["secret"], guess)
                guesses_used = len(latest_active["guesses"])

                if black == CODE_LENGTH:
                    latest_active["status"] = "won"
                elif guesses_used >= MAX_GUESSES:
                    latest_active["status"] = "lost"

                if latest_active["status"] in ("won", "lost") and not latest_active.get("results_saved"):
                    breaker_won = latest_active["status"] == "won"
                    codemaker_pts = guesses_used if breaker_won else (MAX_GUESSES + 1)
                    latest_data.setdefault("results", []).append(
                        {
                            "game": "mastermind",
                            "mode": "match",
                            "challenge_type": latest_active.get("challenge_type", MODE_RACE),
                            "player": player,
                            "opponent": latest_active["creator"],
                            "role": "codebreaker",
                            "won": breaker_won,
                            "guesses": guesses_used,
                            "codemaker_points": 0,
                            "date": str(date.today()),
                        }
                    )
                    latest_data.setdefault("results", []).append(
                        {
                            "game": "mastermind",
                            "mode": "match",
                            "challenge_type": latest_active.get("challenge_type", MODE_RACE),
                            "player": latest_active["creator"],
                            "opponent": player,
                            "role": "codemaker",
                            "won": not breaker_won,
                            "guesses": guesses_used,
                            "codemaker_points": codemaker_pts,
                            "date": str(date.today()),
                        }
                    )
                    latest_active["results_saved"] = True

                save_data(latest_data)
                st.rerun()

        render_history(active["guesses"], active["secret"], active["status"])
    else:
        st.caption("No incoming challenges right now.")

    st.divider()

    st.markdown("**🎯 Send a Challenge**")
    other_players = sorted([p for p in data["players"] if p != player])
    if not other_players:
        st.info("Once another player joins, you can send them challenges here.")
    else:
        target = st.selectbox("Challenge who?", other_players, key=f"mm_target_{player}")
        challenge_type = st.radio(
            "Challenge Mode",
            options=[MODE_RACE, MODE_CODE_MAKER],
            format_func=lambda m: (
                "🏁 Race (Shared Random Code)" if m == MODE_RACE else "🕵️ Code Maker (Set Your Own Code)"
            ),
            horizontal=True,
            key=f"mm_mode_radio_{player}",
        )

        if challenge_type == MODE_RACE:
            st.caption("🏁 **Race Mode:** Both players crack the same random code. Fewest guesses wins.")
            if st.button(
                f"Send Race Challenge to {target}",
                key=f"mm_send_race_{player}",
                type="primary",
                use_container_width=True,
            ):
                secret_code = [random.choice(COLOR_NAMES) for _ in range(CODE_LENGTH)]
                latest_data = load_data()
                latest_data.setdefault("challenges", []).append(
                    {
                        "id": str(uuid.uuid4())[:8],
                        "creator": player,
                        "target": target,
                        "challenge_type": MODE_RACE,
                        "mode_label": _mode_badge(MODE_RACE),
                        "secret": secret_code,
                        "guesses": [],
                        "status": "playing",
                        "results_saved": False,
                        "created": str(date.today()),
                    }
                )
                save_data(latest_data)
                st.success(f"Sent **🏁 Race** challenge to **{target}**!")
                st.rerun()
        else:
            st.caption("🕵️ **Code Maker Mode:** Tap 4 colors to hide for your opponent. Hidden until they finish.")
            secret_pick = render_tap_picker(
                f"create_challenge_draft_{player}",
                f"Send Secret Code to {target}",
            )
            if secret_pick is not None:
                latest_data = load_data()
                latest_data.setdefault("challenges", []).append(
                    {
                        "id": str(uuid.uuid4())[:8],
                        "creator": player,
                        "target": target,
                        "challenge_type": MODE_CODE_MAKER,
                        "mode_label": _mode_badge(MODE_CODE_MAKER),
                        "secret": secret_pick,
                        "guesses": [],
                        "status": "playing",
                        "results_saved": False,
                        "created": str(date.today()),
                    }
                )
                save_data(latest_data)
                st.success(f"Sent **🕵️ Code Maker** challenge to **{target}**!")
                st.rerun()

    outgoing = [
        c for c in challenges
        if c["creator"] == player and c["status"] == "playing"
    ]
    if outgoing:
        st.markdown("**⏳ Waiting on Others**")
        for c in outgoing:
            badge = _mode_badge(c.get("challenge_type", MODE_RACE))
            st.caption(f"• **{c['target']}** · {badge} — {len(c['guesses'])}/{MAX_GUESSES} used")

    recent_done = [
        c for c in reversed(challenges)
        if c["status"] in ("won", "lost") and player in (c["creator"], c["target"])
    ][:5]
    if recent_done:
        with st.expander("Recent Finished Challenges"):
            for c in recent_done:
                badge = _mode_badge(c.get("challenge_type", MODE_RACE))
                if c["target"] == player:
                    outcome = "🏆 Cracked" if c["status"] == "won" else "❌ Failed"
                    st.markdown(f"- {badge} from **{c['creator']}** — {outcome} ({len(c['guesses'])}/{MAX_GUESSES})")
                else:
                    outcome = f"Opponent cracked in {len(c['guesses'])}" if c["status"] == "won" else "Opponent failed"
                    st.markdown(f"- {badge} to **{c['target']}** — {outcome}")


def render_mastermind_leaderboard(player: str, data: dict) -> None:
    st.markdown("**🏆 Leaderboard**")
    mm_results = [r for r in data.get("results", []) if r.get("game") == "mastermind"]

    tab_solo, tab_match, tab_h2h = st.tabs(["Solo Best", "Match Standings", "Head-to-Head"])

    with tab_solo:
        solo_rows = [r for r in mm_results if r.get("mode") == "solo"]
        if not solo_rows:
            st.caption("No solo games finished yet.")
        else:
            stats = {}
            for r in solo_rows:
                p = r["player"]
                stats.setdefault(p, {"Wins": 0, "Games": 0, "Best Guesses": None})
                stats[p]["Games"] += 1
                if r["won"]:
                    stats[p]["Wins"] += 1
                    g = r["guesses"]
                    if stats[p]["Best Guesses"] is None or g < stats[p]["Best Guesses"]:
                        stats[p]["Best Guesses"] = g

            table = []
            for p, s in stats.items():
                win_pct = round((s["Wins"] / s["Games"]) * 100) if s["Games"] else 0
                table.append(
                    {
                        "Player": p,
                        "Best Guesses": s["Best Guesses"] if s["Best Guesses"] is not None else 99,
                        "Best Display": str(s["Best Guesses"]) if s["Best Guesses"] is not None else "—",
                        "Solo Wins": s["Wins"],
                        "Win %": f"{win_pct}%",
                    }
                )
            table.sort(key=lambda x: (x["Best Guesses"], -x["Solo Wins"]))
            clean_table = [
                {
                    "Player": row["Player"],
                    "Fewest Guesses": row["Best Display"],
                    "Solo Wins": row["Solo Wins"],
                    "Win %": row["Win %"],
                }
                for row in table
            ]
            st.dataframe(clean_table, use_container_width=True, hide_index=True)

    with tab_match:
        match_rows = [r for r in mm_results if r.get("mode") == "match"]
        if not match_rows:
            st.caption("No 2-player matches completed yet.")
        else:
            m_stats = {}
            for r in match_rows:
                p = r["player"]
                m_stats.setdefault(p, {"Wins": 0, "Losses": 0, "Codemaker Pts": 0})
                if r["won"]:
                    m_stats[p]["Wins"] += 1
                else:
                    m_stats[p]["Losses"] += 1
                m_stats[p]["Codemaker Pts"] += r.get("codemaker_points", 0)

            m_table = []
            for p, s in m_stats.items():
                total = s["Wins"] + s["Losses"]
                win_pct = round((s["Wins"] / total) * 100) if total else 0
                m_table.append(
                    {
                        "Player": p,
                        "Wins": s["Wins"],
                        "Losses": s["Losses"],
                        "Win %": f"{win_pct}%",
                        "Codemaker Pts": s["Codemaker Pts"],
                    }
                )
            m_table.sort(key=lambda x: (-x["Wins"], -x["Codemaker Pts"]))
            st.dataframe(m_table, use_container_width=True, hide_index=True)

    with tab_h2h:
        my_matches = [
            r for r in mm_results
            if r.get("mode") == "match" and r.get("player") == player and r.get("opponent")
        ]
        if not my_matches:
            st.caption(f"No head-to-head match history for {player} yet.")
        else:
            rivals = {}
            for r in my_matches:
                opp = r["opponent"]
                rivals.setdefault(opp, {"Wins": 0, "Losses": 0})
                if r["won"]:
                    rivals[opp]["Wins"] += 1
                else:
                    rivals[opp]["Losses"] += 1

            h2h_table = [
                {
                    "Matchup": f"{player} vs. {opp}",
                    "Wins": s["Wins"],
                    "Losses": s["Losses"],
                    "Record": f"{s['Wins']}W - {s['Losses']}L",
                }
                for opp, s in sorted(rivals.items())
            ]
            st.dataframe(h2h_table, use_container_width=True, hide_index=True)


def render_mastermind(player: str | None = None) -> None:
    data = load_data()
    standalone_login = False

    if player is None:
        st.markdown(
            """
            <style>
            .block-container { padding-top: 2.75rem; padding-bottom: 3.5rem; }
            div[data-testid="stVerticalBlock"] > div { gap: 0.35rem; }
            div[data-testid="stHorizontalBlock"] {
                flex-wrap: nowrap !important;
                gap: 0.4rem !important;
                align-items: center !important;
            }
            div[data-testid="stHorizontalBlock"] > div {
                flex: 1 1 0 !important;
                min-width: 0 !important;
            }
            div[data-testid="stHorizontalBlock"] button {
                padding: 0.35rem 0.4rem !important;
                font-size: 0.9rem !important;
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
        player = handle_auth(data)
        if player is None:
            return
        standalone_login = True

    incoming_count = sum(
        1 for c in data.get("challenges", [])
        if c["target"] == player and c["status"] == "playing"
    )
    badge = f" ({incoming_count})" if incoming_count else ""

    if standalone_login:
        h_left, h_right = st.columns(2)
        h_left.markdown(f"**🧠 {player}**")
        if h_right.button("Switch", key="switch_player_btn", use_container_width=True):
            st.session_state.pop("current_player", None)
            st.query_params.clear()
            st.rerun()

    tab_solo, tab_match, tab_lb = st.tabs(
        ["🎯 Solo", f"⚔️ Match{badge}", "🏆 Ranks"]
    )

    with tab_solo:
        render_solo_mode(player, data)

    with tab_match:
        render_match_mode(player, data)

    with tab_lb:
        render_mastermind_leaderboard(player, data)


if __name__ == "__main__":
    st.set_page_config(page_title="Mastermind | Puzzle Box", page_icon="🧠", layout="centered")
    render_mastermind()
