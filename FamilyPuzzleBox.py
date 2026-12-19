from __future__ import annotations

import json
import sys
import uuid
from datetime import date
from pathlib import Path
from typing import Any

import pygame

# ---------------- Config & Palette ----------------
WIDTH, HEIGHT = 540, 860
FPS = 60
SAVE_PATH = Path(__file__).with_name("family_puzzle_box_save.json")

BG = (17, 20, 26)
PANEL = (27, 32, 41)
PANEL_ALT = (36, 43, 55)
BORDER = (63, 74, 92)
TEXT = (240, 244, 248)
MUTED = (156, 168, 184)
ACCENT = (225, 68, 92)
ACCENT_HOVER = (240, 92, 115)
SUCCESS = (46, 184, 114)
WARN = (234, 179, 8)
BOARD_BLUE = (29, 78, 163)
EMPTY_SLOT = (17, 20, 26)

PLAYER_DOTS: list[tuple[tuple[int, int, int], str]] = [
    ((239, 68, 68), "red"),
    ((234, 179, 8), "yellow"),
    ((59, 130, 246), "blue"),
    ((34, 197, 94), "green"),
    ((168, 85, 247), "purple"),
    ((249, 115, 22), "orange"),
    ((229, 231, 235), "white"),
    ((100, 116, 139), "slate"),
]

ROWS, COLS = 6, 7


# ---------------- Storage & Migration ----------------
def assign_player_dot(players: dict[str, Any]) -> int:
    used = {i: 0 for i in range(len(PLAYER_DOTS))}
    for profile in (players or {}).values():
        if isinstance(profile, dict):
            idx = profile.get("color_idx")
            if isinstance(idx, int) and idx in used:
                used[idx] += 1
    for idx in range(len(PLAYER_DOTS)):
        if used[idx] == 0:
            return idx
    return min(used, key=lambda i: used[i])


def migrate_data(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {"players": {}, "matches": [], "results": []}

    raw_players = raw.get("players")
    if not isinstance(raw_players, dict):
        raw_players = {}

    new_players: dict[str, dict[str, Any]] = {}
    name_to_pid: dict[str, str] = {}

    for key, val in raw_players.items():
        if isinstance(val, dict) and "display_name" in val:
            pid = str(key)
            prof = dict(val)
            if not isinstance(prof.get("color_idx"), int):
                prof["color_idx"] = assign_player_dot(new_players)
            prof.setdefault("stats", {"plays": 0, "wins": 0})
            new_players[pid] = prof
            name_to_pid[str(prof["display_name"]).strip().lower()] = pid
        else:
            display = str(key).strip()
            slug = "".join(ch if ch.isalnum() else "_" for ch in display.lower()).strip("_") or "player"
            pid = f"{slug}_{uuid.uuid4().hex[:4]}"
            prof = val if isinstance(val, dict) else {}
            new_players[pid] = {
                "display_name": display,
                "pin": str(prof.get("pin", "0000")),
                "color_idx": (
                    prof.get("color_idx")
                    if isinstance(prof.get("color_idx"), int)
                    else assign_player_dot(new_players)
                ),
                "created": str(prof.get("created") or date.today()),
                "stats": prof.get("stats") if isinstance(prof.get("stats"), dict) else {"plays": 0, "wins": 0},
            }
            name_to_pid[display.lower()] = pid

    matches = raw.get("matches") if isinstance(raw.get("matches"), list) else []
    for m in matches:
        if isinstance(m, dict):
            for field in ("red", "yellow", "turn", "winner"):
                v = m.get(field)
                if isinstance(v, str) and v not in new_players:
                    mapped = name_to_pid.get(v.strip().lower())
                    if mapped:
                        m[field] = mapped

    results = raw.get("results") if isinstance(raw.get("results"), list) else []
    return {"players": new_players, "matches": matches, "results": results}


def load_save() -> dict[str, Any]:
    if not SAVE_PATH.exists():
        return {"players": {}, "matches": [], "results": []}
    try:
        parsed = json.loads(SAVE_PATH.read_text(encoding="utf-8"))
        return migrate_data(parsed)
    except Exception:
        return {"players": {}, "matches": [], "results": []}


def save_game(data: dict[str, Any]) -> None:
    migrated = migrate_data(data)
    SAVE_PATH.write_text(json.dumps(migrated, indent=2, sort_keys=True), encoding="utf-8")


# ---------------- Connect 4 Helpers ----------------
def new_board() -> list[list[str]]:
    return [["" for _ in range(COLS)] for _ in range(ROWS)]


def drop_piece(board: list[list[str]], col: int, mark: str) -> int | None:
    for r in range(ROWS - 1, -1, -1):
        if board[r][col] == "":
            board[r][col] = mark
            return r
    return None


def check_winner(board: list[list[str]], mark: str) -> bool:
    # Horizontal
    for r in range(ROWS):
        for c in range(COLS - 3):
            if all(board[r][c + i] == mark for i in range(4)):
                return True
    # Vertical
    for r in range(ROWS - 3):
        for c in range(COLS):
            if all(board[r + i][c] == mark for i in range(4)):
                return True
    # Diag down-right
    for r in range(ROWS - 3):
        for c in range(COLS - 3):
            if all(board[r + i][c + i] == mark for i in range(4)):
                return True
    # Diag up-right
    for r in range(3, ROWS):
        for c in range(COLS - 3):
            if all(board[r - i][c + i] == mark for i in range(4)):
                return True
    return False


def board_full(board: list[list[str]]) -> bool:
    return all(board[0][c] != "" for c in range(COLS))


# ---------------- UI Widgets ----------------
class Button:
    def __init__(self, rect: pygame.Rect, label: str, primary: bool = False) -> None:
        self.rect = rect
        self.label = label
        self.primary = primary

    def draw(self, surf: pygame.Surface, font: pygame.font.Font, mouse_pos: tuple[int, int]) -> None:
        hovered = self.rect.collidepoint(mouse_pos)
        if self.primary:
            bg = ACCENT_HOVER if hovered else ACCENT
            fg = (255, 255, 255)
        else:
            bg = PANEL_ALT if hovered else PANEL
            fg = TEXT
        pygame.draw.rect(surf, bg, self.rect, border_radius=10)
        pygame.draw.rect(surf, BORDER, self.rect, width=1, border_radius=10)
        txt = font.render(self.label, True, fg)
        surf.blit(txt, txt.get_rect(center=self.rect.center))


class TextField:
    def __init__(
        self,
        rect: pygame.Rect,
        placeholder: str,
        secret: bool = False,
        max_len: int = 20,
        digits_only: bool = False,
    ) -> None:
        self.rect = rect
        self.placeholder = placeholder
        self.secret = secret
        self.max_len = max_len
        self.digits_only = digits_only
        self.value = ""
        self.active = False

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self.active = self.rect.collidepoint(event.pos)
        elif event.type == pygame.KEYDOWN and self.active:
            if event.key == pygame.K_BACKSPACE:
                self.value = self.value[:-1]
            elif event.key in (pygame.K_RETURN, pygame.K_TAB):
                self.active = False
            else:
                ch = event.unicode
                if not ch or not ch.isprintable():
                    return
                if self.digits_only and not ch.isdigit():
                    return
                if len(self.value) < self.max_len:
                    self.value += ch

    def draw(self, surf: pygame.Surface, font: pygame.font.Font) -> None:
        pygame.draw.rect(surf, PANEL_ALT, self.rect, border_radius=8)
        border_col = ACCENT if self.active else BORDER
        pygame.draw.rect(surf, border_col, self.rect, width=2 if self.active else 1, border_radius=8)

        if self.value:
            shown = "•" * len(self.value) if self.secret else self.value
            color = TEXT
        else:
            shown = self.placeholder
            color = MUTED
        txt = font.render(shown, True, color)
        surf.blit(txt, (self.rect.x + 12, self.rect.centery - txt.get_height() // 2))


# ---------------- Main App ----------------
class FamilyPuzzleBoxApp:
    def __init__(self) -> None:
        pygame.init()
        pygame.display.set_caption("Family Puzzle Box")
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT))
        self.clock = pygame.time.Clock()

        self.font_title = pygame.font.SysFont("arial", 30, bold=True)
        self.font_h2 = pygame.font.SysFont("arial", 20, bold=True)
        self.font_body = pygame.font.SysFont("arial", 17)
        self.font_small = pygame.font.SysFont("arial", 14)

        self.data = load_save()
        self.current_pid: str | None = None
        self.status_msg = ""
        self.status_color = MUTED

        # Auth state (no public player dropdown)
        self.auth_mode = "login"  # "login" | "new"
        self.pending_pids: list[str] = []
        self.login_name = TextField(pygame.Rect(40, 260, 460, 44), "First Name (e.g., James)")
        self.login_pin = TextField(pygame.Rect(40, 345, 460, 44), "4-Digit PIN", secret=True, max_len=4, digits_only=True)

        self.new_name = TextField(pygame.Rect(40, 260, 460, 44), "First Name (e.g., James)")
        self.new_pin = TextField(pygame.Rect(40, 345, 460, 44), "Choose 4-Digit PIN", secret=True, max_len=4, digits_only=True)
        self.new_confirm = TextField(pygame.Rect(40, 430, 460, 44), "Confirm 4-Digit PIN", secret=True, max_len=4, digits_only=True)

        # Hub state
        self.hub_tab = "play"  # "play" | "matches" | "players"
        self.match_label = TextField(pygame.Rect(40, 215, 460, 42), "Save Name (optional, e.g., Lunch Match)")
        self.join_code = TextField(pygame.Rect(40, 340, 320, 42), "Join Code", max_len=6)
        self.active_match_id: str | None = None

    def set_status(self, msg: str, color: tuple[int, int, int] = MUTED) -> None:
        self.status_msg = msg
        self.status_color = color

    def player_dot_color(self, pid: str) -> tuple[int, int, int]:
        prof = self.data["players"].get(pid) or {}
        idx = prof.get("color_idx")
        if isinstance(idx, int) and 0 <= idx < len(PLAYER_DOTS):
            return PLAYER_DOTS[idx][0]
        return PLAYER_DOTS[sum(ord(c) for c in pid) % len(PLAYER_DOTS)][0]

    def player_label(self, pid: str, with_tag: bool = True) -> str:
        prof = self.data["players"].get(pid) or {}
        name = str(prof.get("display_name") or pid)
        if with_tag:
            return f"{name} #{pid.split('_')[-1][:4]}"
        return name

    def draw_player_dot_name(self, x: int, y: int, pid: str, with_tag: bool = True) -> int:
        if pid not in self.data["players"]:
            txt = self.font_body.render("Waiting...", True, MUTED)
            self.screen.blit(txt, (x, y))
            return x + txt.get_width()
        col = self.player_dot_color(pid)
        pygame.draw.circle(self.screen, col, (x + 7, y + 10), 7)
        txt = self.font_body.render(self.player_label(pid, with_tag=with_tag), True, TEXT)
        self.screen.blit(txt, (x + 22, y))
        return x + 22 + txt.get_width()

    def find_matching_pids(self, name: str, pin: str) -> list[str]:
        target = name.strip().lower()
        found: list[str] = []
        for pid, prof in self.data["players"].items():
            disp = str(prof.get("display_name") or pid).strip().lower()
            if disp == target and str(prof.get("pin", "")).strip() == pin.strip():
                found.append(pid)
        return found

    def handle_auth_click(self, pos: tuple[int, int]) -> None:
        tab_login = pygame.Rect(40, 175, 225, 42)
        tab_new = pygame.Rect(275, 175, 225, 42)
        if tab_login.collidepoint(pos):
            self.auth_mode = "login"
            self.pending_pids = []
            return
        if tab_new.collidepoint(pos):
            self.auth_mode = "new"
            self.pending_pids = []
            return

        if self.auth_mode == "login":
            # Pending duplicate-name disambiguation buttons
            if self.pending_pids:
                for i, pid in enumerate(self.pending_pids[:4]):
                    btn = pygame.Rect(380, 470 + i * 52, 120, 40)
                    if btn.collidepoint(pos):
                        self.current_pid = pid
                        self.pending_pids = []
                        self.set_status(f"Signed in as {self.player_label(pid)}", SUCCESS)
                        return

            unlock_btn = pygame.Rect(40, 410, 460, 48)
            if unlock_btn.collidepoint(pos):
                name = self.login_name.value.strip()
                pin = self.login_pin.value.strip()
                if not name or not pin:
                    self.set_status("Enter both first name and 4-digit PIN.", WARN)
                    return
                matches = self.find_matching_pids(name, pin)
                if len(matches) == 1:
                    self.current_pid = matches[0]
                    self.pending_pids = []
                    self.set_status(f"Welcome back, {self.player_label(self.current_pid)}", SUCCESS)
                elif len(matches) > 1:
                    self.pending_pids = matches
                    self.set_status("Multiple profiles matched. Pick yours below.", WARN)
                else:
                    self.set_status("Name or PIN didn't match.", ACCENT)
        else:
            create_btn = pygame.Rect(40, 495, 460, 48)
            if create_btn.collidepoint(pos):
                name = self.new_name.value.strip()
                pin = self.new_pin.value.strip()
                confirm = self.new_confirm.value.strip()
                if not name:
                    self.set_status("Please enter a first name.", WARN)
                    return
                if not (pin.isdigit() and len(pin) == 4):
                    self.set_status("PIN must be exactly 4 digits.", WARN)
                    return
                if pin != confirm:
                    self.set_status("PINs don't match.", WARN)
                    return
                if self.find_matching_pids(name, pin):
                    self.set_status("Exact name + PIN already exists. Use Sign In.", ACCENT)
                    return

                slug = "".join(ch if ch.isalnum() else "_" for ch in name.lower()).strip("_") or "player"
                pid = f"{slug}_{uuid.uuid4().hex[:4]}"
                color_idx = assign_player_dot(self.data["players"])
                self.data["players"][pid] = {
                    "display_name": name,
                    "pin": pin,
                    "color_idx": color_idx,
                    "created": str(date.today()),
                    "stats": {"plays": 0, "wins": 0},
                }
                save_game(self.data)
                self.current_pid = pid
                self.new_name.value = ""
                self.new_pin.value = ""
                self.new_confirm.value = ""
                self.set_status(f"Created {self.player_label(pid)}", SUCCESS)

    def draw_auth(self, mouse_pos: tuple[int, int]) -> None:
        title = self.font_title.render("Family Puzzle Box", True, TEXT)
        self.screen.blit(title, (40, 65))
        sub = self.font_small.render("Duplicate names supported • Auto-assigned colored dots", True, MUTED)
        self.screen.blit(sub, (40, 106))

        Button(pygame.Rect(40, 175, 225, 42), "Existing Player", primary=(self.auth_mode == "login")).draw(
            self.screen, self.font_body, mouse_pos
        )
        Button(pygame.Rect(275, 175, 225, 42), "New Player", primary=(self.auth_mode == "new")).draw(
            self.screen, self.font_body, mouse_pos
        )

        if self.auth_mode == "login":
            self.screen.blit(self.font_small.render("First Name", True, MUTED), (40, 236))
            self.login_name.draw(self.screen, self.font_body)
            self.screen.blit(self.font_small.render("4-Digit PIN", True, MUTED), (40, 321))
            self.login_pin.draw(self.screen, self.font_body)
            Button(pygame.Rect(40, 410, 460, 48), "Unlock", primary=True).draw(self.screen, self.font_body, mouse_pos)

            if self.pending_pids:
                self.screen.blit(self.font_small.render("Pick your profile:", True, WARN), (40, 478))
                for i, pid in enumerate(self.pending_pids[:4]):
                    y = 470 + i * 52
                    self.draw_player_dot_name(40, y + 10, pid, with_tag=True)
                    Button(pygame.Rect(380, y, 120, 40), "Select").draw(self.screen, self.font_body, mouse_pos)
        else:
            self.screen.blit(self.font_small.render("First Name", True, MUTED), (40, 236))
            self.new_name.draw(self.screen, self.font_body)
            self.screen.blit(self.font_small.render("Choose 4-Digit PIN", True, MUTED), (40, 321))
            self.new_pin.draw(self.screen, self.font_body)
            self.screen.blit(self.font_small.render("Confirm 4-Digit PIN", True, MUTED), (40, 406))
            self.new_confirm.draw(self.screen, self.font_body)
            Button(pygame.Rect(40, 495, 460, 48), "Create Profile & Start", primary=True).draw(
                self.screen, self.font_body, mouse_pos
            )

    def get_active_match(self) -> dict[str, Any] | None:
        if not self.active_match_id:
            return None
        for m in self.data["matches"]:
            if m.get("id") == self.active_match_id:
                return m
        return None

    def handle_hub_click(self, pos: tuple[int, int]) -> None:
        assert self.current_pid is not None
        if pygame.Rect(410, 32, 90, 36).collidepoint(pos):
            self.current_pid = None
            self.active_match_id = None
            self.set_status("Signed out.", MUTED)
            return

        active_match = self.get_active_match()
        if active_match is not None:
            if pygame.Rect(40, 100, 120, 36).collidepoint(pos):
                self.active_match_id = None
                return
            board_rect = pygame.Rect(40, 210, 460, 390)
            if board_rect.collidepoint(pos) and active_match.get("status") == "playing":
                col = int((pos[0] - board_rect.x) / (board_rect.width / COLS))
                turn_pid = active_match.get("turn")
                if turn_pid == self.current_pid or (
                    active_match.get("yellow") == self.current_pid and turn_pid == active_match.get("yellow")
                ):
                    mark = "R" if turn_pid == active_match.get("red") else "Y"
                    board = active_match.get("board") or new_board()
                    row = drop_piece(board, col, mark)
                    if row is not None:
                        active_match["board"] = board
                        active_match["moves"] = int(active_match.get("moves", 0)) + 1
                        if check_winner(board, mark):
                            active_match["status"] = "finished"
                            active_match["winner"] = turn_pid
                            prof = self.data["players"].get(turn_pid)
                            if isinstance(prof, dict):
                                st_obj = prof.setdefault("stats", {"plays": 0, "wins": 0})
                                st_obj["wins"] = int(st_obj.get("wins", 0)) + 1
                            self.set_status(f"Winner: {self.player_label(turn_pid)}", SUCCESS)
                        elif board_full(board):
                            active_match["status"] = "draw"
                            self.set_status("Match ended in a draw.", WARN)
                        else:
                            red_pid = active_match.get("red")
                            yellow_pid = active_match.get("yellow")
                            active_match["turn"] = yellow_pid if turn_pid == red_pid else red_pid
                        save_game(self.data)
            return

        # Tabs
        if pygame.Rect(40, 100, 146, 38).collidepoint(pos):
            self.hub_tab = "play"
            return
        if pygame.Rect(197, 100, 146, 38).collidepoint(pos):
            self.hub_tab = "matches"
            return
        if pygame.Rect(354, 100, 146, 38).collidepoint(pos):
            self.hub_tab = "players"
            return

        if self.hub_tab == "play":
            if pygame.Rect(40, 180, 460, 48).collidepoint(pos):
                prof = self.data["players"][self.current_pid]
                stats = prof.setdefault("stats", {"plays": 0, "wins": 0})
                stats["plays"] = int(stats.get("plays", 0)) + 1
                self.data["results"].append({"pid": self.current_pid, "game": "quick_tally", "date": str(date.today())})
                save_game(self.data)
                self.set_status("Logged solo round!", SUCCESS)
        elif self.hub_tab == "matches":
            if pygame.Rect(40, 275, 220, 42).collidepoint(pos):
                match_id = uuid.uuid4().hex[:6].upper()
                label = self.match_label.value.strip() or f"Match #{match_id}"
                new_match = {
                    "id": match_id,
                    "label": label,
                    "red": self.current_pid,
                    "yellow": None,
                    "turn": self.current_pid,
                    "board": new_board(),
                    "moves": 0,
                    "status": "waiting",
                    "winner": None,
                    "created": str(date.today()),
                }
                self.data["matches"].append(new_match)
                save_game(self.data)
                self.match_label.value = ""
                self.active_match_id = match_id
                self.set_status(f"Created {label} (Code: {match_id})", SUCCESS)
            elif pygame.Rect(375, 340, 125, 42).collidepoint(pos):
                code = self.join_code.value.strip().upper()
                for m in self.data["matches"]:
                    if m.get("id") == code and m.get("yellow") is None and m.get("red") != self.current_pid:
                        m["yellow"] = self.current_pid
                        m["status"] = "playing"
                        save_game(self.data)
                        self.active_match_id = code
                        self.set_status(f"Joined match {code}!", SUCCESS)
                        return
                self.set_status("No open match with that code.", WARN)
            else:
                for i, m in enumerate(reversed(self.data["matches"][-5:])):
                    card = pygame.Rect(40, 415 + i * 74, 460, 64)
                    if card.collidepoint(pos):
                        self.active_match_id = m.get("id")
                        return

    def draw_hub(self, mouse_pos: tuple[int, int]) -> None:
        assert self.current_pid is not None
        self.draw_player_dot_name(40, 38, self.current_pid, with_tag=True)
        Button(pygame.Rect(410, 32, 90, 36), "Switch").draw(self.screen, self.font_small, mouse_pos)

        active_match = self.get_active_match()
        if active_match is not None:
            Button(pygame.Rect(40, 100, 120, 36), "← Saves").draw(self.screen, self.font_small, mouse_pos)
            header = self.font_h2.render(f"{active_match.get('label')} ({active_match.get('id')})", True, TEXT)
            self.screen.blit(header, (175, 105))

            turn_pid = active_match.get("turn") or ""
            status = active_match.get("status")
            if status == "finished":
                msg = f"Winner: {self.player_label(active_match.get('winner') or '')}"
            elif status == "waiting":
                msg = "Waiting for second player to join by code."
            else:
                msg = f"Turn: {self.player_label(turn_pid)}"
            self.screen.blit(self.font_body.render(msg, True, WARN if status == "waiting" else TEXT), (40, 160))

            board_rect = pygame.Rect(40, 210, 460, 390)
            pygame.draw.rect(self.screen, BOARD_BLUE, board_rect, border_radius=14)
            board = active_match.get("board") or new_board()
            cell_w = board_rect.width / COLS
            cell_h = board_rect.height / ROWS
            for r in range(ROWS):
                for c in range(COLS):
                    cx = int(board_rect.x + (c + 0.5) * cell_w)
                    cy = int(board_rect.y + (r + 0.5) * cell_h)
                    mark = board[r][c]
                    col = (239, 68, 68) if mark == "R" else (234, 179, 8) if mark == "Y" else EMPTY_SLOT
                    pygame.draw.circle(self.screen, col, (cx, cy), int(min(cell_w, cell_h) * 0.38))
            return

        Button(pygame.Rect(40, 100, 146, 38), "Play", primary=(self.hub_tab == "play")).draw(self.screen, self.font_body, mouse_pos)
        Button(pygame.Rect(197, 100, 146, 38), "Matches", primary=(self.hub_tab == "matches")).draw(self.screen, self.font_body, mouse_pos)
        Button(pygame.Rect(354, 100, 146, 38), "Players", primary=(self.hub_tab == "players")).draw(self.screen, self.font_body, mouse_pos)

        if self.hub_tab == "play":
            prof = self.data["players"][self.current_pid]
            stats = prof.get("stats") or {}
            self.screen.blit(self.font_h2.render("Solo Quick Tally", True, TEXT), (40, 170))
            self.screen.blit(
                self.font_body.render(f"Plays: {stats.get('plays', 0)}   Wins: {stats.get('wins', 0)}", True, MUTED),
                (40, 205),
            )
            Button(pygame.Rect(40, 250, 460, 48), "Log Solo Round", primary=True).draw(self.screen, self.font_body, mouse_pos)
        elif self.hub_tab == "matches":
            self.screen.blit(self.font_small.render("New Match Save Name", True, MUTED), (40, 190))
            self.match_label.draw(self.screen, self.font_body)
            Button(pygame.Rect(40, 275, 220, 42), "Create Open Match", primary=True).draw(self.screen, self.font_body, mouse_pos)
            self.join_code.draw(self.screen, self.font_body)
            Button(pygame.Rect(375, 340, 125, 42), "Join").draw(self.screen, self.font_body, mouse_pos)

            for i, m in enumerate(reversed(self.data["matches"][-5:])):
                card = pygame.Rect(40, 415 + i * 74, 460, 64)
                pygame.draw.rect(self.screen, PANEL, card, border_radius=10)
                pygame.draw.rect(self.screen, BORDER, card, width=1, border_radius=10)
                line = f"{m.get('label')}  [{m.get('id')}]  ({m.get('status')})"
                self.screen.blit(self.font_body.render(line, True, TEXT), (54, card.y + 10))
                x_end = self.draw_player_dot_name(54, card.y + 34, m.get("red") or "", with_tag=False)
                vs = self.font_small.render(" vs ", True, MUTED)
                self.screen.blit(vs, (x_end + 4, card.y + 37))
                self.draw_player_dot_name(x_end + 30, card.y + 34, m.get("yellow") or "", with_tag=False)
        else:
            self.screen.blit(self.font_h2.render("Players", True, TEXT), (40, 170))
            rows = []
            for pid, prof in self.data["players"].items():
                st_obj = prof.get("stats") or {}
                rows.append((pid, int(st_obj.get("wins", 0)), int(st_obj.get("plays", 0))))
            rows.sort(key=lambda r: (-r[1], -r[2]))
            for i, (pid, wins, plays) in enumerate(rows[:12]):
                y = 215 + i * 44
                self.draw_player_dot_name(40, y, pid, with_tag=True)
                stat_txt = self.font_body.render(f"{wins}W / {plays}P", True, MUTED)
                self.screen.blit(stat_txt, (410, y))

    def run(self) -> None:
        while True:
            mouse_pos = pygame.mouse.get_pos()
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit()
                    sys.exit(0)

                if self.current_pid is None:
                    if self.auth_mode == "login":
                        self.login_name.handle_event(event)
                        self.login_pin.handle_event(event)
                    else:
                        self.new_name.handle_event(event)
                        self.new_pin.handle_event(event)
                        self.new_confirm.handle_event(event)
                    if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                        self.handle_auth_click(event.pos)
                else:
                    if self.hub_tab == "matches" and self.get_active_match() is None:
                        self.match_label.handle_event(event)
                        self.join_code.handle_event(event)
                    if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                        self.handle_hub_click(event.pos)

            self.screen.fill(BG)
            if self.current_pid is None:
                self.draw_auth(mouse_pos)
            else:
                self.draw_hub(mouse_pos)

            if self.status_msg:
                st_surf = self.font_small.render(self.status_msg, True, self.status_color)
                self.screen.blit(st_surf, (40, HEIGHT - 36))

            pygame.display.flip()
            self.clock.tick(FPS)


if __name__ == "__main__":
    FamilyPuzzleBoxApp().run()
