import json
import os
import random
import time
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
            "sudoku_challenges": [],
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

SIZE = 6
BOX_ROWS = 2
BOX_COLS = 3

DIFF_EASY = "easy"
DIFF_MEDIUM = "medium"
DIFF_HARD = "hard"

DIFFICULTY_LABELS = {
    DIFF_EASY: "🟢 Easy",
    DIFF_MEDIUM: "🟡 Medium",
    DIFF_HARD: "🔴 Hard",
}

CLUE_TARGETS = {
    DIFF_EASY: 23,
    DIFF_MEDIUM: 19,
    DIFF_HARD: 16,
}


def generate_solved_board(seed: int) -> list[list[int]]:
    """Generate a valid 6x6 Sudoku solution using band/stack permutations."""
    rng = random.Random(seed)
    base = [
        [(r * BOX_COLS + r // BOX_ROWS + c) % SIZE + 1 for c in range(SIZE)]
        for r in range(SIZE)
    ]

    # Shuffle rows within each 2-row band, then shuffle bands
    rows: list[int] = []
    bands = [0, 2, 4]
    rng.shuffle(bands)
    for b in bands:
        band_rows = [b, b + 1]
        rng.shuffle(band_rows)
        rows.extend(band_rows)

    # Shuffle columns within each 3-col stack, then shuffle stacks
    cols: list[int] = []
    stacks = [0, 3]
    rng.shuffle(stacks)
    for s in stacks:
        stack_cols = [s, s + 1, s + 2]
        rng.shuffle(stack_cols)
        cols.extend(stack_cols)

    # Relabel digits 1..6
    digits = list(range(1, SIZE + 1))
    rng.shuffle(digits)
    digit_map = {i + 1: digits[i] for i in range(SIZE)}

    return [
        [digit_map[base[r][c]] for c in cols]
        for r in rows
    ]


def generate_puzzle(seed: int, difficulty: str = DIFF_MEDIUM) -> tuple[list[list[int]], list[list[int]]]:
    """Return (solution, puzzle) with symmetric clue removal."""
    solution = generate_solved_board(seed)
    puzzle = [row[:] for row in solution]

    rng = random.Random(seed ^ 0x5F3759DF)
    target_clues = CLUE_TARGETS.get(difficulty, CLUE_TARGETS[DIFF_MEDIUM])
    cells = [(r, c) for r in range(SIZE) for c in range(SIZE)]
    rng.shuffle(cells)

    clues = SIZE * SIZE
    visited: set[tuple[int, int]] = set()
    for r, c in cells:
        if clues <= target_clues:
            break
        mirror = (SIZE - 1 - r, SIZE - 1 - c)
        pair = [(r, c)] if mirror == (r, c) else [(r, c), mirror]
        if any(pos in visited for pos in pair):
            continue
        for pr, pc in pair:
            visited.add((pr, pc))
            if puzzle[pr][pc] != 0:
                puzzle[pr][pc] = 0
                clues -= 1

    return solution, puzzle


def find_conflicts(board: list[list[int]]) -> set[tuple[int, int]]:
    """Return coordinates of cells that duplicate a digit in row, col, or 2x3 box."""
    conflicts: set[tuple[int, int]] = set()

    for r in range(SIZE):
        seen: dict[int, list[tuple[int, int]]] = {}
        for c in range(SIZE):
            v = board[r][c]
            if v:
                seen.setdefault(v, []).append((r, c))
        for coords in seen.values():
            if len(coords) > 1:
                conflicts.update(coords)

    for c in range(SIZE):
        seen = {}
        for r in range(SIZE):
            v = board[r][c]
            if v:
                seen.setdefault(v, []).append((r, c))
        for coords in seen.values():
            if len(coords) > 1:
                conflicts.update(coords)

    for br in range(0, SIZE, BOX_ROWS):
        for bc in range(0, SIZE, BOX_COLS):
            seen = {}
            for r in range(br, br + BOX_ROWS):
                for c in range(bc, bc + BOX_COLS):
                    v = board[r][c]
                    if v:
                        seen.setdefault(v, []).append((r, c))
            for coords in seen.values():
                if len(coords) > 1:
                    conflicts.update(coords)

    return conflicts


def is_solved(board: list[list[int]], solution: list[list[int]]) -> bool:
    return all(board[r][c] == solution[r][c] for r in range(SIZE) for c in range(SIZE))


def _format_duration(seconds: float) -> str:
    secs = max(0, int(round(seconds)))
    mins, rem = divmod(secs, 60)
    return f"{mins}:{rem:02d}"


def _new_sudoku_state(seed: int | None = None, difficulty: str = DIFF_MEDIUM) -> dict:
    if seed is None:
        seed = random.randint(10000, 999999)
    solution, puzzle = generate_puzzle(seed, difficulty=difficulty)
    given = [[puzzle[r][c] != 0 for c in range(SIZE)] for r in range(SIZE)]
    return {
        "seed": seed,
        "difficulty": difficulty,
        "solution": solution,
        "initial": [row[:] for row in puzzle],
        "board": [row[:] for row in puzzle],
        "given": given,
        "notes": {},          # "r,c": [1, 2, ...]
        "notes_mode": False,
        "selected": None,     # [r, c]
        "last_move": None,    # [r, c, val]
        "hints_used": 0,
        "start_ts": time.time(),
        "end_ts": None,
        "status": "playing",  # playing | solved
        "saved": False,
    }


def _inject_sudoku_style() -> None:
    st.markdown(
        """
        <style>
        .block-container {
            max-width: 560px !important;
            padding-top: 1.4rem !important;
            padding-bottom: 2.5rem !important;
        }
        div[data-testid="stHorizontalBlock"] {
            flex-wrap: nowrap !important;
            gap: 0.22rem !important;
        }
        div[data-testid="stHorizontalBlock"] > div {
            min-width: 0 !important;
            flex: 1 1 0 !important;
        }
        div[data-testid="stHorizontalBlock"] button {
            min-height: 2.85rem !important;
            padding: 0.15rem 0.05rem !important;
            border-radius: 8px !important;
        }
        div[data-testid="stHorizontalBlock"] button p {
            font-size: 0.95rem !important;
            font-weight: 700 !important;
            line-height: 1.05 !important;
            margin: 0 !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _render_sudoku_board_ui(game: dict, key_prefix: str) -> None:
    _inject_sudoku_style()

    board = game["board"]
    given = game["given"]
    notes = game.setdefault("notes", {})
    conflicts = find_conflicts(board)
    filled = sum(1 for r in range(SIZE) for c in range(SIZE) if board[r][c] != 0)
    elapsed = (game["end_ts"] or time.time()) - game["start_ts"]

    s1, s2, s3 = st.columns(3)
    s1.markdown(f"**🧩 {filled}/{SIZE * SIZE}**")
    s2.markdown(f"**⚠️ {len(conflicts)}** clash")
    s3.markdown(f"**⏱️ {_format_duration(elapsed)}**")

    if game["status"] == "solved":
        st.success(
            f"🎉 Solved in **{_format_duration(elapsed)}** "
            f"({DIFFICULTY_LABELS.get(game.get('difficulty', DIFF_MEDIUM), DIFF_MEDIUM)} · "
            f"{game['hints_used']} hints)!"
        )
        return

    # Status / last-move callout
    if game.get("last_move"):
        lr, lc, lval = game["last_move"]
        val_txt = "erased" if lval == 0 else f"set **{lval}**"
        st.caption(f"Last edit: {val_txt} at **R{lr + 1}, C{lc + 1}** · 2×3 boxes apply.")
    else:
        st.caption("Tap a cell, then tap **1–6** below. Rows, cols & 2×3 boxes need 1–6.")

    # Grid (6x6)
    selected = tuple(game["selected"]) if game.get("selected") else None
    for r in range(SIZE):
        if r in (2, 4):
            st.markdown("<div style='height:0.35rem;'></div>", unsafe_allow_html=True)
        cols = st.columns(SIZE)
        for c in range(SIZE):
            if c == 3:
                pass
            val = board[r][c]
            is_given = given[r][c]
            is_sel = selected == (r, c)
            is_conflict = (r, c) in conflicts

            if val != 0:
                label = f"[{val}]" if is_given else ("!" if is_conflict and False else f"{val}")
                if is_conflict and not is_given:
                    label = f"{val}!"
            else:
                n_list = notes.get(f"{r},{c}", [])
                label = "".join(str(x) for x in n_list[:3]) if n_list else "·"

            btn_type = "primary" if is_sel else "secondary"
            if cols[c].button(
                label,
                key=f"{key_prefix}_cell_{r}_{c}",
                use_container_width=True,
                type=btn_type,
            ):
                game["selected"] = [r, c]
                st.rerun()

    # Keypad + Notes toggle + Hint + Reset
    notes_mode = bool(game.get("notes_mode", False))
    k_cols = st.columns(7)
    for n in range(1, SIZE + 1):
        if k_cols[n - 1].button(str(n), key=f"{key_prefix}_num_{n}", use_container_width=True):
            if game.get("selected"):
                sr, sc = game["selected"]
                if not given[sr][sc]:
                    if notes_mode:
                        key = f"{sr},{sc}"
                        cur = set(notes.get(key, []))
                        if n in cur:
                            cur.remove(n)
                        else:
                            cur.add(n)
                        notes[key] = sorted(cur)
                        board[sr][sc] = 0
                    else:
                        board[sr][sc] = n
                        notes.pop(f"{sr},{sc}", None)
                        game["last_move"] = [sr, sc, n]
                    if is_solved(board, game["solution"]):
                        game["status"] = "solved"
                        game["end_ts"] = time.time()
                    st.rerun()

    if k_cols[6].button("⌫", key=f"{key_prefix}_erase", use_container_width=True):
        if game.get("selected"):
            sr, sc = game["selected"]
            if not given[sr][sc]:
                board[sr][sc] = 0
                notes.pop(f"{sr},{sc}", None)
                game["last_move"] = [sr, sc, 0]
                st.rerun()

    a1, a2, a3 = st.columns(3)
    notes_label = "✏️ Notes: ON" if notes_mode else "✏️ Notes: OFF"
    if a1.button(notes_label, key=f"{key_prefix}_notes_btn", use_container_width=True):
        game["notes_mode"] = not notes_mode
        st.rerun()

    if a2.button("💡 Hint", key=f"{key_prefix}_hint_btn", use_container_width=True):
        candidates = [
            (r, c)
            for r in range(SIZE)
            for c in range(SIZE)
            if not given[r][c] and board[r][c] != game["solution"][r][c]
        ]
        if candidates:
            hr, hc = game["selected"] if (
                game.get("selected")
                and tuple(game["selected"]) in candidates
            ) else random.choice(candidates)
            sol_val = game["solution"][hr][hc]
            board[hr][hc] = sol_val
            given[hr][hc] = True
            notes.pop(f"{hr},{hc}", None)
            game["selected"] = [hr, hc]
            game["last_move"] = [hr, hc, sol_val]
            game["hints_used"] += 1
            if is_solved(board, game["solution"]):
                game["status"] = "solved"
                game["end_ts"] = time.time()
            st.rerun()

    if a3.button("↩ Reset", key=f"{key_prefix}_reset_btn", use_container_width=True):
        game["board"] = [row[:] for row in game["initial"]]
        game["given"] = [[game["initial"][r][c] != 0 for c in range(SIZE)] for r in range(SIZE)]
        game["notes"] = {}
        game["selected"] = None
        game["last_move"] = None
        game["hints_used"] = 0
        game["start_ts"] = time.time()
        game["end_ts"] = None
        game["status"] = "playing"
        game["saved"] = False
        st.rerun()


def render_solo_sudoku(player: str, data: dict) -> None:
    diff_key = f"sdk_solo_diff_{player}"
    selected_diff = st.session_state.get(diff_key, DIFF_EASY)

    diff_choice = st.radio(
        "Difficulty",
        options=[DIFF_EASY, DIFF_MEDIUM, DIFF_HARD],
        format_func=lambda d: DIFFICULTY_LABELS[d],
        index=[DIFF_EASY, DIFF_MEDIUM, DIFF_HARD].index(selected_diff),
        horizontal=True,
        key=f"sdk_solo_diff_radio_{player}",
        label_visibility="collapsed",
    )

    game_key = f"sdk_solo_{player}"
    if diff_choice != selected_diff or game_key not in st.session_state:
        st.session_state[diff_key] = diff_choice
        st.session_state[game_key] = _new_sudoku_state(difficulty=diff_choice)
        if diff_choice != selected_diff:
            st.rerun()

    game = st.session_state[game_key]

    top_l, top_r = st.columns(2)
    top_l.caption(f"Deal **#{game['seed']}** · {DIFFICULTY_LABELS[game.get('difficulty', DIFF_EASY)]}")
    if top_r.button("🔄 New Puzzle", key=f"sdk_solo_new_{player}", use_container_width=True):
        st.session_state[game_key] = _new_sudoku_state(difficulty=diff_choice)
        st.rerun()

    _render_sudoku_board_ui(game, key_prefix=f"sdk_solo_{player}")

    if game["status"] == "solved" and not game["saved"]:
        elapsed = round((game["end_ts"] or time.time()) - game["start_ts"], 1)
        latest_data = load_data()
        latest_data.setdefault("results", []).append(
            {
                "game": "sudoku",
                "mode": "solo",
                "difficulty": game.get("difficulty", DIFF_EASY),
                "player": player,
                "opponent": "Solo",
                "won": True,
                "seconds": elapsed,
                "hints": game["hints_used"],
                "date": str(date.today()),
            }
        )
        save_data(latest_data)
        game["saved"] = True
        data.clear()
        data.update(latest_data)
        st.rerun()


def render_race_sudoku(player: str, data: dict) -> None:
    challenges = data.setdefault("sudoku_challenges", [])

    incoming = [
        c for c in challenges
        if c["opponent"] == player and c["status"] == "pending_opponent"
    ]
    if incoming:
        st.markdown("**⚔️ Incoming Sudoku Races**")
        for ch in incoming:
            diff = ch.get("difficulty", DIFF_MEDIUM)
            c_l, c_r = st.columns([2, 1])
            c_l.markdown(
                f"From **{ch['creator']}** · {DIFFICULTY_LABELS.get(diff, diff)} · "
                f"Deal **#{ch['seed']}** ({_format_duration(ch['creator_seconds'])})"
            )
            if c_r.button("Race!", key=f"sdk_accept_{ch['id']}", type="primary", use_container_width=True):
                board_key = f"sdk_ch_board_{ch['id']}_{player}"
                st.session_state.pop(board_key, None)
                st.session_state[f"sdk_active_ch_{player}"] = ch["id"]
                st.rerun()
        st.divider()

    active_ch_id = st.session_state.get(f"sdk_active_ch_{player}")
    if active_ch_id:
        ch = next((c for c in challenges if c["id"] == active_ch_id), None)
        if ch:
            role = "creator" if ch["creator"] == player else "opponent"
            other = ch["opponent"] if role == "creator" else ch["creator"]
            diff = ch.get("difficulty", DIFF_MEDIUM)
            st.markdown(
                f"**⚔️ Seeded Race vs {other} · Deal #{ch['seed']}** "
                f"({DIFFICULTY_LABELS.get(diff, diff)})"
            )

            board_key = f"sdk_ch_board_{ch['id']}_{player}"
            if board_key not in st.session_state:
                st.session_state[board_key] = _new_sudoku_state(seed=ch["seed"], difficulty=diff)

            game = st.session_state[board_key]
            _render_sudoku_board_ui(game, key_prefix=board_key)

            if game["status"] == "solved" and not game["saved"]:
                elapsed = round((game["end_ts"] or time.time()) - game["start_ts"], 1)
                latest_data = load_data()
                latest_ch = next(
                    (c for c in latest_data.get("sudoku_challenges", []) if c["id"] == ch["id"]),
                    None,
                )
                if latest_ch is not None:
                    if role == "creator":
                        latest_ch["creator_seconds"] = elapsed
                        latest_ch["creator_hints"] = game["hints_used"]
                        latest_ch["status"] = "pending_opponent"
                        save_data(latest_data)
                        game["saved"] = True
                        data.clear()
                        data.update(latest_data)
                        st.success(f"Time locked in ({_format_duration(elapsed)})! Waiting on **{other}**.")
                    else:
                        latest_ch["opponent_seconds"] = elapsed
                        latest_ch["opponent_hints"] = game["hints_used"]
                        latest_ch["status"] = "completed"

                        penalty = 0 if diff == DIFF_EASY else (15 if diff == DIFF_HARD else 8)
                        c_adj = latest_ch["creator_seconds"] + latest_ch.get("creator_hints", 0) * penalty
                        o_adj = latest_ch["opponent_seconds"] + latest_ch.get("opponent_hints", 0) * penalty
                        creator_won = c_adj <= o_adj

                        latest_data.setdefault("results", []).extend(
                            [
                                {
                                    "game": "sudoku",
                                    "mode": "challenge",
                                    "difficulty": diff,
                                    "player": latest_ch["creator"],
                                    "opponent": latest_ch["opponent"],
                                    "won": creator_won,
                                    "seconds": latest_ch["creator_seconds"],
                                    "date": str(date.today()),
                                },
                                {
                                    "game": "sudoku",
                                    "mode": "challenge",
                                    "difficulty": diff,
                                    "player": latest_ch["opponent"],
                                    "opponent": latest_ch["creator"],
                                    "won": not creator_won,
                                    "seconds": latest_ch["opponent_seconds"],
                                    "date": str(date.today()),
                                },
                            ]
                        )
                        save_data(latest_data)
                        game["saved"] = True
                        data.clear()
                        data.update(latest_data)
                        winner_name = latest_ch["creator"] if creator_won else latest_ch["opponent"]
                        st.success(
                            f"🏆 **{winner_name}** wins! "
                            f"({latest_ch['creator']}: {_format_duration(latest_ch['creator_seconds'])} vs "
                            f"{latest_ch['opponent']}: {_format_duration(latest_ch['opponent_seconds'])})"
                        )

            if st.button("Close Race Board", key=f"sdk_close_ch_{player}", use_container_width=True):
                latest_data = load_data()
                latest_ch = next(
                    (c for c in latest_data.get("sudoku_challenges", []) if c["id"] == ch["id"]),
                    None,
                )
                if latest_ch is not None and latest_ch.get("status") == "creating":
                    latest_data["sudoku_challenges"] = [
                        c for c in latest_data["sudoku_challenges"] if c["id"] != ch["id"]
                    ]
                    save_data(latest_data)
                    data.clear()
                    data.update(latest_data)
                st.session_state.pop(board_key, None)
                st.session_state.pop(f"sdk_active_ch_{player}", None)
                st.rerun()
            return

    st.markdown("**➕ Challenge Someone to the Same Puzzle**")
    other_players = sorted([p for p in data.get("players", {}) if p != player])
    if not other_players:
        st.info("Once another player joins, you can race them on the exact same 6×6 board.")
    else:
        opp = st.selectbox("Race against:", other_players, key=f"sdk_new_opp_{player}")
        diff_choice = st.selectbox(
            "Difficulty:",
            [DIFF_EASY, DIFF_MEDIUM, DIFF_HARD],
            index=1,
            format_func=lambda d: DIFFICULTY_LABELS[d],
            key=f"sdk_ch_diff_{player}",
        )
        if st.button(
            f"Play Seeded Puzzle & Send to {opp}",
            key=f"sdk_start_ch_{player}",
            type="primary",
            use_container_width=True,
        ):
            new_ch = {
                "id": str(uuid.uuid4())[:8],
                "seed": random.randint(10000, 999999),
                "difficulty": diff_choice,
                "creator": player,
                "opponent": opp,
                "status": "creating",
                "created": str(date.today()),
            }
            latest_data = load_data()
            latest_data.setdefault("sudoku_challenges", []).append(new_ch)
            save_data(latest_data)
            data.clear()
            data.update(latest_data)
            board_key = f"sdk_ch_board_{new_ch['id']}_{player}"
            st.session_state.pop(board_key, None)
            st.session_state[f"sdk_active_ch_{player}"] = new_ch["id"]
            st.rerun()


def render_sudoku_leaderboard(player: str, data: dict | None = None) -> None:
    st.markdown("**🏆 Sudoku Leaderboard**")
    fresh_data = load_data() if data is None else data
    rows = [r for r in fresh_data.get("results", []) if r.get("game") == "sudoku"]
    if not rows:
        st.caption("No completed Sudoku puzzles yet.")
        return

    stats: dict[str, dict] = {}
    for r in rows:
        p = r.get("player") or player
        stats.setdefault(p, {"Clears": 0, "Race Wins": 0, "BestSec": None})
        if r.get("won"):
            stats[p]["Clears"] += 1
            if r.get("mode") == "challenge":
                stats[p]["Race Wins"] += 1
        sec = r.get("seconds")
        if isinstance(sec, (int, float)):
            if stats[p]["BestSec"] is None or sec < stats[p]["BestSec"]:
                stats[p]["BestSec"] = sec

    entries = []
    for p, s in stats.items():
        best_sec = s["BestSec"]
        entries.append(
            (
                -s["Clears"],
                best_sec if best_sec is not None else float("inf"),
                {
                    "Player": p,
                    "Clears": s["Clears"],
                    "Race Wins": s["Race Wins"],
                    "Best Time": _format_duration(best_sec) if best_sec is not None else "—",
                },
            )
        )
    entries.sort(key=lambda item: (item[0], item[1]))
    st.dataframe([item[2] for item in entries], use_container_width=True, hide_index=True)


def render_sudoku(player: str | None = None) -> None:
    data = load_data()
    if player is None:
        player = "Guest"

    pending_count = sum(
        1 for c in data.get("sudoku_challenges", [])
        if c["opponent"] == player and c["status"] == "pending_opponent"
    )
    badge = f" ({pending_count})" if pending_count else ""

    tab_solo, tab_race, tab_lb = st.tabs(
        ["🎯 Solo", f"⚔️ Race{badge}", "🏆 Ranks"]
    )

    with tab_solo:
        render_solo_sudoku(player, data)

    with tab_race:
        render_race_sudoku(player, data)

    with tab_lb:
        render_sudoku_leaderboard(player, load_data())


if __name__ == "__main__":
    st.set_page_config(page_title="6×6 Sudoku | Puzzle Box", page_icon="🧩", layout="centered")
    render_sudoku()
