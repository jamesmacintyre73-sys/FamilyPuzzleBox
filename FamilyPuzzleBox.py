def render_mastermind(player: str | None = None) -> None:
    data = load_data()
    standalone_login = False

    if player is None:
        player = handle_auth(data)
        if player is None:
            return
        standalone_login = True

    incoming_count = sum(
        1 for c in data["challenges"]
        if c["target"] == player and c["status"] == "playing"
    )
    badge = f" ({incoming_count})" if incoming_count else ""

    if standalone_login:
        h_left, h_right = st.columns(2)
        h_left.markdown(f"**🧠 {player}**")
        if h_right.button("Switch", key="switch_player_btn", use_container_width=True):
            st.session_state.pop("current_player", None)
            st.query_params.clear()
            st.rerun()

    tab_solo, tab_match, tab_lb = st.tabs(
        ["🎯 Solo", f"⚔️ Match{badge}", "🏆 Ranks"]
    )

    with tab_solo:
        render_solo_mode(player, data)

    with tab_match:
        render_match_mode(player, data)

    with tab_lb:
        render_mastermind_leaderboard(player, data)
