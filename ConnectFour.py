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


ROWS = 6
COLS = 7
EMPTY = 0
RED = 1
YELLOW = 2


def new_board() -> list[list[int]]:
    """Standard 6-row by 7-column empty Connect Four grid."""
    return [[EMPTY for _ in range(COLS)] for _ in range(ROWS)]


def get_valid_cols(board: list[list[int]]) -> list[int]:
    """Return column indices (0..6) whose top slot is still open."""
    return [c for c in range(COLS) if board[0][c] == EMPTY]


def get_drop_row(board: list[list[int]], col: int) -> int | None:
    """Return the lowest available row index in `col`, or None if full."""
    if not (0 <= col < COLS) or board[0][col] != EMPTY:
        return None
    for r in range(ROWS - 1, -1, -1):
        if board[r][col] == EMPTY:
            return r
    return None


def drop_disc(board: list[list[int]], col: int, color: int) -> tuple[list[list[int]], int | None]:
    """Drop `color` into `col`. Returns (updated_board, landed_row)."""
    row = get_drop_row(board, col)
    if row is None:
        return board, None
    next_board = [r[:] for r in board]
    next_board[row][col] = color
    return next_board, row


def check_winner(board: list[list[int]], color: int) -> bool:
    """Check horizontal, vertical, and both diagonal 4-in-a-row lines for `color`."""
    # Horizontal
    for r in range(ROWS):
        for c in range(COLS - 3):
            if all(board[r][c + i] == color for i in range(4)):
                return True

    # Vertical
    for r in range(ROWS - 3):
        for c in range(COLS):
            if all(board[r + i][c] == color for i in range(4)):
                return True

    # Diagonal down-right
    for r in range(ROWS - 3):
        for c in range(COLS - 3):
            if all(board[r + i][c + i] == color for i in range(4)):
                return True

    # Diagonal up-right
    for r in range(3, ROWS):
        for c in range(COLS - 3):
            if all(board[r - i][c + i] == color for i in range(4)):
                return True

    return False


def is_board_full(board: list[list[int]]) -> bool:
    return all(board[0][c] != EMPTY for c in range(COLS))


def _score_window(window: list[int], bot_color: int, opp_color: int) -> int:
    bot_cnt = window.count(bot_color)
    opp_cnt = window.count(opp_color)
    empty_cnt = window.count(EMPTY)

    if bot_cnt == 4:
        return 10000
    if bot_cnt == 3 and empty_cnt == 1:
        return 50
    if bot_cnt == 2 and empty_cnt == 2:
        return 8

    # Heavily penalize opponent threats so the bot blocks early
    if opp_cnt == 4:
        return -10000
    if opp_cnt == 3 and empty_cnt == 1:
        return -80
    if opp_cnt == 2 and empty_cnt == 2:
        return -10

    return 0


def _evaluate_board(board: list[list[int]], bot_color: int) -> int:
    opp_color = RED if bot_color == YELLOW else YELLOW
    score = 0

    # Slight center preference (balanced so it doesn't blindly stack col 4)
    center_col = [board[r][COLS // 2] for r in range(ROWS)]
    score += center_col.count(bot_color) * 3

    # Horizontal windows
    for r in range(ROWS):
        for c in range(COLS - 3):
            score += _score_window([board[r][c + i] for i in range(4)], bot_color, opp_color)

    # Vertical windows
    for r in range(ROWS - 3):
        for c in range(COLS):
            score += _score_window([board[r + i][c] for i in range(4)], bot_color, opp_color)

    # Diagonal down-right
    for r in range(ROWS - 3):
        for c in range(COLS - 3):
            score += _score_window([board[r + i][c + i] for i in range(4)], bot_color, opp_color)

    # Diagonal up-right
    for r in range(3, ROWS):
        for c in range(COLS - 3):
            score += _score_window([board[r - i][c + i] for i in range(4)], bot_color, opp_color)

    return score


def _minimax(
    board: list[list[int]],
    depth: int,
    alpha: float,
    beta: float,
    maximizing: bool,
    bot_color: int,
    opp_color: int,
) -> tuple[int | None, float]:
    valid = get_valid_cols(board)
    if check_winner(board, bot_color):
        return None, 100000 + depth
    if check_winner(board, opp_color):
        return None, -100000 - depth
    if depth == 0 or not valid:
        return None, _evaluate_board(board, bot_color)

    # Search center columns first for faster alpha-beta pruning
    valid.sort(key=lambda c: abs(c - COLS // 2))

    if maximizing:
        best_val = float("-inf")
        best_cols = [valid[0]]
        for col in valid:
            next_b, _ = drop_disc(board, col, bot_color)
            _, val = _minimax(next_b, depth - 1, alpha, beta, False, bot_color, opp_color)
            if val > best_val:
                best_val = val
                best_cols = [col]
            elif val == best_val:
                best_cols.append(col)
            alpha = max(alpha, best_val)
            if alpha >= beta:
                break
        return random.choice(best_cols), best_val
    else:
        best_val = float("inf")
        best_cols = [valid[0]]
        for col in valid:
            next_b, _ = drop_disc(board, col, opp_color)
            _, val = _minimax(next_b, depth - 1, alpha, beta, True, bot_color, opp_color)
            if val < best_val:
                best_val = val
                best_cols = [col]
            elif val == best_val:
                best_cols.append(col)
            beta = min(beta, best_val)
            if alpha >= beta:
                break
        return random.choice(best_cols), best_val


def choose_bot_col(board: list[list[int]], bot_color: int) -> int | None:
    valid = get_valid_cols(board)
    if not valid:
        return None
    opp_color = RED if bot_color == YELLOW else YELLOW

    # 1. Immediate win
    for col in valid:
        test_b, _ = drop_disc(board, col, bot_color)
        if check_winner(test_b, bot_color):
            return col

    # 2. Immediate block
    for col in valid:
        test_b, _ = drop_disc(board, col, opp_color)
        if check_winner(test_b, opp_color):
            return col

    # 3. 4-ply Minimax lookahead
    col, _ = _minimax(board, 4, float("-inf"), float("inf"), True, bot_color, opp_color)
    return col if col is not None else random.choice(valid)


def _new_solo_state(mode: str = "bot") -> dict:
    starter = random.choice([RED, YELLOW])
    board = new_board()
    moves = 0

    if mode == "bot" and starter == YELLOW:
        bot_col = choose_bot_col(board, YELLOW)
        if bot_col is not None:
            board, _ = drop_disc(board, bot_col, YELLOW)
            moves = 1

    return {
        "mode": mode,       # "bot" or "pass_play"
        "starter": starter, # RED or YELLOW
        "turn": YELLOW if (mode == "pass_play" and starter == YELLOW) else RED,
        "board": board,
        "status": "playing",
        "winner": None,
        "moves": moves,
        "saved": False,
    }


def _render_board_and_controls(
    board: list[list[int]],
    can_play: bool,
    key_prefix: str,
) -> int | None:
    """Render column drop buttons on top + aligned 6x7 CSS-grid board below."""
    chosen_col: int | None = None
    valid = set(get_valid_cols(board)) if can_play else set()

    drop_cols = st.columns(COLS)
    for c in range(COLS):
        is_open = c in valid
        label = f"⬇️{c + 1}" if is_open else "⬛"
        if drop_cols[c].button(
            label,
            key=f"{key_prefix}_drop_{c}",
            use_container_width=True,
            disabled=not is_open,
        ):
            chosen_col = c

    cells_html = []
    for r in range(ROWS):
        for c in range(COLS):
            val = board[r][c]
            if val == RED:
                disc = "🔴"
            elif val == YELLOW:
                disc = "🟡"
            else:
                disc = "⚫"
            cells_html.append(
                f"<div style='display:flex; align-items:center; justify-content:center; "
                f"font-size:1.35rem; line-height:1; aspect-ratio:1/1;'>{disc}</div>"
            )

    st.markdown(
        "<div style='display:grid; grid-template-columns:repeat(7, 1fr); gap:0.2rem; "
        "background:#1e3a8a; border-radius:10px; padding:0.45rem; margin-top:0.25rem;'>"
        + "".join(cells_html)
        + "</div>",
        unsafe_allow_html=True,
    )
    return chosen_col


def render_solo_connect4(player: str, data: dict) -> None:
    state_key = f"c4_solo_{player}"
    mode_key = f"c4_solo_mode_{player}"
    selected_mode = st.session_state.get(mode_key, "bot")

    mode_choice = st.radio(
        "Solo mode",
        options=["bot", "pass_play"],
        format_func=lambda m: "🤖 vs Bot" if m == "bot" else "👥 2P Pass & Play",
        index=0 if selected_mode == "bot" else 1,
        horizontal=True,
        key=f"c4_mode_radio_{player}",
        label_visibility="collapsed",
    )
    if mode_choice != selected_mode:
        st.session_state[mode_key] = mode_choice
        st.session_state[state_key] = _new_solo_state(mode_choice)
        st.rerun()

    if state_key not in st.session_state:
        st.session_state[state_key] = _new_solo_state(mode_choice)

    game = st.session_state[state_key]
    board = game["board"]

    c1, c2, c3 = st.columns(3)
    if game["mode"] == "bot":
        c1.markdown("**🔴 You**")
        c2.markdown("**🟡 Bot**")
    else:
        c1.markdown("**🔴 P1**")
        c2.markdown("**🟡 P2**")

    if c3.button("🔄 New", key=f"c4_solo_new_{player}", use_container_width=True):
        st.session_state[state_key] = _new_solo_state(game["mode"])
        st.rerun()

    starter_label = "🔴" if game["starter"] == RED else "🟡"
    if game["status"] == "finished":
        if game["winner"] == RED:
            msg = "🎉 Four in a row! You won" if game["mode"] == "bot" else "🎉 🔴 P1 connected four!"
            st.success(f"{msg} in **{game['moves']}** drops! (Starter: {starter_label})")
        elif game["winner"] == YELLOW:
            if game["mode"] == "bot":
                st.error(f"Bot connected four! (Starter: {starter_label})")
            else:
                st.success(f"🎉 🟡 P2 connected four in **{game['moves']}** drops! (Starter: {starter_label})")
        else:
            st.info(f"Board full — draw game! (Starter: {starter_label})")
    else:
        turn_disc = "🔴" if game["turn"] == RED else "🟡"
        if game["mode"] == "bot":
            st.caption(f"Starter: {starter_label} · Your turn ({turn_disc}) — tap `⬇️1`–`⬇️7`.")
        else:
            who = "P1" if game["turn"] == RED else "P2"
            st.caption(f"Starter: {starter_label} · **{who} ({turn_disc})** to drop.")

    col_pick = _render_board_and_controls(
        board=board,
        can_play=(game["status"] == "playing"),
        key_prefix=f"c4_solo_{player}",
    )

    if col_pick is not None and game["status"] == "playing":
        active_color = game["turn"]
        board, row = drop_disc(board, col_pick, active_color)
        if row is not None:
            game["moves"] += 1
            if check_winner(board, active_color):
                game["status"] = "finished"
                game["winner"] = active_color
            elif is_board_full(board):
                game["status"] = "finished"
                game["winner"] = None
            elif game["mode"] == "pass_play":
                game["turn"] = YELLOW if active_color == RED else RED
            else:
                bot_col = choose_bot_col(board, YELLOW)
                if bot_col is not None:
                    board, _ = drop_disc(board, bot_col, YELLOW)
                    game["moves"] += 1
                    if check_winner(board, YELLOW):
                        game["status"] = "finished"
                        game["winner"] = YELLOW
                    elif is_board_full(board):
                        game["status"] = "finished"
                        game["winner"] = None
                    else:
                        game["turn"] = RED

            game["board"] = board

            if game["status"] == "finished" and not game["saved"]:
                latest_data = load_data()
                latest_data.setdefault("results", []).append(
                    {
                        "game": "connect4",
                        "mode": "solo" if game["mode"] == "bot" else "pass_play",
                        "player": player,
                        "opponent": "Bot" if game["mode"] == "bot" else "Local 2P",
                        "won": game["winner"] == RED,
                        "moves": game["moves"],
                        "date": str(date.today()),
                    }
                )
                save_data(latest_data)
                game["saved"] = True

            st.rerun()


def render_match_connect4(player: str, data: dict) -> None:
    matches = data.setdefault("connect4_matches", [])
    my_active = [
        m for m in matches
        if m["status"] == "playing" and player in (m["red"], m["yellow"])
    ]

    r_l, r_r = st.columns([3, 1])
    r_l.markdown("**⚔️ Active 2-Player Matches**")
    if r_r.button("🔄 Refresh", key=f"c4_match_refresh_{player}", use_container_width=True):
        st.rerun()

    if my_active:
        # Group active matches by opponent, ordered by match id so numbers stay stable
        opp_groups: dict[str, list[dict]] = {}
        for m in sorted(my_active, key=lambda x: str(x["id"])):
            opp = m["yellow"] if m["red"] == player else m["red"]
            opp_groups.setdefault(opp, []).append(m)

        match_nums: dict[str, int] = {}
        opp_totals: dict[str, int] = {}
        for opp, group in opp_groups.items():
            opp_totals[opp] = len(group)
            for idx, m in enumerate(group, start=1):
                match_nums[str(m["id"])] = idx

        def _short_name(m: dict) -> str:
            opp = m["yellow"] if m["red"] == player else m["red"]
            num = f" #{match_nums[str(m['id'])]}" if opp_totals[opp] > 1 else ""
            return f"vs {opp}{num}"

        def _label(m: dict) -> str:
            opp = m["yellow"] if m["red"] == player else m["red"]
            my_disc = "🔴" if m["red"] == player else "🟡"
            turn_tag = "YOUR TURN" if m["turn"] == player else f"Waiting on {opp}"
            return f"{_short_name(m)} ({my_disc}) · {turn_tag}"

        wanted_id = st.session_state.pop("c4_active_match_id", None)
        if wanted_id and any(str(m["id"]) == str(wanted_id) for m in my_active):
            st.session_state[f"c4_match_sel_{player}"] = wanted_id

        ordered_active = sorted(
            my_active,
            key=lambda m: (
                (m["yellow"] if m["red"] == player else m["red"]).lower(),
                match_nums[str(m["id"])],
            ),
        )

        selected_id = st.selectbox(
            "Active match:",
            [m["id"] for m in ordered_active],
            format_func=lambda mid: _label(next(m for m in ordered_active if m["id"] == mid)),
            key=f"c4_match_sel_{player}",
            label_visibility="collapsed",
        )
        match = next(m for m in ordered_active if m["id"] == selected_id)
        board = match["board"]
        my_color = RED if match["red"] == player else YELLOW
        is_my_turn = match["turn"] == player

        c1, c2 = st.columns(2)
        c1.markdown(f"**🔴 {match['red']}** {'←' if match['turn'] == match['red'] else ''}")
        c2.markdown(f"**🟡 {match['yellow']}** {'←' if match['turn'] == match['yellow'] else ''}")

        if is_my_turn:
            st.caption(
                f"Your turn ({'🔴' if my_color == RED else '🟡'}) — tap `⬇️1`–`⬇️7` to drop. Saves immediately."
            )
        else:
            st.info(f"⏳ Waiting on **{match['turn']}** to drop. Tap **🔄 Refresh** to check for their move.")
            next_waiting = next(
                (m for m in ordered_active if m["id"] != match["id"] and m["turn"] == player),
                None,
            )
            if next_waiting:
                if st.button(
                    f"➡️ Next waiting match ({_short_name(next_waiting)})",
                    key=f"c4_next_wait_{player}_{match['id']}",
                    type="primary",
                    use_container_width=True,
                ):
                    st.session_state["c4_active_match_id"] = next_waiting["id"]
                    st.rerun()
            else:
                st.caption("✅ All caught up! No other Connect Four turns waiting.")

        col_pick = _render_board_and_controls(
            board=board,
            can_play=is_my_turn,
            key_prefix=f"c4_m_{match['id']}_{player}",
        )

        if col_pick is not None and is_my_turn:
            # Reload latest state before writing to avoid overwriting an opponent move
            latest_data = load_data()
            latest_match = next(
                (m for m in latest_data.get("connect4_matches", []) if m["id"] == match["id"]),
                None,
            )
            if latest_match is None or latest_match["status"] != "playing" or latest_match["turn"] != player:
                st.warning("Match state just updated — refreshing!")
                st.rerun()

            latest_board, row = drop_disc(latest_match["board"], col_pick, my_color)
            if row is not None:
                latest_match["board"] = latest_board
                latest_match["moves"] = latest_match.get("moves", 0) + 1
                opp_player = latest_match["yellow"] if my_color == RED else latest_match["red"]

                if check_winner(latest_board, my_color):
                    latest_match["status"] = "finished"
                    latest_match["winner"] = player
                    latest_data["results"].append(
                        {
                            "game": "connect4",
                            "mode": "match",
                            "player": player,
                            "opponent": opp_player,
                            "won": True,
                            "moves": latest_match["moves"],
                            "date": str(date.today()),
                        }
                    )
                    latest_data["results"].append(
                        {
                            "game": "connect4",
                            "mode": "match",
                            "player": opp_player,
                            "opponent": player,
                            "won": False,
                            "moves": latest_match["moves"],
                            "date": str(date.today()),
                        }
                    )
                elif is_board_full(latest_board):
                    latest_match["status"] = "finished"
                    latest_match["winner"] = None
                    for p_name, o_name in (
                        (latest_match["red"], latest_match["yellow"]),
                        (latest_match["yellow"], latest_match["red"]),
                    ):
                        latest_data["results"].append(
                            {
                                "game": "connect4",
                                "mode": "match",
                                "player": p_name,
                                "opponent": o_name,
                                "won": False,
                                "moves": latest_match["moves"],
                                "date": str(date.today()),
                            }
                        )
                else:
                    latest_match["turn"] = opp_player

                save_data(latest_data)
                st.rerun()
    else:
        st.caption("No active 2-player Connect Four matches right now.")

    recent_done = [
        m for m in reversed(matches)
        if m["status"] == "finished" and player in (m["red"], m["yellow"])
    ][:5]
    if recent_done:
        with st.expander("Recent Finished Matches"):
            for m in recent_done:
                opp = m["yellow"] if m["red"] == player else m["red"]
                if m["winner"] == player:
                    outcome = "🏆 Won"
                elif m["winner"] is None:
                    outcome = "🤝 Draw"
                else:
                    outcome = f"Lost to {m['winner']}"
                st.markdown(f"- vs **{opp}** — {outcome} ({m.get('moves', 0)} drops · {m.get('created', '')})")

    st.divider()
    st.markdown("**➕ Start New 2-Player Match**")
    other_players = sorted([p for p in data["players"] if p != player])
    if not other_players:
        st.info("Once another player joins, you can start a match here.")
    else:
        opp = st.selectbox("Play against:", other_players, key=f"c4_new_opp_{player}")
        if st.button(
            f"Start Match vs {opp} (Random Starter)",
            key=f"c4_start_{player}",
            type="primary",
            use_container_width=True,
        ):
            latest_data = load_data()
            latest_matches = latest_data.setdefault("connect4_matches", [])
            first_player = random.choice([player, opp])
            second_player = opp if first_player == player else player
            new_id = str(uuid.uuid4())[:8]
            latest_matches.append(
                {
                    "id": new_id,
                    "red": first_player,
                    "yellow": second_player,
                    "turn": first_player,
                    "board": new_board(),
                    "moves": 0,
                    "status": "playing",
                    "winner": None,
                    "created": str(date.today()),
                }
            )
            save_data(latest_data)
            st.session_state["c4_active_match_id"] = new_id
            who_tag = "You go first (🔴)" if first_player == player else f"{opp} goes first (🔴)"
            st.success(f"Match started against **{opp}**! {who_tag}.")
            st.rerun()


def render_connect4_leaderboard(player: str, data: dict) -> None:
    st.markdown("**🏆 Connect Four Leaderboard**")
    c4_rows = [r for r in data["results"] if r.get("game") == "connect4"]
    if not c4_rows:
        st.caption("No completed Connect Four games yet.")
        return

    stats: dict[str, dict] = {}
    for r in c4_rows:
        p = r["player"]
        stats.setdefault(p, {"Wins": 0, "Games": 0, "Match Wins": 0})
        stats[p]["Games"] += 1
        if r.get("won"):
            stats[p]["Wins"] += 1
            if r.get("mode") == "match":
                stats[p]["Match Wins"] += 1

    table = []
    for p, s in stats.items():
        win_pct = round((s["Wins"] / s["Games"]) * 100) if s["Games"] else 0
        table.append(
            {
                "Player": p,
                "Total Wins": s["Wins"],
                "2P Wins": s["Match Wins"],
                "Games": s["Games"],
                "Win %": f"{win_pct}%",
            }
        )
    table.sort(key=lambda x: (-x["Total Wins"], -x["2P Wins"]))
    st.dataframe(table, use_container_width=True, hide_index=True)


def render_connect4(player: str | None = None) -> None:
    data = load_data()
    if player is None:
        player = "Guest"

    my_turn_count = sum(
        1 for m in data.get("connect4_matches", [])
        if m["status"] == "playing" and m["turn"] == player
    )
    badge = f" ({my_turn_count})" if my_turn_count else ""

    if "c4_view" not in st.session_state:
        st.session_state["c4_view"] = "Match" if my_turn_count > 0 else "Solo"

    options = ["Solo", "Match", "Ranks"]
    current_view = st.session_state["c4_view"]
    if current_view not in options:
        current_view = "Solo"

    labels = {
        "Solo": "🎯 Solo",
        "Match": f"⚔️ Match{badge}",
        "Ranks": "🏆 Ranks",
    }

    selected = st.radio(
        "Connect Four View",
        options=options,
        index=options.index(current_view),
        format_func=lambda k: labels[k],
        horizontal=True,
        label_visibility="collapsed",
        key=f"c4_view_radio_{player}",
    )
    st.session_state["c4_view"] = selected

    if selected == "Solo":
        render_solo_connect4(player, data)
    elif selected == "Match":
        render_match_connect4(player, data)
    else:
        render_connect4_leaderboard(player, data)


if __name__ == "__main__":
    st.set_page_config(page_title="Connect Four | Puzzle Box", page_icon="🔴", layout="centered")
    render_connect4()
