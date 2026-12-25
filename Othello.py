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


BOARD_SIZE = 8
EMPTY = 0
BLACK = 1
WHITE = 2

DIFF_EASY = "easy"
DIFF_MEDIUM = "medium"
DIFF_HARD = "hard"

DIFFICULTY_LABELS = {
    DIFF_EASY: "🟢 Easy",
    DIFF_MEDIUM: "🟡 Medium",
    DIFF_HARD: "🔴 Hard",
}

BOT_PROFILES = {
    DIFF_EASY: {"jitter": 9.0, "blunder_chance": 0.20},
    DIFF_MEDIUM: {"jitter": 4.5, "blunder_chance": 0.08},
    DIFF_HARD: {"jitter": 1.5, "blunder_chance": 0.02},
}

DIRECTIONS = [
    (-1, -1), (-1, 0), (-1, 1),
    (0, -1),           (0, 1),
    (1, -1),  (1, 0),  (1, 1),
]

CORNERS = {(0, 0), (0, 7), (7, 0), (7, 7)}
X_SQUARES = {(1, 1), (1, 6), (6, 1), (6, 6)}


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


def choose_bot_move(
    board: list[list[int]],
    color: int,
    difficulty: str = DIFF_EASY,
) -> tuple[int, int] | None:
    valid = get_valid_moves(board, color)
    if not valid:
        return None

    cfg = BOT_PROFILES.get(difficulty, BOT_PROFILES[DIFF_EASY])
    rng = random.Random()

    moves = list(valid.items())
    if rng.random() < cfg["blunder_chance"] and len(moves) > 1:
        non_corners = [(pos, flips) for pos, flips in moves if pos not in CORNERS]
        if non_corners:
            return rng.choice(non_corners)[0]

    scored: list[tuple[float, tuple[int, int]]] = []
    for (r, c), flips in moves:
        score = float(len(flips))
        if (r, c) in CORNERS:
            score += 45.0
        elif r in (0, 7) or c in (0, 7):
            score += 7.0
        elif (r, c) in X_SQUARES:
            score -= 14.0
        score += rng.uniform(-cfg["jitter"], cfg["jitter"])
        scored.append((score, (r, c)))

    scored.sort(key=lambda item: item[0], reverse=True)
    top_score = scored[0][0]
    near_best = [pos for score, pos in scored if (top_score - score) <= 2.0]
    return rng.choice(near_best)


def _new_solo_state(difficulty: str = DIFF_EASY) -> dict:
    return {
        "board": new_board(),
        "turn": BLACK,
        "difficulty": difficulty,
        "status": "playing",
        "last_move": None,
        "last_actor": None,
        "note": "Your turn (⚫). Tap any 🔸 square.",
        "saved": False,
    }


def _render_board_grid(
    board: list[list[int]],
    valid_coords: set[tuple[int, int]],
    can_click: bool,
    key_prefix: str,
    last_move: tuple[int, int] | None = None,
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

    if last_move is not None:
        lr, lc = last_move
        if 0 <= lr < BOARD_SIZE and 0 <= lc < BOARD_SIZE:
            disc = "⚫" if board[lr][lc] == BLACK else "⚪" if board[lr][lc] == WHITE else ""
            if disc:
                st.markdown(
                    f"<div style='display:flex; align-items:center; gap:0.5rem; margin-top:0.35rem; font-size:0.9rem;'>"
                    f"<span style='display:inline-flex; align-items:center; justify-content:center; "
                    f"width:1.6rem; height:1.6rem; border-radius:50%; border:2px solid #facc15; "
                    f"background:rgba(255,255,255,0.16); box-shadow:0 0 8px rgba(250,204,21,0.85);'>{disc}</span>"
                    f"<span>Last move: <strong>R{lr + 1}, C{lc + 1}</strong></span>"
                    f"</div>",
                    unsafe_allow_html=True,
                )
    return clicked


def render_solo_othello(player: str, data: dict) -> None:
    diff_key = f"oth_solo_diff_{player}"
    selected_diff = st.session_state.get(diff_key, DIFF_EASY)

    diff_choice = st.radio(
        "Difficulty",
        options=[DIFF_EASY, DIFF_MEDIUM, DIFF_HARD],
        format_func=lambda d: DIFFICULTY_LABELS[d],
        index=[DIFF_EASY, DIFF_MEDIUM, DIFF_HARD].index(selected_diff),
        horizontal=True,
        key=f"oth_solo_diff_radio_{player}",
        label_visibility="collapsed",
    )

    game_key = f"oth_solo_{player}"
    if diff_choice != selected_diff or game_key not in st.session_state:
        st.session_state[diff_key] = diff_choice
        st.session_state[game_key] = _new_solo_state(difficulty=diff_choice)
        if diff_choice != selected_diff:
            st.rerun()

    game = st.session_state[game_key]
    board = game["board"]
    black_cnt, white_cnt = count_discs(board)

    c1, c2, c3 = st.columns(3)
    c1.markdown(f"**⚫ You:** `{black_cnt}`")
    c2.markdown(f"**⚪ Bot:** `{white_cnt}`")
    if c3.button("🔄 New", key=f"oth_solo_new_{player}", use_container_width=True):
        st.session_state[game_key] = _new_solo_state(difficulty=diff_choice)
        st.rerun()

    if game["status"] == "finished":
        diff_label = DIFFICULTY_LABELS.get(game.get("difficulty", DIFF_EASY), DIFF_EASY)
        if black_cnt > white_cnt:
            st.success(f"🎉 You won **{black_cnt} – {white_cnt}** ({diff_label})!")
        elif white_cnt > black_cnt:
            st.error(f"Bot won **{white_cnt} – {black_cnt}** ({diff_label}).")
        else:
            st.info(f"Tie game **{black_cnt} – {white_cnt}** ({diff_label})!")
    else:
        actor = "Bot" if game.get("last_actor") == "bot" else "You"
        if game.get("last_move"):
            lr, lc = game["last_move"]
            st.caption(f"{actor} placed on **R{lr + 1}, C{lc + 1}** · {game['note']}")
        else:
            st.caption(game["note"])

    valid_black = get_valid_moves(board, BLACK) if game["status"] == "playing" else {}
    last_move = tuple(game["last_move"]) if game.get("last_move") else None
    move = _render_board_grid(
        board=board,
        valid_coords=set(valid_black.keys()),
        can_click=(game["status"] == "playing" and game["turn"] == BLACK),
        key_prefix=f"oth_solo_cell_{player}",
        last_move=last_move,
    )

    if move is not None:
        board = apply_move(board, move[0], move[1], BLACK)
        game["last_move"] = (move[0], move[1])
        game["last_actor"] = "player"
        note = ""
        current_diff = game.get("difficulty", DIFF_EASY)

        while True:
            b_moves = get_valid_moves(board, BLACK)
            w_moves = get_valid_moves(board, WHITE)
            if not b_moves and not w_moves:
                game["status"] = "finished"
                break
            if not w_moves:
                note = "Bot had no legal moves — your turn again (⚫)!"
                break
            bot_pick = choose_bot_move(board, WHITE, difficulty=current_diff)
            if bot_pick is not None:
                board = apply_move(board, bot_pick[0], bot_pick[1], WHITE)
                game["last_move"] = (bot_pick[0], bot_pick[1])
                game["last_actor"] = "bot"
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
            latest_data = load_data()
            latest_data.setdefault("results", []).append(
                {
                    "game": "othello",
                    "mode": "solo",
                    "difficulty": current_diff,
                    "player": player,
                    "opponent": "Bot",
                    "won": b_final > w_final,
                    "score": f"{b_final}-{w_final}",
                    "date": str(date.today()),
                }
            )
            save_data(latest_data)
            game["saved"] = True
            data.clear()
            data.update(latest_data)
            st.toast(f"Othello finished ({b_final}–{w_final})")

        st.rerun()


def render_match_othello(player: str, data: dict) -> None:
    matches = data.setdefault("othello_matches", [])
    my_active = [
        m for m in matches
        if m.get("status") == "playing" and player in (m.get("black"), m.get("white"))
    ]

    r_l, r_r = st.columns([3, 1])
    r_l.markdown("**⚔️ Active Matches**")
    if r_r.button("🔄 Refresh", key=f"oth_match_refresh_{player}", use_container_width=True):
        st.rerun()

    flash = st.session_state.pop("oth_flash", None)
    if flash:
        st.toast(flash)

    if my_active:
        opp_groups: dict[str, list[dict]] = {}
        for m in sorted(my_active, key=lambda x: str(x["id"])):
            opp = m["white"] if m["black"] == player else m["black"]
            opp_groups.setdefault(opp, []).append(m)

        match_nums: dict[str, int] = {}
        opp_totals: dict[str, int] = {}
        for opp, group in opp_groups.items():
            opp_totals[opp] = len(group)
            for idx, m in enumerate(group, start=1):
                match_nums[str(m["id"])] = idx

        def _short_name(m: dict) -> str:
            opp = m["white"] if m["black"] == player else m["black"]
            num = f" #{match_nums[str(m['id'])]}" if opp_totals[opp] > 1 else ""
            return f"vs {opp}{num}"

        def _label(m: dict) -> str:
            opp = m["white"] if m["black"] == player else m["black"]
            my_disc = "⚫" if m["black"] == player else "⚪"
            turn_tag = "YOUR TURN" if m["turn"] == player else f"Waiting on {opp}"
            return f"{_short_name(m)} ({my_disc}) · {turn_tag}"

        ordered_active = sorted(
            my_active,
            key=lambda m: (
                (m["white"] if m["black"] == player else m["black"]).lower(),
                match_nums[str(m["id"])],
            ),
        )
        valid_ids = [m["id"] for m in ordered_active]
        sel_key = f"oth_match_sel_{player}"

        wanted_id = st.session_state.pop("oth_active_match_id", None)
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
        black_cnt, white_cnt = count_discs(board)
        my_color = BLACK if match["black"] == player else WHITE
        is_my_turn = match["turn"] == player

        c1, c2 = st.columns(2)
        c1.markdown(f"**⚫ {match['black']}:** `{black_cnt}`")
        c2.markdown(f"**⚪ {match['white']}:** `{white_cnt}`")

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
                    key=f"oth_next_wait_{player}_{match['id']}",
                    type="primary",
                    use_container_width=True,
                ):
                    st.session_state["oth_active_match_id"] = next_waiting["id"]
                    st.rerun()
            else:
                st.caption("✅ All caught up!")

        valid_moves = get_valid_moves(board, my_color) if is_my_turn else {}
        last_move = tuple(match["last_move"]) if match.get("last_move") else None
        move = _render_board_grid(
            board=board,
            valid_coords=set(valid_moves.keys()),
            can_click=is_my_turn,
            key_prefix=f"oth_m_{match['id']}_{player}",
            last_move=last_move,
        )

        if move is not None and is_my_turn:
            latest_data = load_data()
            latest_matches = latest_data.setdefault("othello_matches", [])
            latest_match = next((m for m in latest_matches if m["id"] == match["id"]), None)
            if latest_match is None or latest_match["status"] != "playing" or latest_match["turn"] != player:
                st.warning("Match state just updated — refreshing!")
                st.rerun()

            board = apply_move(latest_match["board"], move[0], move[1], my_color)
            latest_match["board"] = board
            latest_match["last_move"] = [move[0], move[1]]

            opp_player = latest_match["white"] if my_color == BLACK else latest_match["black"]
            opp_color = WHITE if my_color == BLACK else BLACK
            match_tag = _short_name(latest_match)

            my_next = get_valid_moves(board, my_color)
            opp_next = get_valid_moves(board, opp_color)

            if not my_next and not opp_next:
                latest_match["status"] = "finished"
                b_final, w_final = count_discs(board)
                black_won = b_final > w_final
                white_won = w_final > b_final
                latest_data.setdefault("results", []).extend(
                    [
                        {
                            "game": "othello",
                            "mode": "match",
                            "player": latest_match["black"],
                            "opponent": latest_match["white"],
                            "won": black_won,
                            "score": f"{b_final}-{w_final}",
                            "date": str(date.today()),
                        },
                        {
                            "game": "othello",
                            "mode": "match",
                            "player": latest_match["white"],
                            "opponent": latest_match["black"],
                            "won": white_won,
                            "score": f"{w_final}-{b_final}",
                            "date": str(date.today()),
                        },
                    ]
                )
                if b_final == w_final:
                    st.session_state["oth_flash"] = f"🤝 Draw on {match_tag} ({b_final}–{w_final})."
                else:
                    won_match = (my_color == BLACK and black_won) or (my_color == WHITE and white_won)
                    st.session_state["oth_flash"] = (
                        f"🏆 Won {match_tag} ({b_final}–{w_final})!"
                        if won_match
                        else f"Finished {match_tag} ({b_final}–{w_final})."
                    )
            elif opp_next:
                latest_match["turn"] = opp_player
            else:
                latest_match["turn"] = player
                st.session_state["oth_flash"] = f"{opp_player} had no moves — your turn again on {match_tag}!"

            save_data(latest_data)
            data.clear()
            data.update(latest_data)
            st.session_state["oth_active_match_id"] = latest_match["id"]
            st.rerun()
    else:
        st.caption("No active 2-player Othello matches right now.")

    recent_done = [
        m for m in reversed(matches)
        if m.get("status") == "finished" and player in (m.get("black"), m.get("white"))
    ][:5]
    if recent_done:
        with st.expander("Recent Finished Matches"):
            for m in recent_done:
                opp = m["white"] if m["black"] == player else m["black"]
                b_cnt, w_cnt = count_discs(m["board"])
                if b_cnt == w_cnt:
                    outcome = f"🤝 Draw ({b_cnt}–{w_cnt})"
                else:
                    my_won = (m["black"] == player and b_cnt > w_cnt) or (
                        m["white"] == player and w_cnt > b_cnt
                    )
                    outcome = f"🏆 Won ({b_cnt}–{w_cnt})" if my_won else f"Lost ({b_cnt}–{w_cnt})"
                st.markdown(f"- vs **{opp}** — {outcome} · {m.get('created', '')}")

    st.divider()
    st.markdown("**➕ Start New 2-Player Match**")
    other_players = sorted([p for p in data.get("players", {}) if p != player])
    if not other_players:
        st.info("Once another family member joins, you can start a match here.")
    else:
        opp = st.selectbox("Play against:", other_players, key=f"oth_new_opp_{player}")
        if st.button(
            f"Start Match vs {opp} (Random Starter)",
            key=f"oth_start_{player}",
            type="primary",
            use_container_width=True,
        ):
            latest_data = load_data()
            first_player = random.choice([player, opp])
            second_player = opp if first_player == player else player
            new_id = str(uuid.uuid4())[:8]
            latest_data.setdefault("othello_matches", []).append(
                {
                    "id": new_id,
                    "black": first_player,
                    "white": second_player,
                    "turn": first_player,
                    "board": new_board(),
                    "last_move": None,
                    "status": "playing",
                    "created": str(date.today()),
                }
            )
            save_data(latest_data)
            data.clear()
            data.update(latest_data)
            st.session_state["oth_active_match_id"] = new_id
            who_tag = "You go first (⚫)" if first_player == player else f"{opp} goes first (⚫)"
            st.session_state["oth_flash"] = f"Started match vs {opp}! {who_tag}."
            st.rerun()


def render_othello_leaderboard(player: str, data: dict | None = None) -> None:
    st.markdown("**🏆 Othello Leaderboard**")
    fresh_data = load_data() if data is None else data
    oth_rows = [r for r in fresh_data.get("results", []) if r.get("game") == "othello"]
    if not oth_rows:
        st.caption("No completed Othello games yet.")
        return

    stats: dict[str, dict] = {}
    for r in oth_rows:
        p = r.get("player") or player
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
        if m.get("status") == "playing" and m.get("turn") == player
    )
    badge = f" ({my_turn_count})" if my_turn_count else ""

    options = ["Solo", "Match", "Ranks"]
    radio_key = f"oth_view_radio_{player}_{my_turn_count}"

    pending = st.session_state.pop("oth_pending_view", None)
    if pending in options:
        st.session_state["oth_view"] = pending
        st.session_state[radio_key] = pending
    elif "oth_view" not in st.session_state:
        st.session_state["oth_view"] = "Match" if my_turn_count > 0 else "Solo"

    current_view = st.session_state.get("oth_view", "Solo")
    if current_view not in options:
        current_view = "Solo"
    if radio_key not in st.session_state:
        st.session_state[radio_key] = current_view

    labels = {
        "Solo": "🎯 Solo",
        "Match": f"⚔️ Match{badge}",
        "Ranks": "🏆 Ranks",
    }

    selected = st.radio(
        "Othello View",
        options=options,
        format_func=lambda k: labels[k],
        horizontal=True,
        label_visibility="collapsed",
        key=radio_key,
    )
    st.session_state["oth_view"] = selected

    if selected == "Solo":
        render_solo_othello(player, data)
    elif selected == "Match":
        render_match_othello(player, data)
    else:
        render_othello_leaderboard(player, data)


if __name__ == "__main__":
    st.set_page_config(page_title="Othello | Family Puzzle Box", page_icon="⚫", layout="centered")
    render_othello()
