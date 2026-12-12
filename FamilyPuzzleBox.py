import json
import os
from datetime import date
import streamlit as st
from Mastermind import render_mastermind

DATA_FILE = "mastermind_data.json"


def load_data() -> dict:
    if not os.path.exists(DATA_FILE):
        return {"players": {}, "challenges": [], "results": []}
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        data.setdefault("players", {})
        data.setdefault("challenges", [])
        data.setdefault("results", [])
        return data
    except (json.JSONDecodeError, OSError):
        return {"players": {}, "challenges": [], "results": []}


def save_data(data: dict) -> None:
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def handle_auth(data: dict) -> str | None:
    qp = st.query_params
    url_player = qp.get("player", "").strip()
    url_pin = qp.get("pin", "").strip()

    if "current_player" in st.session_state:
        player = st.session_state["current_player"]
        if player in data["players"]:
            return player

    if url_player and url_pin:
        matched_name = next(
            (name for name in data["players"] if name.lower() == url_player.lower()),
            None,
        )
        if matched_name and data["players"][matched_name]["pin"] == url_pin:
            st.session_state["current_player"] = matched_name
            st.query_params["player"] = matched_name
            st.query_params["pin"] = url_pin
            return matched_name

    st.subheader("🔐 Family Puzzle Box")
    st.caption("Sign in once, then tap **Add to Home Screen** on your phone to stay logged in automatically.")

    existing_players = sorted(data["players"].keys())
    tab_login, tab_new = st.tabs(["Existing Player", "New Player"])

    with tab_login:
        if not existing_players:
            st.info("No players yet — create the first profile in the **New Player** tab!")
        else:
            default_idx = 0
            if url_player:
                for i, name in enumerate(existing_players):
                    if name.lower() == url_player.lower():
                        default_idx = i
                        break
            selected_name = st.selectbox("Who's playing?", existing_players, index=default_idx)
            pin_input = st.text_input("4-Digit PIN", type="password", max_chars=4, key="login_pin")
            if st.button("Unlock", use_container_width=True, type="primary"):
                if data["players"][selected_name]["pin"] == pin_input.strip():
                    st.session_state["current_player"] = selected_name
                    st.query_params["player"] = selected_name
                    st.query_params["pin"] = pin_input.strip()
                    st.rerun()
                else:
                    st.error("Incorrect PIN.")

    with tab_new:
        new_name = st.text_input("First Name (e.g., James, Jennifer)").strip()
        new_pin = st.text_input("Choose a 4-Digit PIN", type="password", max_chars=4, key="new_pin").strip()
        if st.button("Create Profile & Start", use_container_width=True, type="primary"):
            if not new_name:
                st.error("Please enter your name.")
            elif not (new_pin.isdigit() and len(new_pin) == 4):
                st.error("PIN must be exactly 4 digits.")
            elif any(n.lower() == new_name.lower() for n in data["players"]):
                st.error("That name already exists. Use the Existing Player tab.")
            else:
                data["players"][new_name] = {"pin": new_pin, "created": str(date.today())}
                save_data(data)
                st.session_state["current_player"] = new_name
                st.query_params["player"] = new_name
                st.query_params["pin"] = new_pin
                st.rerun()

    return None


def main() -> None:
    st.set_page_config(
        page_title="Family Puzzle Box",
        page_icon="🧩",
        layout="centered",
    )

    st.markdown(
        """
        <style>
        .block-container { padding-top: 2rem; padding-bottom: 3.5rem; }
        div[data-testid="stVerticalBlock"] > div { gap: 0.35rem; }
        div[data-testid="stHorizontalBlock"] {
            flex-wrap: nowrap !important;
            gap: 0.4rem !important;
            align-items: center !important;
        }
        div[data-testid="stHorizontalBlock"] > div {
            flex: 1 1 0 !important;
            min-width: 0 !important;
        }
        div[data-testid="stHorizontalBlock"] button {
            padding: 0.35rem 0.4rem !important;
            font-size: 0.9rem !important;
        }
        .mm-guess-row {
            white-space: nowrap;
            overflow-x: auto;
            font-size: 0.92rem;
            padding: 0.15rem 0;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    data = load_data()
    player = handle_auth(data)
    if player is None:
        return

    h_left, h_right = st.columns(2)
    h_left.markdown(f"**🧩 {player}**")
    if h_right.button("Switch", key="hub_switch_player_btn", use_container_width=True):
        st.session_state.pop("current_player", None)
        st.query_params.clear()
        st.rerun()

    games = ["🧠 Mastermind"]
    selected_game = st.selectbox("Puzzle", games, label_visibility="collapsed")

    if selected_game == "🧠 Mastermind":
        render_mastermind(player=player)


if __name__ == "__main__":
    main()
