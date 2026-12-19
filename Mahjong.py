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

GRID_ROWS = 8
GRID_COLS = 6

DIFF_EASY = "easy"
DIFF_MEDIUM = "medium"
DIFF_HARD = "hard"

DIFFICULTY_LABELS = {
    DIFF_EASY: "🟢 Easy (Shape Match)",
    DIFF_MEDIUM: "🟡 Medium (Shape + #)",
    DIFF_HARD: "🔴 Hard (Strict + Penalties)",
}

IDENTICAL_TILES = [
    ("🀄", "Red Dragon", "dragon"),
    ("🟩", "Green Dragon", "dragon"),
    ("⬜", "White Dragon", "dragon"),
    ("🌪️", "East Wind", "wind"),
    ("🌊", "South Wind", "wind"),
    ("🍃", "West Wind", "wind"),
    ("❄️", "North Wind", "wind"),
    ("🎋1", "1 Bamboo", "bamboo"),
    ("🎋2", "2 Bamboo", "bamboo"),
    ("🎋3", "3 Bamboo", "bamboo"),
    ("🎋4", "4 Bamboo", "bamboo"),
    ("🎋5", "5 Bamboo", "bamboo"),
    ("🔴1", "1 Dot", "dot"),
    ("🔴2", "2 Dot", "dot"),
    ("🔴3", "3 Dot", "dot"),
    ("🔴4", "4 Dot", "dot"),
    ("🔴5", "5 Dot", "dot"),
    ("🔷1", "1 Char", "char"),
    ("🔷2", "2 Char", "char"),
    ("🔷3", "3 Char", "char"),
]

SEASON_TILES = [
    ("🌸", "Spring"),
    ("☀️", "Summer"),
    ("🍂", "Autumn"),
    ("⛄", "Winter"),
]

FLOWER_TILES = [
    ("🌺", "Plum"),
    ("🌻", "Orchid"),
    ("🌼", "Chrysanthemum"),
    ("🌷", "Bamboo Flower"),
]


def _base_suit(sym: str, suit_family: str) -> str:
    if suit_family in ("bamboo", "dot", "char"):
        return suit_family
    return sym


def _pyramid_coords() -> list[tuple[int, int, int]]:
    coords: list[tuple[int, int, int]] = []

    for r in range(GRID_ROWS):
        cols = range(1, 5) if r in (0, 7) else range(0, 6)
        for c in cols:
            coords.append((0, r, c))

    for r in range(2, 6):
        for c in range(2, 4):
            coords.append((1, r, c))

    for r in range(3, 5):
        for c in range(2, 4):
            coords.append((2, r, c))

    return coords


def is_tile_free(tile: dict, active_tiles: list[dict]) -> bool:
    layer, r, c = tile["layer"], tile["r"], tile["c"]

    has_above = False
    has_left = False
    has_right = False

    for other in active_tiles:
        if other["id"] == tile["id"]:
            continue
        if other["layer"] > layer and other["r"] == r and other["c"] == c:
            has_above = True
            break
        if other["layer"] == layer and other["r"] == r:
            if other["c"] == c - 1:
                has_left = True
            elif other["c"] == c + 1:
                has_right = True

    if has_above:
        return False
    return not (has_left and has_right)


def tiles_match(t1: dict, t2: dict, difficulty: str = DIFF_MEDIUM) -> bool:
    if t1["id"] == t2["id"]:
        return False
    if difficulty == DIFF_EASY:
        return t1.get("suit_group", t1["group"]) == t2.get("suit_group", t2["group"])
    return t1["group"] == t2["group"]


def _build_pair_deck(
    rng: random.Random,
    num_pairs: int,
    difficulty: str = DIFF_MEDIUM,
) -> list[tuple[dict, dict]]:
    pairs: list[tuple[dict, dict]] = []

    s_pick = rng.sample(SEASON_TILES, 2)
    pairs.append(
        (
            {"sym": s_pick[0][0], "name": s_pick[0][1], "group": "SEASON", "suit_group": "SEASON"},
            {"sym": s_pick[1][0], "name": s_pick[1][1], "group": "SEASON", "suit_group": "SEASON"},
        )
    )

    f_pick = rng.sample(FLOWER_TILES, 2)
    pairs.append(
        (
            {"sym": f_pick[0][0], "name": f_pick[0][1], "group": "FLOWER", "suit_group": "FLOWER"},
            {"sym": f_pick[1][0], "name": f_pick[1][1], "group": "FLOWER", "suit_group": "FLOWER"},
        )
    )

    pool = list(IDENTICAL_TILES)
    if difficulty == DIFF_EASY:
        # Favor distinct suits so Easy feels distinct from rank-matching
        pool = [t for t in pool if t[2] in ("dragon", "wind", "bamboo", "dot", "char")]

    pair_pool: list[tuple[str, str, str]] = []
    for sym, name, family in pool:
        pair_pool.append((sym, name, family))
        pair_pool.append((sym, name, family))

    needed = max(0, num_pairs - len(pairs))
    chosen_std = rng.sample(pair_pool, min(needed, len(pair_pool)))
    for sym, name, family in chosen_std:
        suit_group = f"SUIT_{_base_suit(sym, family)}"
        pairs.append(
            (
                {"sym": sym, "name": name, "group": f"STD_{sym}", "suit_group": suit_group},
                {"sym": sym, "name": name, "group": f"STD_{sym}", "suit_group": suit_group},
            )
        )

    while len(pairs) < num_pairs:
        sym, name, family = rng.choice(pool)
        suit_group = f"SUIT_{_base_suit(sym, family)}"
        pairs.append(
            (
                {"sym": sym, "name": name, "group": f"STD_{sym}", "suit_group": suit_group},
                {"sym": sym, "name": name, "group": f"STD_{sym}", "suit_group": suit_group},
            )
        )

    rng.shuffle(pairs)
    return pairs[:num_pairs]


def generate_solvable_board(seed: int, difficulty: str = DIFF_MEDIUM) -> list[dict]:
    coords = _pyramid_coords()
    num_tiles = len(coords)

    for attempt in range(30):
        rng = random.Random(seed + attempt * 7919)
        deck_pairs = _build_pair_deck(rng, num_tiles // 2, difficulty=difficulty)

        slots = [
            {"id": idx, "layer": l, "r": r, "c": c}
            for idx, (l, r, c) in enumerate(coords)
        ]
        remaining = list(slots)
        peel_steps: list[tuple[int, int]] = []
        ok = True

        while remaining:
            free_now = [t for t in remaining if is_tile_free(t, remaining)]
            if len(free_now) < 2:
                ok = False
                break

            rng.shuffle(free_now)
            picked = None
            for i in range(len(free_now)):
                for j in range(i + 1, len(free_now)):
                    a, b = free_now[i], free_now[j]
                    after = [t for t in remaining if t["id"] not in (a["id"], b["id"])]
                    if not after:
                        picked = (a, b)
                        break
                    after_free = [t for t in after if is_tile_free(t, after)]
                    if len(after_free) >= 2:
                        picked = (a, b)
                        break
                if picked:
                    break

            if not picked:
                picked = (free_now[0], free_now[1])

            peel_steps.append((picked[0]["id"], picked[1]["id"]))
            used_ids = {picked[0]["id"], picked[1]["id"]}
            remaining = [t for t in remaining if t["id"] not in used_ids]

        if ok and len(peel_steps) == len(deck_pairs):
            assigned: dict[int, dict] = {}
            for (id_a, id_b), (tile_a, tile_b) in zip(peel_steps, deck_pairs):
                assigned[id_a] = tile_a
                assigned[id_b] = tile_b

            return [
                {
                    "id": s["id"],
                    "layer": s["layer"],
                    "r": s["r"],
                    "c": s["c"],
                    "sym": assigned[s["id"]]["sym"],
                    "name": assigned[s["id"]]["name"],
                    "group": assigned[s["id"]]["group"],
                    "suit_group": assigned[s["id"]]["suit_group"],
                    "removed": False,
                }
                for s in slots
            ]

    fallback_rng = random.Random(seed)
    fallback_pairs = _build_pair_deck(fallback_rng, num_tiles // 2, difficulty=difficulty)
    flat_faces = [tile for pair in fallback_pairs for tile in pair]
    fallback_rng.shuffle(flat_faces)
    return [
        {
            "id": idx,
            "layer": l,
            "r": r,
            "c": c,
            "sym": flat_faces[idx]["sym"],
            "name": flat_faces[idx]["name"],
            "group": flat_faces[idx]["group"],
            "suit_group": flat_faces[idx]["suit_group"],
            "removed": False,
        }
        for idx, (l, r, c) in enumerate(coords)
    ]


def find_available_moves(tiles: list[dict], difficulty: str = DIFF_MEDIUM) -> list[tuple[dict, dict]]:
    active = [t for t in tiles if not t["removed"]]
    free = [t for t in active if is_tile_free(t, active)]
    moves: list[tuple[dict, dict]] = []
    for i in range(len(free)):
        for j in range(i + 1, len(free)):
            if tiles_match(free[i], free[j], difficulty=difficulty):
                moves.append((free[i], free[j]))
    return moves


def shuffle_remaining_tiles(tiles: list[dict], difficulty: str = DIFF_MEDIUM) -> list[dict]:
    active = [t for t in tiles if not t["removed"]]
    if len(active) < 2:
        return tiles

    faces = [
        {
            "sym": t["sym"],
            "name": t["name"],
            "group": t["group"],
            "suit_group": t.get("suit_group", t["group"]),
        }
        for t in active
    ]
    for _ in range(40):
        random.shuffle(faces)
        for t, face in zip(active, faces):
            t["sym"] = face["sym"]
            t["name"] = face["name"]
            t["group"] = face["group"]
            t["suit_group"] = face["suit_group"]
        if find_available_moves(tiles, difficulty=difficulty):
            break
    return tiles


def _new_game_state(seed: int | None = None, difficulty: str = DIFF_MEDIUM) -> dict:
    if seed is None:
        seed = random.randint(10000, 999999)
    return {
        "seed": seed,
        "difficulty": difficulty,
        "tiles": generate_solvable_board(seed, difficulty=difficulty),
        "selected_id": None,
        "hint_ids": [],
        "hints_used": 0,
        "shuffles_used": 0,
        "start_ts": time.time(),
        "end_ts": None,
        "status": "playing",
        "saved": False,
    }


def _format_duration(seconds: float) -> str:
    secs = max(0, int(round(seconds)))
    mins, rem = divmod(secs, 60)
    return f"{mins}:{rem:02d}"


def _inject_mahjong_style() -> None:
    st.markdown(
        """
        <style>
        div[data-testid="stHorizontalBlock"] button {
            min-height: 2.55rem !important;
            padding: 0.22rem 0.08rem !important;
            font-size: 0.80rem !important;
            font-weight: 700 !important;
            line-height: 1.05 !important;
            border-radius: 8px !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _render_board_ui(game: dict, key_prefix: str) -> None:
    _inject_mahjong_style()

    difficulty = game.get("difficulty", DIFF_MEDIUM)
    tiles = game["tiles"]
    active = [t for t in tiles if not t["removed"]]
    free_ids = {t["id"] for t in active if is_tile_free(t, active)}
    moves_left = len(find_available_moves(tiles, difficulty=difficulty))

    elapsed = (game["end_ts"] or time.time()) - game["start_ts"]
    s1, s2, s3 = st.columns(3)
    s1.markdown(f"**🀄 {len(active)}** left")
    s2.markdown(f"**🔓 {moves_left}** pairs")
    s3.markdown(f"**⏱️ {_format_duration(elapsed)}**")

    if game["status"] == "won":
        st.success(
            f"🎉 Board cleared in **{_format_duration(elapsed)}** "
            f"({DIFFICULTY_LABELS.get(difficulty, difficulty)} · "
            f"{game['hints_used']} hints, {game['shuffles_used']} shuffles)!"
        )
        return

    b1, b2, b3 = st.columns(3)
    if b1.button("💡 Hint", key=f"{key_prefix}_hint", use_container_width=True):
        avail = find_available_moves(tiles, difficulty=difficulty)
        if avail:
            pair = avail[0]
            game["hint_ids"] = [pair[0]["id"], pair[1]["id"]]
            game["selected_id"] = pair[0]["id"]
            game["hints_used"] += 1
            st.rerun()
        else:
            st.warning("No open pairs left — tap **🔀 Shuffle**!")

    if b2.button("🔀 Shuffle", key=f"{key_prefix}_shuf", use_container_width=True):
        shuffle_remaining_tiles(tiles, difficulty=difficulty)
        game["selected_id"] = None
        game["hint_ids"] = []
        game["shuffles_used"] += 1
        st.rerun()

    if b3.button("✖️ Clear Sel", key=f"{key_prefix}_clr", use_container_width=True):
        game["selected_id"] = None
        game["hint_ids"] = []
        st.rerun()

    if moves_left == 0 and active:
        st.warning("No matching open pairs right now — tap **🔀 Shuffle** to reshuffle remaining tiles.")

    selected_tile = next((t for t in active if t["id"] == game["selected_id"]), None)
    if selected_tile:
        rule_hint = (
            "matching shape/suit (Easy)"
            if difficulty == DIFF_EASY
            else "exact matching tile (shape + #)"
        )
        st.caption(
            f"Selected: **{selected_tile['sym']} {selected_tile['name']}** — tap its {rule_hint}."
        )
    else:
        if difficulty == DIFF_EASY:
            st.caption("🟢 **Easy:** Match by shape/suit (numbers ignored). Seasons & Flowers match within their group.")
        elif difficulty == DIFF_HARD:
            st.caption("🔴 **Hard:** Exact shape + # required. Hints & shuffles add heavy race penalties.")
        else:
            st.caption("🟡 **Medium:** Exact shape + # required. Seasons 🌸☀️🍂⛄ & Flowers 🌺🌻🌼🌷 match within group.")

    top_cell: dict[tuple[int, int], dict] = {}
    for t in active:
        pos = (t["r"], t["c"])
        if pos not in top_cell or t["layer"] > top_cell[pos]["layer"]:
            top_cell[pos] = t

    # Clean layer markers instead of superscripts that collide with tile digits
    layer_tag = {0: "", 1: "·2", 2: "·3"}
    clicked_id: int | None = None

    for r in range(GRID_ROWS):
        cols = st.columns(GRID_COLS)
        for c in range(GRID_COLS):
            tile = top_cell.get((r, c))
            if tile is None:
                cols[c].button(
                    "·",
                    key=f"{key_prefix}_empty_{r}_{c}",
                    use_container_width=True,
                    disabled=True,
                )
            else:
                tid = tile["id"]
                is_free = tid in free_ids
                is_sel = tid == game["selected_id"]
                is_hint = tid in game["hint_ids"]

                prefix = "✓" if is_sel else ("!" if is_hint else "")
                label = f"{prefix}{tile['sym']}{layer_tag[tile['layer']]}"
                btn_type = "primary" if (is_sel or is_hint) else "secondary"

                if cols[c].button(
                    label,
                    key=f"{key_prefix}_tile_{tid}",
                    use_container_width=True,
                    disabled=not is_free,
                    type=btn_type,
                ):
                    clicked_id = tid

    if clicked_id is not None:
        clicked_tile = next((t for t in active if t["id"] == clicked_id), None)
        if clicked_tile and clicked_tile["id"] in free_ids:
            if game["selected_id"] is None:
                game["selected_id"] = clicked_id
                game["hint_ids"] = []
            elif game["selected_id"] == clicked_id:
                game["selected_id"] = None
                game["hint_ids"] = []
            else:
                first_tile = next((t for t in active if t["id"] == game["selected_id"]), None)
                if first_tile and tiles_match(first_tile, clicked_tile, difficulty=difficulty):
                    first_tile["removed"] = True
                    clicked_tile["removed"] = True
                    game["selected_id"] = None
                    game["hint_ids"] = []
                    if all(t["removed"] for t in tiles):
                        game["status"] = "won"
                        game["end_ts"] = time.time()
                else:
                    game["selected_id"] = clicked_id
                    game["hint_ids"] = []
            st.rerun()


def render_solo_mahjong(player: str, data: dict) -> None:
    diff_key = f"mj_solo_diff_{player}"
    selected_diff = st.session_state.get(diff_key, DIFF_MEDIUM)

    diff_choice = st.radio(
        "Difficulty",
        options=[DIFF_EASY, DIFF_MEDIUM, DIFF_HARD],
        format_func=lambda d: DIFFICULTY_LABELS[d],
        index=[DIFF_EASY, DIFF_MEDIUM, DIFF_HARD].index(selected_diff),
        horizontal=True,
        key=f"mj_solo_diff_radio_{player}",
        label_visibility="collapsed",
    )

    game_key = f"mj_solo_{player}"
    if diff_choice != selected_diff or game_key not in st.session_state:
        st.session_state[diff_key] = diff_choice
        st.session_state[game_key] = _new_game_state(difficulty=diff_choice)
        if diff_choice != selected_diff:
            st.rerun()

    game = st.session_state[game_key]

    top_l, top_r = st.columns(2)
    top_l.caption(f"Deal **#{game['seed']}** · {DIFFICULTY_LABELS[game.get('difficulty', DIFF_MEDIUM)]}")
    if top_r.button("🔄 New Board", key=f"mj_solo_new_{player}", use_container_width=True):
        st.session_state[game_key] = _new_game_state(difficulty=diff_choice)
        st.rerun()

    _render_board_ui(game, key_prefix=f"mj_solo_{player}")

    if game["status"] == "won" and not game["saved"]:
        elapsed = round((game["end_ts"] or time.time()) - game["start_ts"], 1)
        latest_data = load_data()
        latest_data.setdefault("results", []).append(
            {
                "game": "mahjong",
                "mode": "solo",
                "difficulty": game.get("difficulty", DIFF_MEDIUM),
                "player": player,
                "opponent": "Solo",
                "won": True,
                "seconds": elapsed,
                "hints": game["hints_used"],
                "shuffles": game["shuffles_used"],
                "date": str(date.today()),
            }
        )
        save_data(latest_data)
        game["saved"] = True


def render_challenge_mahjong(player: str, data: dict) -> None:
    challenges = data.setdefault("mahjong_challenges", [])

    incoming = [
        c for c in challenges
        if c["opponent"] == player and c["status"] == "pending_opponent"
    ]
    if incoming:
        st.markdown("**⚔️ Incoming Board Races**")
        for ch in incoming:
            diff = ch.get("difficulty", DIFF_MEDIUM)
            c_l, c_r = st.columns([2, 1])
            c_l.markdown(
                f"From **{ch['creator']}** · {DIFFICULTY_LABELS.get(diff, diff)} · "
                f"Deal **#{ch['seed']}** ({_format_duration(ch['creator_seconds'])})"
            )
            if c_r.button("Race!", key=f"mj_accept_{ch['id']}", type="primary", use_container_width=True):
                st.session_state[f"mj_active_ch_{player}"] = ch["id"]
                st.rerun()
        st.divider()

    active_ch_id = st.session_state.get(f"mj_active_ch_{player}")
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

            board_key = f"mj_ch_board_{ch['id']}_{player}"
            if board_key not in st.session_state:
                st.session_state[board_key] = _new_game_state(seed=ch["seed"], difficulty=diff)

            game = st.session_state[board_key]
            _render_board_ui(game, key_prefix=board_key)

            if game["status"] == "won" and not game["saved"]:
                elapsed = round((game["end_ts"] or time.time()) - game["start_ts"], 1)
                latest_data = load_data()
                latest_ch = next(
                    (c for c in latest_data.get("mahjong_challenges", []) if c["id"] == ch["id"]),
                    None,
                )
                if latest_ch is not None:
                    if role == "creator":
                        latest_ch["creator_seconds"] = elapsed
                        latest_ch["creator_hints"] = game["hints_used"]
                        latest_ch["creator_shuffles"] = game["shuffles_used"]
                        latest_ch["status"] = "pending_opponent"
                        save_data(latest_data)
                        game["saved"] = True
                        st.success(f"Time locked in ({_format_duration(elapsed)})! Waiting on **{other}**.")
                    else:
                        latest_ch["opponent_seconds"] = elapsed
                        latest_ch["opponent_hints"] = game["hints_used"]
                        latest_ch["opponent_shuffles"] = game["shuffles_used"]
                        latest_ch["status"] = "completed"

                        penalty_mult = 15 if diff == DIFF_HARD else 5
                        c_adj = latest_ch["creator_seconds"] + (
                            latest_ch["creator_hints"] + latest_ch["creator_shuffles"]
                        ) * penalty_mult
                        o_adj = latest_ch["opponent_seconds"] + (
                            latest_ch["opponent_hints"] + latest_ch["opponent_shuffles"]
                        ) * penalty_mult
                        creator_won = c_adj <= o_adj

                        latest_data.setdefault("results", []).extend(
                            [
                                {
                                    "game": "mahjong",
                                    "mode": "challenge",
                                    "difficulty": diff,
                                    "player": latest_ch["creator"],
                                    "opponent": latest_ch["opponent"],
                                    "won": creator_won,
                                    "seconds": latest_ch["creator_seconds"],
                                    "date": str(date.today()),
                                },
                                {
                                    "game": "mahjong",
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
                        winner_name = latest_ch["creator"] if creator_won else latest_ch["opponent"]
                        st.success(
                            f"🏆 **{winner_name}** wins the race! "
                            f"({latest_ch['creator']}: {_format_duration(latest_ch['creator_seconds'])} vs "
                            f"{latest_ch['opponent']}: {_format_duration(latest_ch['opponent_seconds'])})"
                        )

            if st.button("Close Race Board", key=f"mj_close_ch_{player}", use_container_width=True):
                st.session_state.pop(f"mj_active_ch_{player}", None)
                st.rerun()
            return

    st.markdown("**➕ Challenge Someone to the Same Deal**")
    other_players = sorted([p for p in data["players"] if p != player])
    if not other_players:
        st.info("Once another player joins, you can race them on the exact same tile deal.")
    else:
        opp = st.selectbox("Race against:", other_players, key=f"mj_new_opp_{player}")
        diff_choice = st.selectbox(
            "Difficulty:",
            [DIFF_EASY, DIFF_MEDIUM, DIFF_HARD],
            index=1,
            format_func=lambda d: DIFFICULTY_LABELS[d],
            key=f"mj_ch_diff_{player}",
        )
        if st.button(
            f"Play Seeded Deal & Send to {opp}",
            key=f"mj_start_ch_{player}",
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
            latest_data.setdefault("mahjong_challenges", []).append(new_ch)
            save_data(latest_data)
            st.session_state[f"mj_active_ch_{player}"] = new_ch["id"]
            st.rerun()


def render_mahjong_leaderboard(player: str, data: dict) -> None:
    st.markdown("**🏆 Mahjong Leaderboard**")
    mj_rows = [r for r in data["results"] if r.get("game") == "mahjong"]
    if not mj_rows:
        st.caption("No completed Mahjong boards yet.")
        return

    stats: dict[str, dict] = {}
    for r in mj_rows:
        p = r["player"]
        stats.setdefault(p, {"Clears": 0, "Race Wins": 0, "BestSec": None})
        if r.get("won"):
            stats[p]["Clears"] += 1
            if r.get("mode") == "challenge":
                stats[p]["Race Wins"] += 1
        sec = r.get("seconds")
        if isinstance(sec, (int, float)):
            if stats[p]["BestSec"] is None or sec < stats[p]["BestSec"]:
                stats[p]["BestSec"] = sec

    table = []
    for p, s in stats.items():
        table.append(
            {
                "Player": p,
                "Clears": s["Clears"],
                "Race Wins": s["Race Wins"],
                "Best Time": _format_duration(s["BestSec"]) if s["BestSec"] is not None else "—",
            }
        )
    table.sort(key=lambda x: (-x["Clears"], x["Best Time"]))
    st.dataframe(table, use_container_width=True, hide_index=True)


def render_mahjong(player: str | None = None) -> None:
    data = load_data()
    if player is None:
        player = "Guest"

    pending_count = sum(
        1 for c in data.get("mahjong_challenges", [])
        if c["opponent"] == player and c["status"] == "pending_opponent"
    )
    badge = f" ({pending_count})" if pending_count else ""

    tab_solo, tab_race, tab_lb = st.tabs(
        ["🎯 Solo", f"⚔️ Race{badge}", "🏆 Ranks"]
    )

    with tab_solo:
        render_solo_mahjong(player, data)

    with tab_race:
        render_challenge_mahjong(player, data)

    with tab_lb:
        render_mahjong_leaderboard(player, data)


if __name__ == "__main__":
    st.set_page_config(page_title="Mahjong | Puzzle Box", page_icon="🀄", layout="centered")
    render_mahjong()
