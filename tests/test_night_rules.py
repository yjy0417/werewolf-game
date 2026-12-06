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
        _seat(Role.VILLAGER, 5),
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
        _seat(Role.VILLAGER, 5),
        _seat(Role.VILLAGER, 6),
        _seat(Role.VILLAGER, 7),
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
    print("all night rules ok")
