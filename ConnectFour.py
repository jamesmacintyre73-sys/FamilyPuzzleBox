import json
import os
import random
import uuid
from datetime import date
import streamlit as st

DATA_FILE = "mastermind_data.json"

ROWS = 6
COLS = 7
EMPTY = 0
RED = 1
YELLOW = 2


def load_data() -> dict:
    if not os.path.exists(DATA_FILE):
        return {
            "players": {},
            "challenges": [],
            "othello_matches": [],
            "connect4_matches": [],
            "results": [],
        }
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        data.setdefault("players", {})
        data.setdefault("challenges", [])
        data.setdefault("othello_matches", [])
        data.setdefault("connect4_matches", [])
        data.setdefault("results", [])
        return data
    except (json.JSONDecodeError, OSError):
        return {
            "players": {},
            "challenges": [],
            "othello_matches": [],
            "connect4_matches": [],
            "results": [],
        }


def save_data(data: dict) -> None:
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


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
        return 100
    if bot_cnt == 3 and empty_cnt == 1:
        return 6
    if bot_cnt == 2 and empty_cnt == 2:
        return 2
    if opp_cnt == 3 and empty_cnt == 1:
        return -8
    return 0


def _evaluate_board(board: list[list[int]], bot_color: int) -> int:
    opp_color = RED if bot_color == YELLOW else YELLOW
    score = 0

    # Center column preference
    center_col = [board[r][COLS // 2] for r in range(ROWS)]
    score += center_col.count(bot_color) * 4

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


def choose_bot_col(board: list[list[int]], bot_color: int) -> int | None:
    valid = get_valid_cols(board)
    if not valid:
        return None
    opp_color = RED if bot_color == YELLOW else YELLOW

    # 1. Immediate winning drop
    for col in valid:
        test_b, _ = drop_disc(board, col, bot_color)
        if check_winner(test_b, bot_color):
            return col

    # 2. Block opponent's immediate winning drop
    for col in valid:
        test_b, _ = drop_disc(board, col, opp_color)
        if check_winner(test_b, opp_color):
            return col

    # 3. Heuristic scoring (penalizing moves that hand opponent a win directly above)
    best_score = -99999
    best_cols: list[int] = []
    for col in valid:
        test_b, _ = drop_disc(board, col, bot_color)
        score = _evaluate_board(test_b, bot_color)
        if get_drop_row(test_b, col) is not None:
            opp_reply, _ = drop_disc(test_b, col, opp_color)
            if check_winner(opp_reply, opp_color):
                score -= 90
        if score > best_score:
            best_score = score
            best_cols = [col]
        elif score == best_score:
            best_cols.append(col)

    return random.choice(best_cols)


def _new_solo_state() -> dict:
    return {
        "board": new_board(),
        "status": "playing",
        "winner": None,
        "moves": 0,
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
    game_key = f"c4_solo_{player}"
    if game_key not in st.session_state:
        st.session_state[game_key] = _new_solo_state()

    game = st.session_state[game_key]
    board = game["board"]

    c1, c2, c3 = st.columns(3)
    c1.markdown("**🔴 You**")
    c2.markdown("**🟡 Bot**")
    if c3.button("🔄 New", key=f"c4_solo_new_{player}", use_container_width=True):
        st.session_state[game_key] = _new_solo_state()
        st.rerun()

    if game["status"] == "finished":
        if game["winner"] == RED:
            st.success(f"🎉 Four in a row! You won in **{game['moves']}** drops!")
        elif game["winner"] == YELLOW:
            st.error("Bot connected four! Better luck next game.")
        else:
            st.info("Board full — draw game!")
    else:
        st.caption("Tap a column (`⬇️1`–`⬇️7`) to drop your 🔴 disc. Connect 4 to win!")

    col_pick = _render_board_and_controls(
        board=board,
        can_play=(game["status"] == "playing"),
        key_prefix=f"c4_solo_{player}",
    )

    if col_pick is not None and game["status"] == "playing":
        board, row = drop_disc(board, col_pick, RED)
        if row is not None:
            game["moves"] += 1
            if check_winner(board, RED):
                game["status"] = "finished"
                game["winner"] = RED
            elif is_board_full(board):
                game["status"] = "finished"
                game["winner"] = None
            else:
                bot_col = choose_bot_col(board, YELLOW)
                if bot_col is not None:
                    board, _ = drop_disc(board, bot_col, YELLOW)
                    if check_winner(board, YELLOW):
                        game["status"] = "finished"
                        game["winner"] = YELLOW
                    elif is_board_full(board):
                        game["status"] = "finished"
                        game["winner"] = None

            game["board"] = board

            if game["status"] == "finished" and not game["saved"]:
                data["results"].append(
                    {
                        "game": "connect4",
                        "mode": "solo",
                        "player": player,
                        "opponent": "Bot",
                        "won": game["winner"] == RED,
                        "moves": game["moves"],
                        "date": str(date.today()),
                    }
                )
                save_data(data)
                game["saved"] = True

            st.rerun()


def render_match_connect4(player: str, data: dict) -> None:
    matches = data.setdefault("connect4_matches", [])
    my_active = [
        m for m in matches
        if m["status"] == "playing" and player in (m["red"], m["yellow"])
    ]

    if my_active:
        def _label(m: dict) -> str:
            opp = m["yellow"] if m["red"] == player else m["red"]
            my_disc = "🔴" if m["red"] == player else "🟡"
            turn_tag = "YOUR TURN" if m["turn"] == player else f"Waiting on {opp}"
            return f"vs {opp} ({my_disc}) · {turn_tag}"

        selected_id = st.selectbox(
            "Active match:",
            [m["id"] for m in my_active],
            format_func=lambda mid: _label(next(m for m in my_active if m["id"] == mid)),
            key=f"c4_match_sel_{player}",
        )
        match = next(m for m in my_active if m["id"] == selected_id)
        board = match["board"]
        my_color = RED if match["red"] == player else YELLOW
        is_my_turn = match["turn"] == player

        c1, c2 = st.columns(2)
        c1.markdown(f"**🔴 {match['red']}**")
        c2.markdown(f"**🟡 {match['yellow']}**")

        if is_my_turn:
            st.caption(f"Your turn ({'🔴' if my_color == RED else '🟡'}) — tap a column to drop. Saves immediately.")
        else:
            st.info(f"⏳ Waiting on **{match['turn']}** to drop.")

        col_pick = _render_board_and_controls(
            board=board,
            can_play=is_my_turn,
            key_prefix=f"c4_m_{match['id']}_{player}",
        )

        if col_pick is not None and is_my_turn:
            board, row = drop_disc(board, col_pick, my_color)
            if row is not None:
                match["board"] = board
                match["moves"] = match.get("moves", 0) + 1
                opp_player = match["yellow"] if my_color == RED else match["red"]

                if check_winner(board, my_color):
                    match["status"] = "finished"
                    match["winner"] = player
                    data["results"].append(
                        {
                            "game": "connect4",
                            "mode": "match",
                            "player": player,
                            "opponent": opp_player,
                            "won": True,
                            "moves": match["moves"],
                            "date": str(date.today()),
                        }
                    )
                    data["results"].append(
                        {
                            "game": "connect4",
                            "mode": "match",
                            "player": opp_player,
                            "opponent": player,
                            "won": False,
                            "moves": match["moves"],
                            "date": str(date.today()),
                        }
                    )
                elif is_board_full(board):
                    match["status"] = "finished"
                    match["winner"] = None
                    for p_name, o_name in ((match["red"], match["yellow"]), (match["yellow"], match["red"])):
                        data["results"].append(
                            {
                                "game": "connect4",
                                "mode": "match",
                                "player": p_name,
                                "opponent": o_name,
                                "won": False,
                                "moves": match["moves"],
                                "date": str(date.today()),
                            }
                        )
                else:
                    match["turn"] = opp_player

                save_data(data)
                st.rerun()
    else:
        st.caption("No active 2-player Connect Four matches right now.")

    st.divider()
    st.markdown("**➕ Start New 2-Player Match**")
    other_players = sorted([p for p in data["players"] if p != player])
    if not other_players:
        st.info("Once another family member joins, you can start a match here.")
    else:
        opp = st.selectbox("Play against:", other_players, key=f"c4_new_opp_{player}")
        if st.button(
            f"Start Match vs {opp} (You play 🔴)",
            key=f"c4_start_{player}",
            type="primary",
            use_container_width=True,
        ):
            matches.append(
                {
                    "id": str(uuid.uuid4())[:8],
                    "red": player,
                    "yellow": opp,
                    "turn": player,
                    "board": new_board(),
                    "moves": 0,
                    "status": "playing",
                    "winner": None,
                    "created": str(date.today()),
                }
            )
            save_data(data)
            st.success(f"Match started against **{opp}**!")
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

    tab_solo, tab_match, tab_lb = st.tabs(
        ["🎯 Solo", f"⚔️ Match{badge}", "🏆 Ranks"]
    )

    with tab_solo:
        render_solo_connect4(player, data)

    with tab_match:
        render_match_connect4(player, data)

    with tab_lb:
        render_connect4_leaderboard(player, data)


if __name__ == "__main__":
    st.set_page_config(page_title="Connect Four | Family Puzzle Box", page_icon="🔴", layout="centered")
    render_connect4()
