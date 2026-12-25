import json
import os
import random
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

GRID_SIZE = 5


def _neighbors(r: int, c: int) -> list[tuple[int, int]]:
    coords = [(r, c)]
    for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        nr, nc = r + dr, c + dc
        if 0 <= nr < GRID_SIZE and 0 <= nc < GRID_SIZE:
            coords.append((nr, nc))
    return coords


def apply_toggle(board: list[list[bool]], r: int, c: int) -> list[list[bool]]:
    new_board = [row[:] for row in board]
    for nr, nc in _neighbors(r, c):
        new_board[nr][nc] = not new_board[nr][nc]
    return new_board


def generate_solvable_board(min_toggles: int = 4, max_toggles: int = 8) -> list[list[bool]]:
    board = [[False for _ in range(GRID_SIZE)] for _ in range(GRID_SIZE)]
    num_toggles = random.randint(min_toggles, max_toggles)
    for _ in range(num_toggles):
        r = random.randrange(GRID_SIZE)
        c = random.randrange(GRID_SIZE)
        board = apply_toggle(board, r, c)
    if all(not cell for row in board for cell in row):
        board = apply_toggle(board, 2, 2)
    return board


def is_board_cleared(board: list[list[bool]]) -> bool:
    return all(not cell for row in board for cell in row)


def count_lit(board: list[list[bool]]) -> int:
    return sum(1 for row in board for cell in row if cell)


def _new_game_state() -> dict:
    start = generate_solvable_board()
    return {
        "initial": [row[:] for row in start],
        "board": [row[:] for row in start],
        "moves": 0,
        "last_move": None,
        "won": False,
        "saved": False,
    }


def render_lights_out_leaderboard(player: str, data: dict) -> None:
    st.markdown("**🏆 Lights Out Leaderboard**")
    lo_rows = [r for r in data.get("results", []) if r.get("game") == "lights_out" and r.get("won")]
    if not lo_rows:
        st.caption("No Lights Out boards cleared yet.")
        return

    stats: dict[str, dict] = {}
    for r in lo_rows:
        p = r.get("player") or player
        stats.setdefault(p, {"Wins": 0, "Best Moves": None, "Total Moves": 0})
        stats[p]["Wins"] += 1
        m = r.get("moves", 0)
        stats[p]["Total Moves"] += m
        if stats[p]["Best Moves"] is None or m < stats[p]["Best Moves"]:
            stats[p]["Best Moves"] = m

    rows = []
    for p, s in stats.items():
        avg_moves = round(s["Total Moves"] / s["Wins"], 1) if s["Wins"] else 0
        rows.append(
            {
                "Player": p,
                "Fewest Moves": s["Best Moves"],
                "Avg Moves": avg_moves,
                "Cleared": s["Wins"],
            }
        )
    rows.sort(key=lambda x: (x["Fewest Moves"], x["Avg Moves"], -x["Cleared"]))
    st.dataframe(rows, use_container_width=True, hide_index=True)


def render_lights_out(player: str | None = None) -> None:
    data = load_data()
    if player is None:
        player = "Guest"

    game_key = f"lo_game_{player}"
    if game_key not in st.session_state:
        st.session_state[game_key] = _new_game_state()

    game = st.session_state[game_key]

    tab_play, tab_lb = st.tabs(["💡 Play", "🏆 Ranks"])

    with tab_play:
        c1, c2, c3 = st.columns(3)
        c1.markdown(f"**Moves:** `{game['moves']}`")
        c2.markdown(f"**Lit:** `{count_lit(game['board'])}`")
        if c3.button("🔄 New", key=f"lo_new_{player}", use_container_width=True):
            st.session_state[game_key] = _new_game_state()
            st.rerun()

        if game.get("last_move"):
            lr, lc = game["last_move"]
            st.caption(
                f"Last toggle: **R{lr + 1}, C{lc + 1}** · "
                "Tap any square to flip it + neighbors. Turn all 🟡 off!"
            )
        else:
            st.caption("Tap any square to flip it + up/down/left/right neighbors. Turn all 🟡 off!")

        if game["won"]:
            st.success(f"🎉 All lights out in **{game['moves']}** moves!")
            if st.button("Play Another Board", key=f"lo_again_{player}", type="primary", use_container_width=True):
                st.session_state[game_key] = _new_game_state()
                st.rerun()
        else:
            for r in range(GRID_SIZE):
                cols = st.columns(GRID_SIZE)
                for c in range(GRID_SIZE):
                    lit = game["board"][r][c]
                    is_last = game.get("last_move") == (r, c)
                    icon = ("✨" if is_last else "🟡") if lit else ("🔹" if is_last else "⬛")
                    if cols[c].button(
                        icon,
                        key=f"lo_cell_{player}_{r}_{c}",
                        use_container_width=True,
                    ):
                        game["board"] = apply_toggle(game["board"], r, c)
                        game["last_move"] = (r, c)
                        game["moves"] += 1
                        if is_board_cleared(game["board"]) and not game["won"]:
                            game["won"] = True
                            if not game["saved"]:
                                latest_data = load_data()
                                latest_data.setdefault("results", []).append(
                                    {
                                        "game": "lights_out",
                                        "mode": "solo",
                                        "player": player,
                                        "won": True,
                                        "moves": game["moves"],
                                        "date": str(date.today()),
                                    }
                                )
                                save_data(latest_data)
                                game["saved"] = True
                                data = latest_data
                        st.rerun()

        if st.button("↩ Reset This Board", key=f"lo_reset_{player}", use_container_width=True):
            game["board"] = [row[:] for row in game["initial"]]
            game["moves"] = 0
            game["last_move"] = None
            game["won"] = False
            game["saved"] = False
            st.rerun()

    with tab_lb:
        render_lights_out_leaderboard(player, data)


if __name__ == "__main__":
    st.set_page_config(page_title="Lights Out | Family Puzzle Box", page_icon="💡", layout="centered")
    render_lights_out()
