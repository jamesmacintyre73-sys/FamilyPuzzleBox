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

BOT_PROFILES = {
    "Casual": {"depth": 2, "miss_block_chance": 0.25, "suboptimal_chance": 0.35},
    "Balanced": {"depth": 3, "miss_block_chance": 0.08, "suboptimal_chance": 0.15},
    "Sharp": {"depth": 4, "miss_block_chance": 0.0, "suboptimal_chance": 0.0},
}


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

    center_col = [board[r][COLS // 2] for r in range(ROWS)]
    score += center_col.count(bot_color) * 3

    for r in range(ROWS):
        for c in range(COLS - 3):
            score += _score_window([board[r][c + i] for i in range(4)], bot_color, opp_color)

    for r in range(ROWS - 3):
        for c in range(COLS):
            score += _score_window([board[r + i][c] for i in range(4)], bot_color, opp_color)

    for r in range(ROWS - 3):
        for c in range(COLS - 3):
            score += _score_window([board[r + i][c + i] for i in range(4)], bot_color, opp_color)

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


def choose_bot_col(board: list[list[int]], bot_color: int, difficulty: str = "Casual") -> int | None:
    valid = get_valid_cols(board)
    if not valid:
        return None
    opp_color = RED if bot_color == YELLOW else YELLOW
    profile = BOT_PROFILES.get(difficulty, BOT_PROFILES["Casual"])

    # Always take an immediate winning drop
    for col in valid:
        test_b, _ = drop_disc(board, col, bot_color)
        if check_winner(test_b, bot_color):
            return col

    # Check immediate blocks, with a small human-like chance to miss on lower difficulties
    blocking_cols = []
    for col in valid:
        test_b, _ = drop_disc(board, col, opp_color)
        if check_winner(test_b, opp_color):
            blocking_cols.append(col)

    if blocking_cols and random.random() >= profile["miss_block_chance"]:
        return random.choice(blocking_cols)

    # Score every valid move at the profile's lookahead depth
    scored_moves: list[tuple[float, int]] = []
    for col in valid:
        next_b, _ = drop_disc(board, col, bot_color)
        _, val = _minimax(
            next_b,
            profile["depth"] - 1,
            float("-inf"),
            float("inf"),
            False,
            bot_color,
            opp_color,
        )
        scored_moves.append((val, col))

    scored_moves.sort(key=lambda pair: pair[0], reverse=True)

    # Occasionally pick among the top 2–3 moves instead of always min-maxing to perfection
    if profile["suboptimal_chance"] > 0 and len(scored_moves) > 1 and random.random() < profile["suboptimal_chance"]:
        pool = [col for _, col in scored_moves[: min(3, len(scored_moves))]]
        return random.choice(pool)

    best_val = scored_moves[0][0]
    best_cols = [col for val, col in scored_moves if val == best_val]
    return random.choice(best_cols) if best_cols else random.choice(valid)


def _new_solo_state(difficulty: str = "Casual") -> dict:
    starter = random.choice([RED, YELLOW])
    board = new_board()
    moves = 0
    last_move = None

    if starter == YELLOW:
        bot_col = choose_bot_col(board, YELLOW, difficulty=difficulty)
        if bot_col is not None:
            board, bot_row = drop_disc(board, bot_col, YELLOW)
            last_move = (bot_row, bot_col)
            moves = 1

    return {
        "mode": "bot",
        "difficulty": difficulty,
        "starter": starter,
        "turn": YELLOW if starter == YELLOW else RED,
        "board": board,
        "last_move": last_move,
        "last_actor": "bot" if last_move is not None else None,
        "status": "playing",
        "winner": None,
        "moves": moves,
        "saved": False,
    }


def _inject_c4_style() -> None:
    st.markdown(
        """
        <style>
        .c4-stage {
            min-height: calc(100svh - 16rem);
            display: flex;
            flex-direction: column;
            justify-content: center;
            align-items: center;
            width: 100%;
            max-width: 440px;
            margin: 0 auto 1.25rem auto;
            gap: 0.35rem;
        }
        .c4-board-wrap {
            width: 100%;
            margin: 0 auto;
        }
        .c4-board {
            display: grid;
            grid-template-columns: repeat(7, 1fr);
            gap: 0.2rem;
            background: #1e3a8a;
            border-radius: 10px;
            padding: 0.45rem;
            width: 100%;
            box-sizing: border-box;
        }
        div[data-testid="stHorizontalBlock"]:has(button[class*="c4-drop-marker"]),
        div[data-testid="stHorizontalBlock"]:has([data-testid*="c4_drop_"]) {
            max-width: 440px !important;
            width: 100% !important;
            margin-left: auto !important;
            margin-right: auto !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _render_board_and_controls(
    board: list[list[int]],
    can_play: bool,
    key_prefix: str,
    last_move: tuple[int, int] | None = None,
) -> int | None:
    """Render column drop buttons on top + aligned 6x7 CSS-grid board centered below."""
    _inject_c4_style()
    chosen_col: int | None = None
    valid = set(get_valid_cols(board)) if can_play else set()

    st.markdown("<div class='c4-stage'>", unsafe_allow_html=True)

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

            highlight = ""
            if last_move == (r, c):
                highlight = (
                    "background:rgba(255,255,255,0.22); "
                    "border:2px solid #facc15; "
                    "border-radius:50%; "
                    "box-shadow:0 0 8px rgba(250,204,21,0.85);"
                )

            cells_html.append(
                f"<div style='display:flex; align-items:center; justify-content:center; "
                f"font-size:1.35rem; line-height:1; aspect-ratio:1/1; {highlight}'>{disc}</div>"
            )

    st.markdown(
        "<div class='c4-board-wrap'><div class='c4-board'>"
        + "".join(cells_html)
        + "</div></div></div>",
        unsafe_allow_html=True,
    )
    return chosen_col


def render_solo_connect4(player: str, data: dict) -> None:
    state_key = f"c4_solo_{player}"
    diff_key = f"c4_solo_diff_{player}"
    if diff_key not in st.session_state:
        st.session_state[diff_key] = "Casual"

    if state_key not in st.session_state or st.session_state[state_key].get("mode") != "bot":
        st.session_state[state_key] = _new_solo_state(difficulty=st.session_state[diff_key])

    game = st.session_state[state_key]
    board = game["board"]

    c1, c2 = st.columns([2, 1])
    c1.markdown("**🔴 You** vs **🟡 Bot**")
    if c2.button("🔄 New", key=f"c4_solo_new_{player}", use_container_width=True):
        st.session_state[state_key] = _new_solo_state(difficulty=st.session_state[diff_key])
        st.rerun()

    selected_diff = st.radio(
        "Bot style",
        options=list(BOT_PROFILES.keys()),
        index=list(BOT_PROFILES.keys()).index(st.session_state[diff_key]),
        horizontal=True,
        label_visibility="collapsed",
        key=f"c4_diff_radio_{player}",
    )
    if selected_diff != st.session_state[diff_key]:
        st.session_state[diff_key] = selected_diff
        game["difficulty"] = selected_diff

    if game["status"] == "finished":
        if game["winner"] == RED:
            st.success(f"🎉 You won in **{game['moves']}** drops!")
        elif game["winner"] == YELLOW:
            st.error("Bot won!")
        else:
            st.info("Board full — draw game!")

    col_pick = _render_board_and_controls(
        board=board,
        can_play=(game["status"] == "playing"),
        key_prefix=f"c4_solo_{player}",
        last_move=game.get("last_move"),
    )

    if col_pick is not None and game["status"] == "playing":
        board, row = drop_disc(board, col_pick, RED)
        if row is not None:
            game["moves"] += 1
            game["last_move"] = (row, col_pick)
            game["last_actor"] = "player"

            if check_winner(board, RED):
                game["status"] = "finished"
                game["winner"] = RED
            elif is_board_full(board):
                game["status"] = "finished"
                game["winner"] = None
            else:
                bot_col = choose_bot_col(board, YELLOW, difficulty=game.get("difficulty", "Casual"))
                if bot_col is not None:
                    board, bot_row = drop_disc(board, bot_col, YELLOW)
                    game["moves"] += 1
                    if bot_row is not None:
                        game["last_move"] = (bot_row, bot_col)
                        game["last_actor"] = "bot"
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
                        "mode": "solo",
                        "player": player,
                        "opponent": "Bot",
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
    r_l.markdown("**⚔️ Active Matches**")
    if r_r.button("🔄 Refresh", key=f"c4_match_refresh_{player}", use_container_width=True):
        st.rerun()

    flash = st.session_state.pop("c4_flash", None)
    if flash:
        st.toast(flash)

    if my_active:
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

        ordered_active = sorted(
            my_active,
            key=lambda m: (
                (m["yellow"] if m["red"] == player else m["red"]).lower(),
                match_nums[str(m["id"])],
            ),
        )
        valid_ids = [m["id"] for m in ordered_active]
        sel_key = f"c4_match_sel_{player}"

        wanted_id = st.session_state.pop("c4_active_match_id", None)
        if wanted_id in valid_ids:
            st.session_state[sel_key] = wanted_id
        elif st.session_state.get(sel_key) not in valid_ids:
            st.session_state[sel_key] = valid_ids[0]

        if len(opp_groups) > 1:
            selected_id = st.selectbox(
                "Active match:",
                valid_ids,
                format_func=lambda mid: _label(next(m for m in ordered_active if m["id"] == mid)),
                key=sel_key,
                label_visibility="collapsed",
            )
            match = next(m for m in ordered_active if m["id"] == selected_id)
        else:
            match = next(
                (m for m in ordered_active if m["id"] == st.session_state[sel_key]),
                ordered_active[0],
            )

        board = match["board"]
        my_color = RED if match["red"] == player else YELLOW
        is_my_turn = match["turn"] == player

        status_icon = "🟢" if is_my_turn else "⏳"
        turn_text = "Your turn" if is_my_turn else f"Waiting on {match['turn']}"
        st.markdown(f"**{_short_name(match)}** · {status_icon} {turn_text}")

        if not is_my_turn:
            next_waiting = next(
                (m for m in ordered_active if m["id"] != match["id"] and m["turn"] == player),
                None,
            )
            if next_waiting:
                if st.button(
                    f"➡️ Next ({_short_name(next_waiting)})",
                    key=f"c4_next_wait_{player}_{match['id']}",
                    type="primary",
                    use_container_width=True,
                ):
                    st.session_state["c4_active_match_id"] = next_waiting["id"]
                    st.rerun()
            else:
                st.caption("✅ All caught up!")

        col_pick = _render_board_and_controls(
            board=board,
            can_play=is_my_turn,
            key_prefix=f"c4_m_{match['id']}_{player}",
            last_move=tuple(match["last_move"]) if match.get("last_move") else None,
        )

        if col_pick is not None and is_my_turn:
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
                latest_match["last_move"] = [row, col_pick]
                latest_match["moves"] = latest_match.get("moves", 0) + 1
                opp_player = latest_match["yellow"] if my_color == RED else latest_match["red"]
                match_tag = _short_name(latest_match)

                if check_winner(latest_board, my_color):
                    latest_match["status"] = "finished"
                    latest_match["winner"] = player
                    for p_name, o_name, won in (
                        (player, opp_player, True),
                        (opp_player, player, False),
                    ):
                        latest_data["results"].append(
                            {
                                "game": "connect4",
                                "mode": "match",
                                "player": p_name,
                                "opponent": o_name,
                                "won": won,
                                "moves": latest_match["moves"],
                                "date": str(date.today()),
                            }
                        )
                    st.session_state["c4_flash"] = f"🏆 Four in a row! Won {match_tag}."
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
                    st.session_state["c4_flash"] = f"🤝 Draw game on {match_tag}."
                else:
                    latest_match["turn"] = opp_player

                save_data(latest_data)
                st.session_state["c4_active_match_id"] = latest_match["id"]
                st.rerun()
    else:
        st.caption("No active matches right now.")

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
    st.markdown("**➕ Start New Match**")
    other_players = sorted([p for p in data["players"] if p != player])
    if not other_players:
        st.info("Once another player joins, you can start a match here.")
    else:
        opp = st.selectbox("Play against:", other_players, key=f"c4_new_opp_{player}")
        if st.button(
            f"Start Match vs {opp}",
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
                    "last_move": None,
                    "moves": 0,
                    "status": "playing",
                    "winner": None,
                    "created": str(date.today()),
                }
            )
            save_data(latest_data)
            st.session_state["c4_active_match_id"] = new_id
            who_tag = "You go first (🔴)" if first_player == player else f"{opp} goes first (🔴)"
            st.session_state["c4_flash"] = f"Started match vs {opp}! {who_tag}."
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
