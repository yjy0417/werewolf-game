"""自动模拟多局对局，检查卡死、异常与规则漏洞。"""

from __future__ import annotations

import random
import sys
import traceback
from collections import Counter

from game.engine import GameEngine, RoomManager
from game.roles import Role, is_god_role, is_villager_role, is_wolf_role


class SimError(Exception):
    pass


def drive_until_need_host(eng: GameEngine, host_sid: str, max_steps: int = 200) -> None:
    """推进直到需要房主确认/讨论，或终局。全程机器人行动由 run_bots 处理。"""
    s = eng.s
    for step in range(max_steps):
        if s.phase == "ended":
            return
        eng.run_bots()
        if s.phase == "ended":
            return

        me = s.player_by_sid(host_sid)
        if me is None:
            raise SimError("房主不在房间内")

        # 房主若出局，仍可推进白天（房主权限）
        acts = eng._available_actions(me)
        t = acts.get("type")

        if s.phase == "day_announce":
            err = eng.ack_announce(host_sid)
            if err:
                raise SimError(f"确认天亮失败: {err}")
            continue

        if s.phase == "day_talk":
            if acts.get("can_explode") and random.random() < 0.05:
                err = eng.wolf_explode(host_sid)
                if err:
                    raise SimError(f"自爆失败: {err}")
                continue
            err = eng.advance_to_vote(host_sid)
            if err:
                raise SimError(f"无法进入投票: {err}")
            continue

        # 房主仍存活且轮到他行动
        if acts.get("can_explode") and t in (
            "sheriff_run",
            "sheriff_withdraw",
            "sheriff_elect",
            "vote",
            "wait",
        ) and random.random() < 0.06:
            err = eng.wolf_explode(host_sid)
            if err:
                raise SimError(f"自爆失败: {err}")
            continue
        if t == "guard":
            targets = acts.get("targets") or []
            if not targets:
                err = eng.guard_skip(host_sid)
            else:
                err = eng.guard_protect(host_sid, random.choice(targets))
            if err:
                raise SimError(f"守卫行动失败: {err}")
            continue
        if t == "wolf_kill":
            err = eng.wolf_kill(host_sid, random.choice(acts["targets"]))
            if err:
                raise SimError(f"狼刀失败: {err}")
            continue
        if t == "mech_learn":
            must = acts.get("must_learn") or s.day == 1
            if must or random.random() < 0.75:
                err, _ = eng.mech_learn(host_sid, random.choice(acts["targets"]))
            else:
                err, _ = eng.mech_learn(host_sid, None)
            if err:
                raise SimError(f"机械狼学习失败: {err}")
            continue
        if t == "sheriff_run":
            err = eng.sheriff_run(host_sid, random.random() < 0.4)
            if err:
                raise SimError(f"上警失败: {err}")
            continue
        if t == "sheriff_withdraw":
            err = eng.sheriff_withdraw(host_sid, random.random() < 0.2)
            if err:
                raise SimError(f"退水失败: {err}")
            continue
        if t == "sheriff_elect":
            targets = acts.get("targets") or []
            choice = random.choice(targets + [0]) if targets else 0
            err = eng.sheriff_vote(host_sid, choice)
            if err:
                raise SimError(f"警下投票失败: {err}")
            continue
        if t == "sheriff_transfer":
            targets = acts.get("targets") or []
            if targets and random.random() < 0.7:
                err = eng.sheriff_transfer(host_sid, random.choice(targets))
            else:
                err = eng.sheriff_transfer(host_sid, None)
            if err:
                raise SimError(f"交徽失败: {err}")
            continue
        if t == "medium_check":
            err, _ = eng.medium_check(host_sid, random.choice(acts["targets"]))
            if err:
                raise SimError(f"通灵失败: {err}")
            continue
        if t == "seer_check":
            err, _ = eng.seer_check(host_sid, random.choice(acts["targets"]))
            if err:
                raise SimError(f"预言失败: {err}")
            continue
        if t == "witch_act":
            use_save = False
            poison = None
            if acts.get("has_save") and acts.get("victim") is not None:
                if not (s.day == 1 and acts["victim"] == me.seat) and random.random() < 0.5:
                    use_save = True
            if not use_save and acts.get("has_poison") and random.random() < 0.2:
                pts = acts.get("poison_targets") or []
                if pts:
                    poison = random.choice(pts)
            err = eng.witch_act(host_sid, use_save=use_save, poison_seat=poison)
            if err:
                # 首夜自救等预期错误则改跳过
                if "自救" in err or "已用完" in err:
                    err = eng.witch_act(host_sid)
                if err:
                    raise SimError(f"女巫失败: {err}")
            continue
        if t == "vote":
            targets = acts.get("targets") or []
            choice = random.choice(targets + [0]) if targets else 0
            err = eng.vote(host_sid, choice)
            if err:
                raise SimError(f"投票失败: {err}")
            continue
        if t == "hunter_status":
            err = eng.hunter_status_ack(host_sid)
            if err:
                raise SimError(f"猎人知情失败: {err}")
            continue
        if t == "hunter_shot":
            targets = acts.get("targets") or []
            if targets and random.random() < 0.6:
                err = eng.hunter_shoot(host_sid, random.choice(targets))
            else:
                err = eng.hunter_shoot(host_sid, None)
            if err:
                raise SimError(f"开枪失败: {err}")
            continue
        if t == "day_double_explode":
            if acts.get("can_explode") and random.random() < 0.2:
                err = eng.wolf_explode(host_sid)
            elif acts.get("can_pass"):
                err = eng.explode_pass(host_sid)
            elif acts.get("can_host_skip"):
                err = eng.explode_skip_window(host_sid)
            else:
                err = None
            if err:
                raise SimError(f"双爆窗口失败: {err}")
            continue
        if acts.get("can_explode") and random.random() < 0.08:
            err = eng.wolf_explode(host_sid)
            if err:
                raise SimError(f"自爆失败: {err}")
            continue

        if t in ("wait", "spectate", "none", "lobby", "ended", "day_talk"):
            # 再跑一轮 bots；若阶段仍不变则可能卡死
            prev = s.phase
            eng.run_bots()
            if s.phase == prev and s.phase not in ("day_talk", "day_announce", "ended", "day_double_explode"):
                # 检查是否有任何人可行动
                can = False
                for p in s.alive_players():
                    at = eng._available_actions(p).get("type")
                    if at not in ("wait", "spectate", "none", "day_talk"):
                        can = True
                        break
                if not can and s.phase not in ("day_talk", "day_announce", "ended", "lobby"):
                    raise SimError(f"疑似卡死于阶段 {s.phase}，存活={[ (p.seat, p.role, p.is_bot) for p in s.alive_players() ]}")
            continue

        raise SimError(f"未处理行动 type={t} phase={s.phase} role={me.role}")

    raise SimError(f"超过最大步数仍未结束，停在 {s.phase}")


def validate_invariants(eng: GameEngine, label: str) -> list[str]:
    """返回问题列表（空=通过）。"""
    s = eng.s
    problems: list[str] = []
    seats = [p.seat for p in s.players]
    if len(seats) != len(set(seats)):
        problems.append(f"{label}: 座位号重复 {seats}")
    roles = [p.role for p in s.players]
    if s.phase != "lobby" and any(r is None for r in roles):
        problems.append(f"{label}: 存在未发牌玩家")

    if len(s.players) == 12 and s.phase != "lobby":
        c = Counter(roles)
        expect = {
            Role.MEDIUM: 1,
            Role.WITCH: 1,
            Role.HUNTER: 1,
            Role.GUARD: 1,
            Role.VILLAGER: 4,
            Role.WEREWOLF: 3,
            Role.MECHANICAL_WOLF: 1,
        }
        for role, n in expect.items():
            if c[role] != n:
                problems.append(f"{label}: 12人配置错误 {role}={c[role]} 期望{n}")

    # 对局进行中：普通狼不应看到机械狼身份（终局全员亮身份除外）
    if s.phase != "ended":
        for w in s.players:
            if w.role != Role.WEREWOLF or not w.alive:
                continue
            view = eng.view_for(w.sid)
            for pl in view["players"]:
                if pl.get("role") == "mechanical_wolf":
                    problems.append(f"{label}: 普通狼看到了机械狼身份 seat={pl['seat']}")

        # 已学习后机械狼私有信息应有身份
        for m in s.players:
            if m.role != Role.MECHANICAL_WOLF or not m.alive:
                continue
            view = eng.view_for(m.sid)
            mech = (view.get("you") or {}).get("mech") or {}
            if s.mech_learned and not mech.get("learned_role_zh"):
                problems.append(f"{label}: 机械狼已学习但视角无身份")

        # 机械狼不应在存活时看到普通狼身份（互不认）
        for m in s.players:
            if m.role != Role.MECHANICAL_WOLF or not m.alive:
                continue
            view = eng.view_for(m.sid)
            for pl in view["players"]:
                if pl.get("role") == "werewolf" and pl.get("seat") != m.seat:
                    problems.append(f"{label}: 机械狼看到了普通狼身份 seat={pl['seat']}")

    if s.phase == "ended":
        alive = s.alive_players()
        wolves = [p for p in alive if is_wolf_role(p.role)]
        gods = [p for p in alive if is_god_role(p.role)]
        villagers = [p for p in alive if is_villager_role(p.role)]
        if s.winner == "好人阵营" and wolves:
            problems.append(f"{label}: 好人胜但仍有狼存活 {[p.seat for p in wolves]}")
        if s.winner == "狼人阵营":
            if not wolves:
                problems.append(f"{label}: 狼人胜但场上已无狼")
            elif gods and villagers:
                problems.append(
                    f"{label}: 狼人胜但神与民都还在 "
                    f"gods={[p.seat for p in gods]} villagers={[p.seat for p in villagers]}"
                )
        if s.winner is None:
            problems.append(f"{label}: ended 但无 winner")

    return problems


def simulate_one(seed: int, players: int = 12) -> dict:
    random.seed(seed)
    rm = RoomManager()
    state = rm.create_room("host", "Host")
    eng = GameEngine(state)
    err = eng.fill_bots(players)
    if err:
        raise SimError(err)
    # 全部改成 bot，房主也当 bot 逻辑上由 drive 操作；保留一个人类 sid 方便权限
    for p in state.players:
        if p.sid != "host":
            p.is_bot = True
        else:
            p.is_bot = False

    eng.start()
    problems = validate_invariants(eng, "start")

    # 中途多点抽查
    mid_problems: list[str] = []
    s = state
    for step in range(300):
        if s.phase == "ended":
            break
        if step in (3, 8, 15, 25, 40):
            mid_problems.extend(validate_invariants(eng, f"mid{step}"))
        # 单步推进（复用 drive 逻辑的一小段）
        before = (s.phase, s.day, len(s.log))
        try:
            # 只推进一步：bots + 若需要房主则行动一次
            eng.run_bots()
            if s.phase == "ended":
                break
            me = s.player_by_sid("host")
            assert me is not None
            acts = eng._available_actions(me)
            t = acts.get("type")
            if s.phase == "day_announce":
                eng.ack_announce("host")
            elif s.phase == "day_talk":
                if acts.get("can_explode") and random.random() < 0.05:
                    eng.wolf_explode("host")
                else:
                    eng.advance_to_vote("host")
            elif t == "day_double_explode":
                if acts.get("can_explode") and random.random() < 0.25:
                    eng.wolf_explode("host")
                elif acts.get("can_pass"):
                    eng.explode_pass("host")
                elif acts.get("can_host_skip"):
                    eng.explode_skip_window("host")
            elif acts.get("can_explode") and t in (
                "sheriff_run",
                "sheriff_withdraw",
                "sheriff_elect",
                "vote",
                "wait",
            ) and random.random() < 0.06:
                eng.wolf_explode("host")
            elif t == "guard":
                targets = acts.get("targets") or []
                (eng.guard_skip("host") if not targets else eng.guard_protect("host", random.choice(targets)))
            elif t == "wolf_kill":
                eng.wolf_kill("host", random.choice(acts["targets"]))
            elif t == "mech_learn":
                must = acts.get("must_learn") or s.day == 1
                if must or random.random() < 0.8:
                    eng.mech_learn("host", random.choice(acts["targets"]))
                else:
                    eng.mech_learn("host", None)
            elif t == "sheriff_run":
                eng.sheriff_run("host", random.random() < 0.4)
            elif t == "sheriff_withdraw":
                eng.sheriff_withdraw("host", random.random() < 0.2)
            elif t == "sheriff_elect":
                targets = acts.get("targets") or []
                eng.sheriff_vote("host", random.choice(targets + [0]) if targets else 0)
            elif t == "sheriff_transfer":
                targets = acts.get("targets") or []
                eng.sheriff_transfer(
                    "host", random.choice(targets) if targets and random.random() < 0.7 else None
                )
            elif t == "medium_check":
                eng.medium_check("host", random.choice(acts["targets"]))
            elif t == "seer_check":
                eng.seer_check("host", random.choice(acts["targets"]))
            elif t == "witch_act":
                err = eng.witch_act("host")
                if err:
                    raise SimError(err)
            elif t == "vote":
                targets = acts.get("targets") or []
                eng.vote("host", random.choice(targets + [0]) if targets else 0)
            elif t == "hunter_status":
                eng.hunter_status_ack("host")
            elif t == "hunter_shot":
                eng.hunter_shoot("host", None)
            eng.run_bots()
        except SimError:
            raise
        after = (s.phase, s.day, len(s.log))
        if after == before and s.phase not in ("ended",):
            # 允许 day_talk 等房主；若已是 wait 夜阶段且无变化则卡死
            if s.phase not in ("day_talk", "day_announce"):
                can = any(
                    eng._available_actions(p).get("type")
                    not in ("wait", "spectate", "none", "day_talk")
                    for p in s.players
                )
                if not can:
                    raise SimError(f"卡死于 {s.phase}")
        if step > 280:
            raise SimError(f"步数过多停在 {s.phase}")

    problems.extend(mid_problems)
    problems.extend(validate_invariants(eng, "end"))
    # 去重
    problems = list(dict.fromkeys(problems))

    return {
        "seed": seed,
        "winner": state.winner,
        "day": state.day,
        "phase": state.phase,
        "deaths_log": [x for x in state.log if "出局" in x or "同守同救" in x],
        "mech_learned": state.mech_learned,
        "mech_role": state.mech_learned_role.value if state.mech_learned_role else None,
        "problems": problems,
        "ok": state.phase == "ended" and not problems,
    }


def main() -> None:
    n_games = int(sys.argv[1]) if len(sys.argv) > 1 else 50
    results = []
    failures = []
    for i in range(n_games):
        seed = 1000 + i
        try:
            r = simulate_one(seed, 12)
            results.append(r)
            if not r["ok"]:
                failures.append(r)
                print(f"[FAIL] seed={seed} phase={r['phase']} winner={r['winner']} problems={r['problems']}")
            else:
                print(
                    f"[OK] seed={seed} day={r['day']} winner={r['winner']} "
                    f"mech_learn={r['mech_role']}"
                )
        except Exception as e:
            failures.append({"seed": seed, "error": str(e), "trace": traceback.format_exc()})
            print(f"[CRASH] seed={seed} {e}")
            print(traceback.format_exc())

    print("\n======== SUMMARY ========")
    print(f"games: {n_games}, ok: {sum(1 for r in results if r.get('ok'))}, "
          f"fail/crash: {len(failures)}")
    winners = Counter(r.get("winner") for r in results if r.get("ok"))
    print(f"winners: {dict(winners)}")
    same_save = sum(
        1
        for r in results
        for line in r.get("deaths_log", [])
        if "同守同救" in line
    )
    print(f"games with 同守同救 events in log lines: {same_save}")
    if failures:
        print("\nIssues found:")
        for f in failures:
            print(f"  - {f}")
    else:
        print(f"No blocking issues in {n_games} simulations.")


if __name__ == "__main__":
    main()
