"""夜间关键规则单测：同守同救、首夜不能自救、机械狼首夜必学。"""

from game.engine import GameEngine, GameState, Player
from game.roles import Role


def _seat(role: Role, seat: int, name: str | None = None) -> Player:
    return Player(
        sid=f"s{seat}",
        name=name or f"P{seat}",
        seat=seat,
        role=role,
        alive=True,
    )


def test_same_guard_and_save_dies():
    s = GameState(room_code="T", host_sid="s1")
    s.players = [
        _seat(Role.WEREWOLF, 1),
        _seat(Role.WEREWOLF, 2),
        _seat(Role.WEREWOLF, 3),
        _seat(Role.MECHANICAL_WOLF, 4),
        _seat(Role.MEDIUM, 5),
        _seat(Role.WITCH, 6),
        _seat(Role.HUNTER, 7),
        _seat(Role.GUARD, 8),
        _seat(Role.VILLAGER, 9),
        _seat(Role.VILLAGER, 10),
        _seat(Role.VILLAGER, 11),
        _seat(Role.VILLAGER, 12),
    ]
    s.day = 1
    s.night_victim = 9
    s.guard_protect = 9
    s.witch_save = True
    eng = GameEngine(s)
    eng._resolve_night()
    victim = s.player_by_seat(9)
    assert victim is not None and not victim.alive
    assert 9 in s.night_deaths


def test_guard_only_lives():
    s = GameState(room_code="T", host_sid="s1")
    s.players = [_seat(Role.VILLAGER, 1), _seat(Role.WEREWOLF, 2), _seat(Role.GUARD, 3)]
    s.day = 1
    s.night_victim = 1
    s.guard_protect = 1
    s.witch_save = False
    eng = GameEngine(s)
    eng._resolve_night()
    assert s.player_by_seat(1).alive


def test_save_only_lives():
    s = GameState(room_code="T", host_sid="s1")
    s.players = [_seat(Role.VILLAGER, 1), _seat(Role.WEREWOLF, 2), _seat(Role.WITCH, 3)]
    s.day = 2
    s.night_victim = 1
    s.witch_save = True
    eng = GameEngine(s)
    eng._resolve_night()
    assert s.player_by_seat(1).alive


def test_first_night_no_self_save():
    s = GameState(room_code="T", host_sid="s6")
    witch = _seat(Role.WITCH, 6)
    s.players = [
        _seat(Role.WEREWOLF, 1),
        _seat(Role.VILLAGER, 2),
        witch,
    ]
    s.phase = "night_witch"
    s.day = 1
    s.night_victim = 6
    s.witch_has_save = True
    eng = GameEngine(s)
    err = eng.witch_act("s6", use_save=True)
    assert err == "首夜不能自救"
    assert s.witch_has_save is True


def test_mech_must_learn_night_one():
    s = GameState(room_code="T", host_sid="s4")
    mech = _seat(Role.MECHANICAL_WOLF, 4)
    s.players = [
        _seat(Role.WEREWOLF, 1),
        _seat(Role.VILLAGER, 2),
        _seat(Role.VILLAGER, 3),
        mech,
    ]
    s.phase = "night_mech_learn"
    s.day = 1
    eng = GameEngine(s)
    err, info = eng.mech_learn("s4", None)
    assert err == "第一夜必须学习技能，不能跳过"
    assert info is None
    assert s.mech_learned is False

    err, info = eng.mech_learn("s4", 2)
    assert err is None
    assert info is not None and info.get("role_zh")
    assert s.mech_learned is True
    assert s.mech_learned_seat == 2


def test_mech_can_skip_after_night_one():
    s = GameState(room_code="T", host_sid="s4")
    s.players = [
        _seat(Role.WEREWOLF, 1),
        _seat(Role.VILLAGER, 2),
        _seat(Role.MECHANICAL_WOLF, 4),
    ]
    s.phase = "night_mech_learn"
    s.day = 2
    eng = GameEngine(s)
    err, info = eng.mech_learn("s4", None)
    assert err is None
    assert info == {"skipped": True}
    assert s.mech_learned is False


def test_election_first_explode_pauses():
    s = GameState(room_code="T", host_sid="s1")
    s.players = [
        _seat(Role.WEREWOLF, 1),
        _seat(Role.WEREWOLF, 2),
        _seat(Role.VILLAGER, 3),
        _seat(Role.VILLAGER, 4),
        _seat(Role.VILLAGER, 5),
        _seat(Role.GUARD, 6),
    ]
    s.phase = "sheriff_withdraw"
    s.day = 1
    s.sheriff_elected = False
    s.sheriff_candidates = [1, 3, 4]
    s.sheriff_run_choice = {"s1": True, "s2": False, "s3": True, "s4": True, "s5": False, "s6": False}
    eng = GameEngine(s)
    # 该用例模拟「非首夜待公布」时的竞选首爆：直接入夜
    s.first_night_announce_pending = False
    err = eng.wolf_explode("s1")
    assert err is None
    assert not s.player_by_seat(1).alive
    assert s.election_explode_count == 1
    assert s.sheriff_paused is True
    assert s.sheriff_resume_phase == "sheriff_withdraw"
    assert 1 not in s.sheriff_candidates
    assert set(s.sheriff_candidates) == {3, 4}
    assert s.phase.startswith("night") or s.phase == "night_guard"


def test_election_second_explode_swallows_badge():
    s = GameState(room_code="T", host_sid="s2")
    s.players = [
        _seat(Role.WEREWOLF, 1, name="DeadWolf"),
        _seat(Role.WEREWOLF, 2),
        _seat(Role.WEREWOLF, 6),
        _seat(Role.VILLAGER, 3),
        _seat(Role.VILLAGER, 4),
        _seat(Role.WITCH, 5),
        _seat(Role.GUARD, 7),
    ]
    s.players[0].alive = False
    s.phase = "sheriff_withdraw"
    s.day = 2
    s.sheriff_elected = False
    s.election_explode_count = 1
    s.sheriff_candidates = [2, 3, 4]
    eng = GameEngine(s)
    err = eng.wolf_explode("s2")
    assert err is None
    assert s.sheriff_elected is True
    assert s.sheriff_seat is None
    assert s.sheriff_paused is False
    assert any("双爆吞警徽" in line for line in s.log)


def test_mech_cannot_explode():
    s = GameState(room_code="T", host_sid="s4")
    s.players = [
        _seat(Role.WEREWOLF, 1),
        _seat(Role.VILLAGER, 2),
        _seat(Role.MECHANICAL_WOLF, 4),
    ]
    s.phase = "day_talk"
    s.day = 2
    s.sheriff_elected = True
    eng = GameEngine(s)
    err = eng.wolf_explode("s4")
    assert err == "机械狼不能自爆"


def test_day_double_explode_swallows_existing_badge():
    s = GameState(room_code="T", host_sid="s1")
    s.players = [
        _seat(Role.WEREWOLF, 1),
        _seat(Role.WEREWOLF, 2),
        _seat(Role.VILLAGER, 3),
        _seat(Role.VILLAGER, 4),
        _seat(Role.WITCH, 5),
        _seat(Role.HUNTER, 6),
        _seat(Role.GUARD, 7),
    ]
    s.phase = "day_talk"
    s.day = 2
    s.sheriff_elected = True
    s.sheriff_seat = 3
    eng = GameEngine(s)
    assert eng.wolf_explode("s1") is None
    assert s.phase == "day_double_explode"
    assert eng.wolf_explode("s2") is None
    assert s.sheriff_seat is None
    assert any("双爆吞警徽" in line for line in s.log)
    assert s.phase.startswith("night") or s.phase in ("night_guard", "ended")


def test_mech_guard_blocks_poison_and_rebounds():
    s = GameState(room_code="T", host_sid="s4")
    s.players = [
        _seat(Role.WEREWOLF, 1),
        _seat(Role.VILLAGER, 2),
        _seat(Role.WITCH, 3),
        _seat(Role.MECHANICAL_WOLF, 4),
        _seat(Role.VILLAGER, 5),
        _seat(Role.VILLAGER, 6),
    ]
    s.day = 2
    s.mech_learned = True
    s.mech_learned_role = Role.GUARD
    s.mech_skill_from_day = 2
    s.mech_guard_protect = 2
    s.witch_poison = 2
    s.witch_poison_source = 3
    s.night_victim = None
    eng = GameEngine(s)
    eng._resolve_night()
    assert s.player_by_seat(2).alive
    assert not s.player_by_seat(3).alive
    assert any("反弹" in line for line in s.log)


def test_mech_dual_wolf_pierces_guard():
    s = GameState(room_code="T", host_sid="s4")
    s.players = [
        _seat(Role.MECHANICAL_WOLF, 4),
        _seat(Role.VILLAGER, 2),
        _seat(Role.GUARD, 3),
        _seat(Role.VILLAGER, 5),
        _seat(Role.VILLAGER, 6),
        _seat(Role.VILLAGER, 7),
    ]
    s.day = 3
    s.mech_learned = True
    s.mech_learned_role = Role.WEREWOLF
    s.mech_skill_from_day = 2
    s.night_victim = 2
    s.guard_protect = 2
    s.knife_pierces_shield = True
    eng = GameEngine(s)
    assert eng._mech_is_dual_wolf()
    eng._resolve_night()
    assert not s.player_by_seat(2).alive
    assert any("破盾" in line for line in s.log)


def test_mech_hunter_no_shot_when_poisoned():
    s = GameState(room_code="T", host_sid="s4")
    s.players = [
        _seat(Role.MECHANICAL_WOLF, 4),
        _seat(Role.WITCH, 3),
        _seat(Role.VILLAGER, 2),
        _seat(Role.VILLAGER, 5),
        _seat(Role.VILLAGER, 6),
        _seat(Role.VILLAGER, 7),
    ]
    s.day = 2
    s.mech_learned = True
    s.mech_learned_role = Role.HUNTER
    s.mech_has_hunter = True
    s.mech_skill_from_day = 2
    s.witch_poison = 4
    s.witch_poison_source = 3
    s.night_victim = None
    eng = GameEngine(s)
    eng._resolve_night()
    assert not s.player_by_seat(4).alive
    pending = (s.pending_after_announce or {}).get("hunter_seat")
    assert pending is None


def test_mech_skills_only_from_second_night():
    """首夜学习后，夜间行动技能当晚不可用；次夜起才可用。猎人枪例外。"""
    s = GameState(room_code="T", host_sid="s4")
    s.players = [
        _seat(Role.MECHANICAL_WOLF, 4),
        _seat(Role.GUARD, 8),
        _seat(Role.VILLAGER, 2),
        _seat(Role.VILLAGER, 3),
        _seat(Role.WITCH, 6),
        _seat(Role.MEDIUM, 5),
    ]
    s.phase = "night_mech_learn"
    s.day = 1
    eng = GameEngine(s)
    err, _ = eng.mech_learn("s4", 8)
    assert err is None
    assert s.mech_learned_role == Role.GUARD
    assert s.mech_skill_from_day == 2
    assert not eng._mech_skills_ready()

    s.day = 2
    assert eng._mech_skills_ready()


def test_mech_hunter_can_shoot_if_dies_night_one():
    """首夜学猎人后，当晚被刀（非毒）死亡仍可开枪。"""
    s = GameState(room_code="T", host_sid="s4")
    s.players = [
        _seat(Role.MECHANICAL_WOLF, 4),
        _seat(Role.HUNTER, 7),
        _seat(Role.WEREWOLF, 1),
        _seat(Role.VILLAGER, 2),
        _seat(Role.VILLAGER, 3),
        _seat(Role.VILLAGER, 5),
        _seat(Role.WITCH, 6),
    ]
    s.phase = "night_mech_learn"
    s.day = 1
    eng = GameEngine(s)
    assert eng.mech_learn("s4", 7)[0] is None
    assert s.mech_has_hunter
    assert eng._can_shoot_as_hunter(s.player_by_sid("s4"))
    assert not eng._mech_skills_ready()  # 夜间行动技能仍次夜

    s.night_victim = 4
    s.witch_poison = None
    eng._resolve_night()
    assert not s.player_by_seat(4).alive
    pending = (s.pending_after_announce or {}).get("hunter_seat")
    assert pending == 4
    assert s.phase == "night_hunter"
    assert "s4" in s.hunter_night_info
    assert s.hunter_night_info["s4"]["can_shoot"] is True


def test_hunter_night_status_alive():
    s = GameState(room_code="T", host_sid="s7")
    s.players = [
        _seat(Role.HUNTER, 7),
        _seat(Role.WEREWOLF, 1),
        _seat(Role.VILLAGER, 2),
        _seat(Role.VILLAGER, 3),
        _seat(Role.WITCH, 4),
    ]
    s.day = 1
    s.night_victim = 2
    eng = GameEngine(s)
    eng._resolve_night()
    assert s.phase == "night_hunter"
    assert "s7" in s.hunter_night_info
    assert s.hunter_night_info["s7"]["died"] is False
    assert eng.hunter_status_ack("s7") is None
    # 首日：猎人知情后先上警，不立刻公布夜死
    assert s.phase == "sheriff_run"
    assert s.first_night_announce_pending is True


def test_day1_sheriff_before_night_announce():
    """首日天亮先上警；警徽落地后再公布昨夜。"""
    s = GameState(room_code="T", host_sid="s1")
    s.players = [
        _seat(Role.WEREWOLF, 1),
        _seat(Role.WEREWOLF, 2),
        _seat(Role.VILLAGER, 3),
        _seat(Role.VILLAGER, 4),
        _seat(Role.WITCH, 5),
        _seat(Role.HUNTER, 6),
        _seat(Role.GUARD, 7),
    ]
    s.day = 1
    s.night_victim = 3
    eng = GameEngine(s)
    eng._resolve_night()
    # 无猎人夜间 ack 需求时可能直接进上警；有猎人则 ack 后进上警
    if s.phase == "night_hunter":
        for sid in list(s.hunter_night_info):
            eng.hunter_status_ack(sid)
    assert s.phase == "sheriff_run"
    assert s.first_night_announce_pending
    assert not any(x.startswith("公布昨夜情况") for x in s.log)
    # 全员不上警 → 警徽落地 → 公布
    for p in s.alive_players():
        eng.sheriff_run(p.sid, False)
    assert s.sheriff_elected
    assert s.phase == "day_announce"
    assert not s.first_night_announce_pending
    assert any(x.startswith("公布昨夜情况") or "平安夜" in x for x in s.log)
    assert eng.ack_announce("s1") is None
    assert s.phase == "day_talk"


def test_day1_explode_triggers_night_announce():
    """首日竞选中狼人自爆 → 先公布昨夜再入夜。"""
    s = GameState(room_code="T", host_sid="s1")
    s.players = [
        _seat(Role.WEREWOLF, 1),
        _seat(Role.WEREWOLF, 2),
        _seat(Role.VILLAGER, 3),
        _seat(Role.VILLAGER, 4),
        _seat(Role.WITCH, 5),
        _seat(Role.GUARD, 6),
    ]
    s.day = 1
    s.night_victim = 3
    eng = GameEngine(s)
    eng._resolve_night()
    if s.phase == "night_hunter":
        for sid in list(s.hunter_night_info):
            eng.hunter_status_ack(sid)
    assert s.phase == "sheriff_run"
    assert eng.wolf_explode("s1") is None
    assert s.phase == "day_announce"
    assert not s.first_night_announce_pending
    assert (s.pending_after_announce or {}).get("default_next") == "night"
    assert eng.ack_announce("s1") is None
    assert s.phase.startswith("night")


def test_day1_explode_swallows_own_poison():
    """双爆板吞毒：首夜毒中狼人，竞选中自爆可吞掉该毒杀。"""
    s = GameState(room_code="T", host_sid="s5")
    s.players = [
        _seat(Role.WEREWOLF, 1),
        _seat(Role.WEREWOLF, 2),
        _seat(Role.VILLAGER, 3),
        _seat(Role.VILLAGER, 4),
        _seat(Role.WITCH, 5),
        _seat(Role.GUARD, 6),
        _seat(Role.HUNTER, 7),
    ]
    s.day = 1
    s.night_victim = 3
    s.witch_poison = 1
    s.witch_poison_source = 5
    s.witch_has_poison = False
    eng = GameEngine(s)
    eng._resolve_night()
    if s.phase == "night_hunter":
        for sid in list(s.hunter_night_info):
            eng.hunter_status_ack(sid)
    assert s.phase == "sheriff_run"
    # 刀死 3 号已死；1 号被毒但暂缓，仍存活可自爆
    assert not s.player_by_seat(3).alive
    assert s.player_by_seat(1).alive
    assert 1 in s.deferred_poison_deaths
    assert eng.wolf_explode("s1") is None
    assert 1 not in s.deferred_poison_deaths
    assert 1 not in s.night_deaths
    assert any("吞毒" in x for x in s.log)
    assert not s.player_by_seat(1).alive
    assert s.phase == "day_announce"
    # 公布应有刀口 3 号，不应再把 1 号算作毒死
    assert 3 in s.night_deaths
    assert 1 not in s.night_deaths
    assert eng.ack_announce("s5") is None
    assert s.phase.startswith("night")


def test_hunter_shot_not_swallowed_when_night_kill_would_end():
    """刀死最后神牌猎人后即使已屠神，也必须先给开枪；带走最后的狼可翻盘。"""
    s = GameState(room_code="T", host_sid="s1")
    s.players = [
        _seat(Role.WEREWOLF, 1),
        _seat(Role.HUNTER, 3),
        _seat(Role.VILLAGER, 4),
    ]
    # 场上 1 狼 1 猎人 1 民；刀死猎人 → 屠神，但不能吞枪
    s.day = 3
    s.night_victim = 3
    eng = GameEngine(s)
    eng._resolve_night()
    assert s.phase == "night_hunter"
    assert s.winner is None
    assert s.hunter_night_info["s3"]["can_shoot"] is True
    assert eng.hunter_status_ack("s3") is None
    assert s.phase == "day_announce"
    assert (s.pending_after_announce or {}).get("hunter_seat") == 3
    assert eng.ack_announce("s1") is None
    assert s.phase == "hunter_shot"
    assert s.pending_hunter_seat == 3
    assert eng.hunter_shoot("s3", 1) is None
    assert s.winner == "好人阵营"


def test_hunter_shot_after_vote_not_swallowed():
    """票出猎人导致屠神时，也要先开枪；带走狼后好人胜。"""
    s = GameState(room_code="T", host_sid="s1")
    s.players = [
        _seat(Role.WEREWOLF, 1),
        _seat(Role.HUNTER, 2),
        _seat(Role.VILLAGER, 3),
    ]
    s.day = 4
    s.phase = "day_vote"
    s.sheriff_elected = True
    eng = GameEngine(s)
    for p in s.alive_players():
        s.day_votes[p.sid] = 2
    eng._resolve_vote()
    assert s.phase == "hunter_shot"
    assert s.winner is None
    assert eng.hunter_shoot("s2", 1) is None
    assert s.winner == "好人阵营"


def test_wolf_wins_by_killing_all_gods():
    s = GameState(room_code="T", host_sid="s1")
    s.players = [
        _seat(Role.WEREWOLF, 1),
        _seat(Role.WITCH, 2),
        _seat(Role.VILLAGER, 3),
        _seat(Role.VILLAGER, 4),
    ]
    s.day = 2
    s.night_victim = 2
    eng = GameEngine(s)
    eng._resolve_night()
    # 无猎人开枪；神死光但民还在 → 屠神狼胜
    assert s.phase == "ended"
    assert s.winner == "狼人阵营"


def test_wolf_wins_by_killing_all_villagers():
    s = GameState(room_code="T", host_sid="s1")
    s.players = [
        _seat(Role.WEREWOLF, 1),
        _seat(Role.WITCH, 2),
        _seat(Role.HUNTER, 3),
        _seat(Role.VILLAGER, 4),
    ]
    s.day = 2
    s.night_victim = 4
    eng = GameEngine(s)
    eng._resolve_night()
    assert s.phase == "ended"
    assert s.winner == "狼人阵营"


def test_no_win_when_wolves_outnumber_but_both_sides_remain():
    """旧规则「狼人数≥好人」不再判胜；神与民都还在则继续。"""
    s = GameState(room_code="T", host_sid="s1")
    s.players = [
        _seat(Role.WEREWOLF, 1),
        _seat(Role.WEREWOLF, 2),
        _seat(Role.WITCH, 3),
        _seat(Role.VILLAGER, 4),
    ]
    s.day = 2
    eng = GameEngine(s)
    assert eng._check_win() is False
    assert s.winner is None


def test_good_wins_when_all_wolves_dead():
    s = GameState(room_code="T", host_sid="s1")
    s.players = [
        _seat(Role.WEREWOLF, 1),
        _seat(Role.WITCH, 2),
        _seat(Role.VILLAGER, 3),
    ]
    s.players[0].alive = False
    eng = GameEngine(s)
    assert eng._check_win() is True
    assert s.winner == "好人阵营"


if __name__ == "__main__":
    test_same_guard_and_save_dies()
    test_guard_only_lives()
    test_save_only_lives()
    test_first_night_no_self_save()
    test_mech_must_learn_night_one()
    test_mech_can_skip_after_night_one()
    test_election_first_explode_pauses()
    test_election_second_explode_swallows_badge()
    test_mech_cannot_explode()
    test_day_double_explode_swallows_existing_badge()
    test_mech_guard_blocks_poison_and_rebounds()
    test_mech_dual_wolf_pierces_guard()
    test_mech_hunter_no_shot_when_poisoned()
    test_mech_skills_only_from_second_night()
    test_mech_hunter_can_shoot_if_dies_night_one()
    test_hunter_night_status_alive()
    test_day1_sheriff_before_night_announce()
    test_day1_explode_triggers_night_announce()
    test_day1_explode_swallows_own_poison()
    test_hunter_shot_not_swallowed_when_night_kill_would_end()
    test_hunter_shot_after_vote_not_swallowed()
    test_wolf_wins_by_killing_all_gods()
    test_wolf_wins_by_killing_all_villagers()
    test_no_win_when_wolves_outnumber_but_both_sides_remain()
    test_good_wins_when_all_wolves_dead()
    print("all night rules ok")
