import json
import os
import random
import uuid
from datetime import date
import streamlit as st

DATA_FILE = "mastermind_data.json"

BOARD_SIZE = 8
EMPTY = 0
BLACK = 1
WHITE = 2

DIRECTIONS = [
    (-1, -1), (-1, 0), (-1, 1),
    (0, -1),           (0, 1),
    (1, -1),  (1, 0),  (1, 1),
]

CORNERS = {(0, 0), (0, 7), (7, 0), (7, 7)}
X_SQUARES = {(1, 1), (1, 6), (6, 1), (6, 6)}


def load_data() -> dict:
    if not os.path.exists(DATA_FILE):
        return {"players": {}, "challenges": [], "othello_matches": [], "results": []}
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        data.setdefault("players", {})
        data.setdefault("challenges", [])
        data.setdefault("othello_matches", [])
        data.setdefault("results", [])
        return data
    except (json.JSONDecodeError, OSError):
        return {"players": {}, "challenges": [], "othello_matches": [], "results": []}


def save_data(data: dict) -> None:
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def new_board() -> list[list[int]]:
    """Standard Othello 8x8 opening position."""
    board = [[EMPTY for _ in range(BOARD_SIZE)] for _ in range(BOARD_SIZE)]
    board[3][3] = WHITE
    board[3][4] = BLACK
    board[4][3] = BLACK
    board[4][4] = WHITE
    return board


def get_flips(board: list[list[int]], r: int, c: int, color: int) -> list[tuple[int, int]]:
    """Return all opponent coordinates outflanked by placing `color` at (r, c)."""
    if not (0 <= r < BOARD_SIZE and 0 <= c < BOARD_SIZE) or board[r][c] != EMPTY:
        return []
    opp = WHITE if color == BLACK else BLACK
    flips: list[tuple[int, int]] = []
    for dr, dc in DIRECTIONS:
        line: list[tuple[int, int]] = []
        nr, nc = r + dr, c + dc
        while 0 <= nr < BOARD_SIZE and 0 <= nc < BOARD_SIZE and board[nr][nc] == opp:
            line.append((nr, nc))
            nr += dr
            nc += dc
        if line and 0 <= nr < BOARD_SIZE and 0 <= nc < BOARD_SIZE and board[nr][nc] == color:
            flips.extend(line)
    return flips


def get_valid_moves(board: list[list[int]], color: int) -> dict[tuple[int, int], list[tuple[int, int]]]:
    """Map each legal (r, c) move for `color` to the list of discs it flips."""
    moves: dict[tuple[int, int], list[tuple[int, int]]] = {}
    for r in range(BOARD_SIZE):
        for c in range(BOARD_SIZE):
            flips = get_flips(board, r, c, color)
            if flips:
                moves[(r, c)] = flips
    return moves


def apply_move(board: list[list[int]], r: int, c: int, color: int) -> list[list[int]]:
    """Place `color` at (r, c) and flip all outflanked opponent discs."""
    flips = get_flips(board, r, c, color)
    if not flips:
        return board
    next_board = [row[:] for row in board]
    next_board[r][c] = color
    for fr, fc in flips:
        next_board[fr][fc] = color
    return next_board


def count_discs(board: list[list[int]]) -> tuple[int, int]:
    black = sum(1 for row in board for cell in row if cell == BLACK)
    white = sum(1 for row in board for cell in row if cell == WHITE)
    return black, white


def choose_bot_move(board: list[list[int]], color: int) -> tuple[int, int] | None:
    valid = get_valid_moves(board, color)
    if not valid:
        return None
    best_score = -999
    best_moves: list[tuple[int, int]] = []
    for (r, c), flips in valid.items():
        score = len(flips)
        if (r, c) in CORNERS:
            score += 50
        elif r in (0, 7) or c in (0, 7):
            score += 8
        elif (r, c) in X_SQUARES:
            score -= 15
        if score > best_score:
            best_score = score
            best_moves = [(r, c)]
        elif score == best_score:
            best_moves.append((r, c))
    return random.choice(best_moves)


def _new_solo_state() -> dict:
    return {
        "board": new_board(),
        "turn": BLACK,
        "status": "playing",
        "note": "Your turn (⚫). Tap any 🔸 square.",
        "saved": False,
    }


def _render_board_grid(
    board: list[list[int]],
    valid_coords: set[tuple[int, int]],
    can_click: bool,
    key_prefix: str,
) -> tuple[int, int] | None:
    clicked: tuple[int, int] | None = None
    for r in range(BOARD_SIZE):
        cols = st.columns(BOARD_SIZE)
        for c in range(BOARD_SIZE):
            cell = board[r][c]
            is_valid = can_click and (r, c) in valid_coords
            if cell == BLACK:
                label = "⚫"
            elif cell == WHITE:
                label = "⚪"
            elif is_valid:
                label = "🔸"
            else:
                label = "🟩"

            if cols[c].button(
                label,
                key=f"{key_prefix}_{r}_{c}",
                use_container_width=True,
                disabled=not is_valid,
            ):
                clicked = (r, c)
    return clicked


def render_solo_othello(player: str, data: dict) -> None:
    game_key = f"oth_solo_{player}"
    if game_key not in st.session_state:
        st.session_state[game_key] = _new_solo_state()

    game = st.session_state[game_key]
    board = game["board"]
    black_cnt, white_cnt = count_discs(board)

    c1, c2, c3 = st.columns(3)
    c1.markdown(f"**⚫ You:** `{black_cnt}`")
    c2.markdown(f"**⚪ Bot:** `{white_cnt}`")
    if c3.button("🔄 New", key=f"oth_solo_new_{player}", use_container_width=True):
        st.session_state[game_key] = _new_solo_state()
        st.rerun()

    if game["status"] == "finished":
        if black_cnt > white_cnt:
            st.success(f"🎉 You won **{black_cnt} – {white_cnt}**!")
        elif white_cnt > black_cnt:
            st.error(f"Bot won **{white_cnt} – {black_cnt}**.")
        else:
            st.info(f"Tie game **{black_cnt} – {white_cnt}**!")
    else:
        st.caption(game["note"])

    valid_black = get_valid_moves(board, BLACK) if game["status"] == "playing" else {}
    move = _render_board_grid(
        board=board,
        valid_coords=set(valid_black.keys()),
        can_click=(game["status"] == "playing" and game["turn"] == BLACK),
        key_prefix=f"oth_solo_cell_{player}",
    )

    if move is not None:
        board = apply_move(board, move[0], move[1], BLACK)
        note = ""

        while True:
            b_moves = get_valid_moves(board, BLACK)
            w_moves = get_valid_moves(board, WHITE)
            if not b_moves and not w_moves:
                game["status"] = "finished"
                break
            if not w_moves:
                note = "Bot had no legal moves — your turn again (⚫)!"
                break
            bot_pick = choose_bot_move(board, WHITE)
            if bot_pick is not None:
                board = apply_move(board, bot_pick[0], bot_pick[1], WHITE)
            b_moves_after = get_valid_moves(board, BLACK)
            w_moves_after = get_valid_moves(board, WHITE)
            if not b_moves_after and not w_moves_after:
                game["status"] = "finished"
                break
            if b_moves_after:
                note = "Your turn (⚫). Tap any 🔸 square."
                break
            note = "You had no legal moves — Bot played again."

        game["board"] = board
        game["note"] = note

        if game["status"] == "finished" and not game["saved"]:
            b_final, w_final = count_discs(board)
            data["results"].append(
                {
                    "game": "othello",
                    "mode": "solo",
                    "player": player,
                    "opponent": "Bot",
                    "won": b_final > w_final,
                    "score": f"{b_final}-{w_final}",
                    "date": str(date.today()),
                }
            )
            save_data(data)
            game["saved"] = True

        st.rerun()


def render_match_othello(player: str, data: dict) -> None:
    matches = data.setdefault("othello_matches", [])
    my_active = [
        m for m in matches
        if m["status"] == "playing" and player in (m["black"], m["white"])
    ]

    if my_active:
        def _label(m: dict) -> str:
            opp = m["white"] if m["black"] == player else m["black"]
            my_color = "⚫" if m["black"] == player else "⚪"
            turn_tag = "YOUR TURN" if m["turn"] == player else f"Waiting on {opp}"
            return f"vs {opp} ({my_color}) · {turn_tag}"

        selected_id = st.selectbox(
            "Active match:",
            [m["id"] for m in my_active],
            format_func=lambda mid: _label(next(m for m in my_active if m["id"] == mid)),
            key=f"oth_match_sel_{player}",
        )
        match = next(m for m in my_active if m["id"] == selected_id)
        board = match["board"]
        black_cnt, white_cnt = count_discs(board)
        my_color = BLACK if match["black"] == player else WHITE
        is_my_turn = match["turn"] == player

        c1, c2 = st.columns(2)
        c1.markdown(f"**⚫ {match['black']}:** `{black_cnt}`")
        c2.markdown(f"**⚪ {match['white']}:** `{white_cnt}`")

        if is_my_turn:
            st.caption(f"Your turn ({'⚫' if my_color == BLACK else '⚪'}) — tap a 🔸 square. Saves immediately.")
        else:
            st.info(f"⏳ Waiting on **{match['turn']}** to make their move.")

        valid_moves = get_valid_moves(board, my_color) if is_my_turn else {}
        move = _render_board_grid(
            board=board,
            valid_coords=set(valid_moves.keys()),
            can_click=is_my_turn,
            key_prefix=f"oth_m_{match['id']}_{player}",
        )

        if move is not None and is_my_turn:
            board = apply_move(board, move[0], move[1], my_color)
            match["board"] = board

            opp_player = match["white"] if my_color == BLACK else match["black"]
            opp_color = WHITE if my_color == BLACK else BLACK

            my_next = get_valid_moves(board, my_color)
            opp_next = get_valid_moves(board, opp_color)

            if not my_next and not opp_next:
                match["status"] = "finished"
                b_final, w_final = count_discs(board)
                black_won = b_final > w_final
                white_won = w_final > b_final
                data["results"].append(
                    {
                        "game": "othello",
                        "mode": "match",
                        "player": match["black"],
                        "opponent": match["white"],
                        "won": black_won,
                        "score": f"{b_final}-{w_final}",
                        "date": str(date.today()),
                    }
                )
                data["results"].append(
                    {
                        "game": "othello",
                        "mode": "match",
                        "player": match["white"],
                        "opponent": match["black"],
                        "won": white_won,
                        "score": f"{w_final}-{b_final}",
                        "date": str(date.today()),
                    }
                )
            elif opp_next:
                match["turn"] = opp_player
            else:
                match["turn"] = player

            save_data(data)
            st.rerun()
    else:
        st.caption("No active 2-player Othello matches right now.")

    st.divider()
    st.markdown("**➕ Start New 2-Player Match**")
    other_players = sorted([p for p in data["players"] if p != player])
    if not other_players:
        st.info("Once another family member joins, you can start a match here.")
    else:
        opp = st.selectbox("Play against:", other_players, key=f"oth_new_opp_{player}")
        if st.button(f"Start Match vs {opp} (You play ⚫)", key=f"oth_start_{player}", type="primary", use_container_width=True):
            matches.append(
                {
                    "id": str(uuid.uuid4())[:8],
                    "black": player,
                    "white": opp,
                    "turn": player,
                    "board": new_board(),
                    "status": "playing",
                    "created": str(date.today()),
                }
            )
            save_data(data)
            st.success(f"Match started against **{opp}**!")
            st.rerun()


def render_othello_leaderboard(player: str, data: dict) -> None:
    st.markdown("**🏆 Othello Leaderboard**")
    oth_rows = [r for r in data["results"] if r.get("game") == "othello"]
    if not oth_rows:
        st.caption("No completed Othello games yet.")
        return

    stats: dict[str, dict] = {}
    for r in oth_rows:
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


def render_othello(player: str | None = None) -> None:
    data = load_data()
    if player is None:
        player = "Guest"

    my_turn_count = sum(
        1 for m in data.get("othello_matches", [])
        if m["status"] == "playing" and m["turn"] == player
    )
    badge = f" ({my_turn_count})" if my_turn_count else ""

    tab_solo, tab_match, tab_lb = st.tabs(
        ["🎯 Solo", f"⚔️ Match{badge}", "🏆 Ranks"]
    )

    with tab_solo:
        render_solo_othello(player, data)

    with tab_match:
        render_match_othello(player, data)

    with tab_lb:
        render_othello_leaderboard(player, data)


if __name__ == "__main__":
    st.set_page_config(page_title="Othello | Family Puzzle Box", page_icon="⚫", layout="centered")
    render_othello()
