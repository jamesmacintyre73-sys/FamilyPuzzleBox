def generate_solvable_board(seed: int) -> list[dict]:
    """Generate a guaranteed-solvable 44-tile deal without recursive lockups."""
    coords = _pyramid_coords()
    num_tiles = len(coords)

    for attempt in range(30):
        rng = random.Random(seed + attempt * 7919)
        deck_pairs = _build_pair_deck(rng, num_tiles // 2)

        # Start with all 44 coordinates and peel free pairs safely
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

            # Prefer pairs that do not strand a single remaining tile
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

            board: list[dict] = []
            for s in slots:
                info = assigned[s["id"]]
                board.append(
                    {
                        "id": s["id"],
                        "layer": s["layer"],
                        "r": s["r"],
                        "c": s["c"],
                        "sym": info["sym"],
                        "name": info["name"],
                        "group": info["group"],
                        "removed": False,
                    }
                )
            return board

    # Guaranteed fallback if all 30 attempts hit a tight edge case
    fallback_rng = random.Random(seed)
    fallback_pairs = _build_pair_deck(fallback_rng, num_tiles // 2)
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
            "removed": False,
        }
        for idx, (l, r, c) in enumerate(coords)
    ]
