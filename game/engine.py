"""房间管理与狼人杀游戏引擎（含 12 人机械狼通灵师板）。"""

from __future__ import annotations

import random
import string
from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

from .roles import (
    ROLE_NAME_ZH,
    Camp,
    Role,
    is_god_role,
    is_villager_role,
    is_wolf_role,
    role_list_for_count,
)


PHASE_ZH = {
    "lobby": "大厅等待",
    "night_guard": "夜晚 · 守卫守护",
    "night_werewolf": "夜晚 · 狼人行动",
    "night_mech_learn": "夜晚 · 机械狼学习",
    "night_medium": "夜晚 · 通灵师查验",
    "night_seer": "夜晚 · 预言家查验",
    "night_witch": "夜晚 · 女巫行动",
    "night_hunter": "夜晚 · 猎人知情",
    "day_announce": "白天 · 公布昨夜",
    "sheriff_run": "白天 · 上警报名",
    "sheriff_withdraw": "白天 · 警上退水",
    "sheriff_elect": "白天 · 警下投票",
    "sheriff_transfer": "警徽移交",
    "day_talk": "白天 · 发言讨论",
    "day_vote": "白天 · 投票放逐",
    "day_double_explode": "白天 · 双爆窗口",
    "hunter_shot": "猎人开枪",
    "ended": "游戏结束",
}

# 普通狼人可自爆的阶段（机械狼不能自爆）
EXPLODE_PHASES = frozenset(
    {
        "sheriff_run",
        "sheriff_withdraw",
        "sheriff_elect",
        "sheriff_transfer",
        "day_talk",
        "day_vote",
        "day_double_explode",
    }
)

BOT_NAMES = [
    "阿月", "阿影", "阿森", "阿夜", "阿川", "阿星", "阿岚", "阿泽",
    "阿霜", "阿衡", "阿野", "阿朔",
]


@dataclass
class Player:
    sid: str
    name: str
    seat: int
    role: Role | None = None
    alive: bool = True
    ready: bool = False
    is_bot: bool = False

    def public_dict(
        self, reveal_role: bool = False, *, is_sheriff: bool = False
    ) -> dict[str, Any]:
        data = {
            "seat": self.seat,
            "name": self.name,
            "alive": self.alive,
            "ready": self.ready,
            "is_bot": self.is_bot,
            "is_sheriff": is_sheriff,
        }
        if reveal_role and self.role is not None:
            data["role"] = self.role.value
            data["role_zh"] = ROLE_NAME_ZH[self.role]
        return data


@dataclass
class GameState:
    room_code: str
    host_sid: str
    players: list[Player] = field(default_factory=list)
    phase: str = "lobby"
    day: int = 0
    winner: str | None = None
    log: list[str] = field(default_factory=list)

    wolf_votes: dict[str, int] = field(default_factory=dict)
    seer_check: int | None = None
    seer_result: str | None = None
    witch_save: bool | None = None
    witch_poison: int | None = None
    witch_poison_source: int | None = None  # 下毒者座位（反弹用）
    witch_has_save: bool = True
    witch_has_poison: bool = True
    night_victim: int | None = None
    knife_pierces_shield: bool = False  # 本夜狼刀是否破盾（机械双刀狼）
    night_deaths: list[int] = field(default_factory=list)
    day_votes: dict[str, int] = field(default_factory=dict)
    pending_hunter_seat: int | None = None
    last_hunter_from: str | None = None
    # 猎人夜间知情：sid -> {text, can_shoot, died, reason}
    hunter_night_info: dict[str, dict[str, Any]] = field(default_factory=dict)
    hunter_night_ack: dict[str, bool] = field(default_factory=dict)

    # 守卫
    guard_protect: int | None = None
    last_guard_seat: int | None = None  # 真人守卫昨晚守护

    # 机械狼
    mech_learned: bool = False
    mech_learned_role: Role | None = None
    mech_learned_seat: int | None = None
    mech_skill_from_day: int = 0  # >= 此天数技能生效（学习次夜）
    mech_has_hunter: bool = False  # 学猎人：死后可开枪（被毒除外；学到当晚死亡也可开枪）
    mech_poison_left: bool = False
    mech_guard_protect: int | None = None
    mech_last_guard_seat: int | None = None
    mech_skip_learn_tonight: bool = False
    witch_acted: bool = False
    mech_witch_acted: bool = False
    medium_acted: bool = False

    # 警长
    sheriff_seat: int | None = None
    sheriff_elected: bool = False
    sheriff_votes: dict[str, int] = field(default_factory=dict)
    # 上警：sid -> True上警 / False不上警
    sheriff_run_choice: dict[str, bool] = field(default_factory=dict)
    # 当前仍在警上的座位
    sheriff_candidates: list[int] = field(default_factory=list)
    # 退水阶段：警上 sid -> True退水 / False继续竞选
    sheriff_withdraw_choice: dict[str, bool] = field(default_factory=dict)
    # 警长死后：移交结束后去向 "day_talk" | "night" | "hunter"
    after_sheriff_next: str | None = None
    pending_hunter_after_sheriff: int | None = None

    # 自爆 / 双爆吞警徽
    explode_count: int = 0  # 同一次白天连锁（已选出警长后）的自爆次数
    explode_passes: dict[str, bool] = field(default_factory=dict)
    election_explode_count: int = 0  # 警长竞选跨天累计自爆次数（双爆吞徽）
    sheriff_paused: bool = False  # 竞选因首爆暂停，次日续办
    sheriff_resume_phase: str | None = None  # "sheriff_withdraw" | "sheriff_elect"

    # 天亮公布后待续：猎人 / 交徽 / 进入白天
    pending_after_announce: dict[str, Any] | None = None
    # 首夜死讯延后：警徽落地或首日狼人自爆后再公开宣布
    first_night_announce_pending: bool = False
    deferred_night_logs: list[str] = field(default_factory=list)
    # 首夜毒药暂缓生效：被毒者仍算存活，竞选中狼人可自爆「吞毒」
    deferred_poison_deaths: dict[int, str] = field(default_factory=dict)
    # 猎人开枪结束后的去向（day_flow / night），优先于 last_hunter_from
    after_hunter_next: str | None = None

    def player_by_sid(self, sid: str) -> Player | None:
        for p in self.players:
            if p.sid == sid:
                return p
        return None

    def player_by_seat(self, seat: int) -> Player | None:
        for p in self.players:
            if p.seat == seat:
                return p
        return None

    def alive_players(self) -> list[Player]:
        return [p for p in self.players if p.alive]

    def alive_by_role(self, role: Role) -> list[Player]:
        return [p for p in self.alive_players() if p.role == role]

    def add_log(self, msg: str) -> None:
        self.log.append(msg)
        if len(self.log) > 100:
            self.log = self.log[-100:]


class GameEngine:
    def __init__(self, state: GameState):
        self.s = state

    # ---------- 机械狼辅助 ----------
    def _alive_normal_wolves(self) -> list[Player]:
        return self.s.alive_by_role(Role.WEREWOLF)

    def _alive_mech(self) -> list[Player]:
        return self.s.alive_by_role(Role.MECHANICAL_WOLF)

    def _knife_actors(self) -> list[Player]:
        """今晚谁持有狼刀。普通狼在则小狼出刀；全灭后机械狼持刀。"""
        normals = self._alive_normal_wolves()
        if normals:
            return normals
        # 普通狼人全灭后，机械狼获得狼刀（学狼则为破盾双刀）
        return self._alive_mech()

    def _mech_skills_ready(self) -> bool:
        return (
            self.s.mech_learned
            and self.s.mech_learned_role is not None
            and self.s.day >= self.s.mech_skill_from_day
        )

    def _mech_is_dual_wolf(self) -> bool:
        """学到狼人：队友死后持破盾刀。"""
        return (
            self._mech_skills_ready()
            and self.s.mech_learned_role == Role.WEREWOLF
            and bool(self._alive_mech())
            and not self._alive_normal_wolves()
        )

    def _mech_guard_covers(self, seat: int) -> bool:
        return (
            self._mech_skills_ready()
            and self.s.mech_learned_role == Role.GUARD
            and self.s.mech_guard_protect is not None
            and self.s.mech_guard_protect > 0
            and self.s.mech_guard_protect == seat
        )

    def _medium_check_result(self, target: Player) -> str:
        """通灵师看到的真实身份文案（含机械狼伪装）。"""
        if target.role == Role.MECHANICAL_WOLF:
            if self.s.mech_learned and self.s.mech_learned_role is not None:
                return ROLE_NAME_ZH[self.s.mech_learned_role]
            return "狼人"
        assert target.role is not None
        return ROLE_NAME_ZH[target.role]

    def _can_shoot_as_hunter(self, p: Player) -> bool:
        if p.role == Role.HUNTER:
            return True
        # 机械猎人：学到后即可在死亡时开枪（含学习当晚），被毒除外
        if p.role == Role.MECHANICAL_WOLF and self.s.mech_has_hunter:
            return True
        return False

    # ---------- 开局 / 夜晚流程 ----------
    def start(self) -> None:
        n = len(self.s.players)
        roles = role_list_for_count(n)
        random.shuffle(roles)
        for player, role in zip(self.s.players, roles):
            player.role = role
            player.alive = True
        self.s.day = 0
        self.s.winner = None
        self.s.witch_has_save = True
        self.s.witch_has_poison = True
        self.s.pending_hunter_seat = None
        self.s.last_guard_seat = None
        self.s.sheriff_seat = None
        self.s.sheriff_elected = False
        self.s.sheriff_votes.clear()
        self.s.sheriff_run_choice.clear()
        self.s.sheriff_candidates = []
        self.s.sheriff_withdraw_choice.clear()
        self.s.after_sheriff_next = None
        self.s.pending_hunter_after_sheriff = None
        self.s.explode_count = 0
        self.s.explode_passes.clear()
        self.s.election_explode_count = 0
        self.s.sheriff_paused = False
        self.s.sheriff_resume_phase = None
        self.s.pending_after_announce = None
        self.s.first_night_announce_pending = False
        self.s.deferred_night_logs.clear()
        self.s.deferred_poison_deaths.clear()
        self.s.after_hunter_next = None
        self.s.mech_learned = False
        self.s.mech_learned_role = None
        self.s.mech_learned_seat = None
        self.s.mech_skill_from_day = 0
        self.s.mech_has_hunter = False
        self.s.mech_poison_left = False
        self.s.mech_last_guard_seat = None
        board = "「机械狼·通灵师」进阶板" if n == 12 else "标准板"
        self.s.add_log(f"游戏开始（{board}），共 {n} 名玩家，进入第 1 夜。")
        self._begin_night()

    def _begin_night(self) -> None:
        self.s.day += 1
        self.s.explode_count = 0
        self.s.explode_passes.clear()
        self.s.wolf_votes.clear()
        self.s.seer_check = None
        self.s.seer_result = None
        self.s.witch_save = None
        self.s.witch_poison = None
        self.s.witch_poison_source = None
        self.s.night_victim = None
        self.s.knife_pierces_shield = False
        self.s.night_deaths = []
        self.s.day_votes.clear()
        self.s.guard_protect = None
        self.s.mech_guard_protect = None
        self.s.mech_skip_learn_tonight = False
        self.s.witch_acted = False
        self.s.mech_witch_acted = False
        self.s.medium_acted = False
        self.s.hunter_night_info.clear()
        self.s.hunter_night_ack.clear()
        self.s.add_log(f"—— 第 {self.s.day} 夜 ——")
        self._enter_guard_phase()

    def _enter_guard_phase(self) -> None:
        guards = self.s.alive_by_role(Role.GUARD)
        mech_guard = (
            self._alive_mech()
            and self._mech_skills_ready()
            and self.s.mech_learned_role == Role.GUARD
        )
        if guards or mech_guard:
            self.s.phase = "night_guard"
        else:
            self._after_guard()

    def guard_protect(self, sid: str, target_seat: int) -> str | None:
        if self.s.phase != "night_guard":
            return "当前不是守卫阶段"
        me = self.s.player_by_sid(sid)
        if not me or not me.alive:
            return "行动无效"
        target = self.s.player_by_seat(target_seat)
        if not target or not target.alive:
            return "守护目标无效"

        # 真人守卫
        if me.role == Role.GUARD:
            if self.s.last_guard_seat == target_seat:
                return "不能连续两晚守护同一人"
            self.s.guard_protect = target_seat
            self.s.add_log("守卫已完成守护。")
            # 若机械狼也要守护，等双方；否则进入下一阶段
            if not (
                self._alive_mech()
                and self._mech_skills_ready()
                and self.s.mech_learned_role == Role.GUARD
                and self.s.mech_guard_protect is None
            ):
                self.s.last_guard_seat = target_seat
                self._after_guard()
            else:
                self.s.last_guard_seat = target_seat
            return None

        # 机械狼学到的守卫
        if (
            me.role == Role.MECHANICAL_WOLF
            and self._mech_skills_ready()
            and self.s.mech_learned_role == Role.GUARD
        ):
            if self.s.mech_last_guard_seat == target_seat:
                return "不能连续两晚守护同一人"
            self.s.mech_guard_protect = target_seat
            self.s.mech_last_guard_seat = target_seat
            self.s.add_log("守护完成。")
            # 若真人守卫还没动且存活
            real = self.s.alive_by_role(Role.GUARD)
            if real and self.s.guard_protect is None:
                return None
            self._after_guard()
            return None

        return "只有守卫可以守护"

    def guard_skip(self, sid: str) -> str | None:
        """守卫空守（不推荐，但允许）。"""
        if self.s.phase != "night_guard":
            return "当前不是守卫阶段"
        me = self.s.player_by_sid(sid)
        if not me or not me.alive:
            return "行动无效"
        if me.role == Role.GUARD:
            self.s.guard_protect = -1  # 空守标记
            self.s.add_log("守卫选择空守。")
            if not (
                self._alive_mech()
                and self._mech_skills_ready()
                and self.s.mech_learned_role == Role.GUARD
                and self.s.mech_guard_protect is None
            ):
                self._after_guard()
            return None
        if me.role == Role.MECHANICAL_WOLF and self.s.mech_learned_role == Role.GUARD:
            self.s.mech_guard_protect = -1
            if self.s.alive_by_role(Role.GUARD) and self.s.guard_protect is None:
                return None
            self._after_guard()
            return None
        return "无权空守"

    def _after_guard(self) -> None:
        actors = self._knife_actors()
        if actors:
            self.s.phase = "night_werewolf"
        else:
            self.s.night_victim = None
            self._after_wolves()

    def wolf_kill(self, sid: str, target_seat: int) -> str | None:
        if self.s.phase != "night_werewolf":
            return "当前不是狼人行动阶段"
        me = self.s.player_by_sid(sid)
        actors = self._knife_actors()
        if not me or not me.alive or me not in actors:
            return "你今晚没有狼刀"
        target = self.s.player_by_seat(target_seat)
        if not target or not target.alive:
            return "目标无效"
        if me.sid == target.sid:
            return "不能刀自己"
        # 普通狼人间不能互刀；可刀机械狼
        if me.role == Role.WEREWOLF and target.role == Role.WEREWOLF:
            return "不能刀狼人队友"
        self.s.wolf_votes[sid] = target_seat
        if me.role == Role.MECHANICAL_WOLF and self._mech_is_dual_wolf():
            self.s.add_log(f"{me.seat} 号（机械双刀）选择了袭击目标。")
        else:
            self.s.add_log(f"{me.seat} 号参与了袭击表决。")

        if all(w.sid in self.s.wolf_votes for w in actors):
            self._resolve_wolf_votes()
            self._after_wolves()
        return None

    def _resolve_wolf_votes(self) -> None:
        counts: dict[int, int] = {}
        for seat in self.s.wolf_votes.values():
            counts[seat] = counts.get(seat, 0) + 1
        max_v = max(counts.values())
        candidates = [s for s, c in counts.items() if c == max_v]
        self.s.night_victim = random.choice(candidates)
        self.s.knife_pierces_shield = self._mech_is_dual_wolf()
        if self.s.knife_pierces_shield:
            self.s.add_log("袭击目标已选定（机械双刀狼破盾刀，守卫挡不住）。")
        else:
            self.s.add_log("袭击目标已选定。")

    def _after_wolves(self) -> None:
        # 机械狼学习（未学习且存活）
        mechs = self._alive_mech()
        if mechs and not self.s.mech_learned:
            self.s.phase = "night_mech_learn"
            return
        self._after_mech_learn()

    def mech_learn(
        self, sid: str, target_seat: int | None
    ) -> tuple[str | None, dict[str, Any] | None]:
        """返回 (错误信息, 仅机械狼可见的学习结果)。"""
        if self.s.phase != "night_mech_learn":
            return "当前不是机械狼学习阶段", None
        me = self.s.player_by_sid(sid)
        if not me or not me.alive or me.role != Role.MECHANICAL_WOLF:
            return "只有机械狼可以学习", None
        if self.s.mech_learned:
            return "本局已经学习过", None
        if target_seat is None or target_seat == 0:
            if self.s.day == 1:
                return "第一夜必须学习技能，不能跳过", None
            self.s.add_log("机械狼选择本夜不学习。")
            self._after_mech_learn()
            return None, {"skipped": True}
        target = self.s.player_by_seat(target_seat)
        if not target or not target.alive:
            return "学习目标无效", None
        if target.sid == me.sid:
            return "不能学习自己", None
        assert target.role is not None
        self.s.mech_learned = True
        self.s.mech_learned_role = target.role
        self.s.mech_learned_seat = target_seat
        self.s.mech_skill_from_day = self.s.day + 1
        role_zh = ROLE_NAME_ZH[target.role]
        self.s.add_log("机械狼完成了一次学习。")
        # 统一：学习当晚不算，从第二天晚上（次夜）起才可使用技能
        if target.role == Role.HUNTER:
            self.s.mech_has_hunter = True
        elif target.role == Role.WITCH:
            self.s.mech_poison_left = True
        if target.role == Role.HUNTER:
            skill_detail = "死亡可开枪（被毒除外）；学到当晚若非毒死亡也可开枪，其余夜间技能从第二天晚上起"
        elif target.role == Role.WITCH:
            skill_detail = "仅有一瓶毒药，无解药；从第二天晚上起才可使用"
        elif target.role == Role.MEDIUM:
            skill_detail = "每晚可查验一人真实身份；从第二天晚上起才可使用"
        elif target.role == Role.GUARD:
            skill_detail = "每晚守护一人；被守者吃毒则免疫并反弹；从第二天晚上起才可使用"
        elif target.role == Role.WEREWOLF:
            skill_detail = "机械双刀：队友全灭后开破盾刀；从第二天晚上起就绪"
        elif target.role == Role.VILLAGER:
            skill_detail = "平民无夜间技能"
        else:
            skill_detail = "从第二天晚上起才可使用"
        skill_when = skill_detail
        note = (
            f"你学习了 {target_seat} 号（{target.name}），"
            f"真实身份是【{role_zh}】。{skill_detail}。"
        )
        me._mech_private_note = note  # type: ignore[attr-defined]
        info = {
            "seat": target_seat,
            "name": target.name,
            "role": target.role.value,
            "role_zh": role_zh,
            "skill_when": skill_when,
            "note": note,
        }
        self._after_mech_learn()
        return None, info

    def _after_mech_learn(self) -> None:
        if self.s.alive_by_role(Role.MEDIUM) or (
            self._alive_mech()
            and self._mech_skills_ready()
            and self.s.mech_learned_role == Role.MEDIUM
        ):
            self.s.phase = "night_medium"
            return
        if self.s.alive_by_role(Role.SEER):
            self.s.phase = "night_seer"
            return
        self._after_check()

    def medium_check(self, sid: str, target_seat: int) -> tuple[str | None, str | None]:
        if self.s.phase != "night_medium":
            return "当前不是通灵师阶段", None
        me = self.s.player_by_sid(sid)
        if not me or not me.alive:
            return "行动无效", None
        is_real = me.role == Role.MEDIUM
        is_mech = (
            me.role == Role.MECHANICAL_WOLF
            and self._mech_skills_ready()
            and self.s.mech_learned_role == Role.MEDIUM
        )
        if not is_real and not is_mech:
            return "只有通灵师可以查验", None
        target = self.s.player_by_seat(target_seat)
        if not target or not target.alive:
            return "目标无效", None
        if target.sid == sid:
            return "不能查验自己", None
        result = self._medium_check_result(target)
        self.s.seer_check = target_seat
        self.s.seer_result = result
        self.s.medium_acted = True
        self.s.add_log(f"通灵师查验了 {target_seat} 号玩家。")
        self._after_check()
        return None, result

    def seer_check(self, sid: str, target_seat: int) -> tuple[str | None, str | None]:
        if self.s.phase != "night_seer":
            return "当前不是预言家阶段", None
        me = self.s.player_by_sid(sid)
        if not me or not me.alive or me.role != Role.SEER:
            return "只有存活预言家可以查验", None
        target = self.s.player_by_seat(target_seat)
        if not target or not target.alive:
            return "目标无效", None
        if target.sid == sid:
            return "不能查验自己", None
        result = "狼人" if is_wolf_role(target.role) else "好人"
        # 未学习机械狼对预言家也显示狼人；已学习则仍按狼营（阵营验）
        self.s.seer_check = target_seat
        self.s.seer_result = result
        self.s.add_log(f"预言家查验了 {target_seat} 号玩家。")
        self._after_check()
        return None, result

    def _after_check(self) -> None:
        self.s.witch_acted = False
        self.s.mech_witch_acted = False
        if self._real_witch_needs_action() or self._mech_needs_witch_action():
            self.s.phase = "night_witch"
        else:
            self._resolve_night()

    def witch_act(
        self,
        sid: str,
        use_save: bool = False,
        poison_seat: int | None = None,
    ) -> str | None:
        if self.s.phase != "night_witch":
            return "当前不是女巫阶段"
        me = self.s.player_by_sid(sid)
        if not me or not me.alive:
            return "行动无效"

        # 机械狼毒（只有毒药，无解药）
        if me.role == Role.MECHANICAL_WOLF:
            if self.s.mech_witch_acted:
                return "你本夜已行动"
            if not (
                self._mech_skills_ready()
                and self.s.mech_learned_role == Role.WITCH
                and self.s.mech_poison_left
            ):
                return "你还没有毒药技能"
            if use_save:
                return "机械狼学到的女巫技能只有毒药"
            if poison_seat is None:
                self.s.add_log("毒药未使用。")
            else:
                target = self.s.player_by_seat(poison_seat)
                if not target or not target.alive:
                    return "毒杀目标无效"
                if self.s.witch_poison is None:
                    self.s.witch_poison = poison_seat
                    self.s.witch_poison_source = me.seat
                    self.s.mech_poison_left = False
                    self.s.add_log(f"有玩家对 {poison_seat} 号使用了毒药。")
            self.s.mech_witch_acted = True
            self._try_finish_witch_phase()
            return None

        if me.role != Role.WITCH:
            return "只有女巫可以行动"
        if self.s.witch_acted:
            return "你本夜已行动"
        if use_save and poison_seat is not None:
            return "同一晚只能使用一瓶药"
        if use_save:
            if not self.s.witch_has_save:
                return "解药已用完"
            if self.s.night_victim is None:
                return "今夜无人被刀，无需解药"
            # 首夜不能自救（机械狼通灵师板常见规则）
            if self.s.day == 1 and self.s.night_victim == me.seat:
                return "首夜不能自救"
            self.s.witch_save = True
            self.s.witch_has_save = False
            self.s.add_log("女巫使用了解药。")
        if poison_seat is not None:
            if not self.s.witch_has_poison:
                return "毒药已用完"
            target = self.s.player_by_seat(poison_seat)
            if not target or not target.alive:
                return "毒杀目标无效"
            if self.s.witch_poison is None:
                self.s.witch_poison = poison_seat
                self.s.witch_poison_source = me.seat
                self.s.witch_has_poison = False
                self.s.add_log(f"女巫对 {poison_seat} 号使用了毒药。")
        if not use_save and poison_seat is None:
            self.s.add_log("女巫选择不开药。")
        self.s.witch_acted = True
        self._try_finish_witch_phase()
        return None

    def _mech_needs_witch_action(self) -> bool:
        return bool(
            self._alive_mech()
            and self._mech_skills_ready()
            and self.s.mech_learned_role == Role.WITCH
            and self.s.mech_poison_left
            and not self.s.mech_witch_acted
        )

    def _real_witch_needs_action(self) -> bool:
        witches = self.s.alive_by_role(Role.WITCH)
        if not witches or self.s.witch_acted:
            return False
        return self.s.witch_has_save or self.s.witch_has_poison

    def _try_finish_witch_phase(self) -> None:
        if self._real_witch_needs_action() or self._mech_needs_witch_action():
            return
        self._resolve_night()

    def _is_protected(self, seat: int) -> bool:
        """有效守护（空守 -1 不算）。"""
        for g in (self.s.guard_protect, self.s.mech_guard_protect):
            if g is not None and g > 0 and g == seat:
                return True
        return False

    def _kill(self, seat: int, reason: str, *, public_log: bool = True) -> None:
        p = self.s.player_by_seat(seat)
        if not p or not p.alive:
            return
        p.alive = False
        self.s.night_deaths.append(seat)
        if public_log:
            role_zh = ROLE_NAME_ZH.get(p.role, "?") if p.role else "?"
            self.s.add_log(f"{seat} 号（{p.name}）因{reason}出局，身份是{role_zh}。")

    def _night_public_log(self, msg: str) -> None:
        """首夜结算细节延后到正式公布；次夜起直接写公开日志。"""
        if self.s.day == 1:
            self.s.deferred_night_logs.append(msg)
        else:
            self.s.add_log(msg)

    def _resolve_night(self) -> None:
        """夜间结算：狼刀 / 守卫 / 解药 / 同守同救 / 毒药 / 机械守卫反弹。"""
        death_reason: dict[int, str] = {}
        victim = self.s.night_victim
        saved = bool(self.s.witch_save)
        guarded = victim is not None and self._is_protected(victim)
        if self.s.day == 1:
            self.s.deferred_night_logs.clear()
        if guarded and self.s.knife_pierces_shield:
            self._night_public_log(
                f"{victim} 号虽有守护，但机械双刀狼破盾刀穿透，守护无效。"
            )
            guarded = False

        if victim is not None:
            if saved and guarded:
                # 同守同救：盾与解药落在同一刀口上 → 死亡
                death_reason[victim] = "同守同救"
                self._night_public_log(
                    f"{victim} 号同时被守护与解救（同守同救），死亡。"
                )
            elif saved:
                self._night_public_log(f"{victim} 号被解药救下。")
            elif guarded:
                self._night_public_log(f"{victim} 号被守护，抵御了袭击。")
            else:
                death_reason[victim] = "狼人袭击"

        poison = self.s.witch_poison
        if poison is not None:
            if self._mech_guard_covers(poison):
                # 机械守卫：挡毒并反弹给下毒者
                self._night_public_log(
                    f"{poison} 号被机械守卫守护，免疫毒药；毒药反弹。"
                )
                src = self.s.witch_poison_source
                if src is not None and src not in death_reason:
                    src_p = self.s.player_by_seat(src)
                    if src_p and src_p.alive:
                        death_reason[src] = "毒药反弹"
                        self._night_public_log(
                            f"{src} 号被反弹毒药击杀。"
                        )
            elif poison not in death_reason:
                # 普通守卫挡不住毒；若已因刀口死亡则保留原原因
                death_reason[poison] = "毒药"
                if poison == victim and (saved or guarded) and not (
                    saved and guarded
                ):
                    self._night_public_log(
                        f"{poison} 号虽躲过刀口，仍死于毒药。"
                    )

        self.s.night_deaths = []
        if self.s.day == 1:
            self.s.deferred_poison_deaths.clear()
        hunter_trigger: int | None = None
        death_reasons_for_hunter: dict[int, str] = {}
        # 首夜死讯延后公开：结算时不写公开身份日志
        silent_public = self.s.day == 1
        for seat, reason in death_reason.items():
            p = self.s.player_by_seat(seat)
            if not p or not p.alive:
                continue
            death_reasons_for_hunter[seat] = reason
            # 猎人/机械猎人：刀死或同守同救可开枪；毒杀/反弹毒不可开枪
            if self._can_shoot_as_hunter(p) and reason in ("狼人袭击", "同守同救"):
                hunter_trigger = seat
            # 双爆板「吞毒」：首夜毒药暂不杀掉，竞选中被毒狼人仍可自爆吞掉该毒
            if silent_public and reason in ("毒药", "毒药反弹"):
                self.s.night_deaths.append(seat)
                self.s.deferred_poison_deaths[seat] = reason
                self.s.deferred_night_logs.append(
                    f"{seat} 号（{p.name}）因{reason}出局，身份是"
                    f"{ROLE_NAME_ZH.get(p.role, '?') if p.role else '?'}。"
                )
                continue
            self._kill(seat, reason, public_log=not silent_public)
            if silent_public:
                self.s.deferred_night_logs.append(
                    f"{seat} 号（{p.name}）因{reason}出局，身份是"
                    f"{ROLE_NAME_ZH.get(p.role, '?') if p.role else '?'}。"
                )

        # 若有可开枪猎人，必须先走知情/开枪，不能提前判胜（否则枪被吞）
        if hunter_trigger is None and self._check_win():
            self.s.pending_after_announce = None
            self.s.first_night_announce_pending = False
            self.s.phase = "ended"
            return

        # 猎人夜间知情后：次夜起直接公布；首日先上警，警徽落地/自爆后再公布
        self.s.pending_after_announce = {
            "hunter_seat": hunter_trigger,
            "hunter_from": "night",
            "default_next": "day_flow",
        }
        if self.s.day == 1:
            self.s.first_night_announce_pending = True
        self._start_hunter_night_phase(death_reasons_for_hunter, hunter_trigger)

    def _is_hunter_role_player(self, p: Player) -> bool:
        if p.role == Role.HUNTER:
            return True
        return p.role == Role.MECHANICAL_WOLF and self.s.mech_has_hunter

    def _start_hunter_night_phase(
        self, death_reasons: dict[int, str], hunter_trigger: int | None
    ) -> None:
        """每晚猎人环节：告知开枪情况（存活/可开枪/不可开枪）。"""
        self.s.hunter_night_info.clear()
        self.s.hunter_night_ack.clear()
        # 本夜开始时具备猎人枪的人：当前仍在场上的记录（含刚死）
        for p in self.s.players:
            if not self._is_hunter_role_player(p):
                continue
            # 整晚从未存活过的跳过（开局就没这人）
            died = p.seat in death_reasons
            if not died and not p.alive:
                continue
            reason = death_reasons.get(p.seat)
            can_shoot = bool(
                died
                and self._can_shoot_as_hunter(p)
                and reason in ("狼人袭击", "同守同救")
            )
            if not died and p.alive:
                text = (
                    f"{p.seat} 号猎人环节：你今夜存活，枪支可用。"
                    "若被刀或同守同救出局可开枪；若被毒则不能开枪。"
                )
            elif can_shoot:
                text = (
                    f"{p.seat} 号猎人环节：你因【{reason}】出局，可以开枪带走一人。"
                )
            elif died:
                text = (
                    f"{p.seat} 号猎人环节：你因【{reason}】出局，不能开枪。"
                )
            else:
                continue
            self.s.hunter_night_info[p.sid] = {
                "text": text,
                "can_shoot": can_shoot,
                "died": died,
                "reason": reason,
                "seat": p.seat,
            }

        if not self.s.hunter_night_info:
            self._enter_day_announce_after_hunter_night()
            return

        self.s.phase = "night_hunter"
        self.s.add_log("进入猎人夜间环节（仅猎人可见开枪情况）。")

    def hunter_status_ack(self, sid: str) -> str | None:
        if self.s.phase != "night_hunter":
            return "当前不是猎人知情环节"
        if sid not in self.s.hunter_night_info:
            return "你本夜没有猎人知情操作"
        if sid in self.s.hunter_night_ack:
            return "你已确认过"
        self.s.hunter_night_ack[sid] = True
        if all(s in self.s.hunter_night_ack for s in self.s.hunter_night_info):
            self._enter_day_announce_after_hunter_night()
        return None

    def _enter_day_announce_after_hunter_night(self) -> None:
        self.s.hunter_night_info.clear()
        self.s.hunter_night_ack.clear()
        # 首日：先上警，警徽落地或狼人自爆后再公布昨夜
        if self.s.day == 1 and self.s.first_night_announce_pending:
            self.s.add_log(
                "天亮了。首日先进行警长竞选；警徽落地或狼人自爆后再公布昨夜情况。"
            )
            self._enter_day_flow()
            return
        self._start_day_announce()

    def _apply_deferred_poison_deaths(self) -> None:
        """正式公布前：兑现尚未被自爆吞掉的首夜毒药。"""
        for seat, reason in list(self.s.deferred_poison_deaths.items()):
            p = self.s.player_by_seat(seat)
            if p and p.alive:
                # 日志已在 deferred_night_logs 中，此处只改存活
                p.alive = False
                if seat not in self.s.night_deaths:
                    self.s.night_deaths.append(seat)
            self.s.deferred_poison_deaths.pop(seat, None)

    def _swallow_poison_if_any(self, seat: int) -> bool:
        """竞选自爆吞毒：撤销该座位的首夜毒药死亡。毒药仍算已使用。"""
        if seat not in self.s.deferred_poison_deaths:
            return False
        reason = self.s.deferred_poison_deaths.pop(seat)
        self.s.night_deaths = [x for x in self.s.night_deaths if x != seat]
        # 去掉延后日志里对应毒杀行，避免公布时仍出现
        needle = f"{seat} 号"
        self.s.deferred_night_logs = [
            line
            for line in self.s.deferred_night_logs
            if not (needle in line and reason in line)
        ]
        self.s.add_log(
            f"{seat} 号自爆吞毒：昨夜【{reason}】被吞掉，不再生效（女巫药已消耗）。"
        )
        return True

    def _start_day_announce(self) -> None:
        """正式公布昨夜死亡（含首日延后宣布）。"""
        self.s.first_night_announce_pending = False
        self._apply_deferred_poison_deaths()
        if self.s.deferred_night_logs:
            for line in self.s.deferred_night_logs:
                self.s.add_log(line)
            self.s.deferred_night_logs.clear()
        self.s.phase = "day_announce"
        if not self.s.night_deaths:
            self.s.add_log("昨夜是平安夜，无人死亡。")
        else:
            seats = "、".join(str(x) for x in self.s.night_deaths)
            self.s.add_log(f"公布昨夜情况：死亡 {seats} 号。")
        pending = self.s.pending_after_announce or {}
        if pending.get("hunter_seat") is None and self._check_win():
            self.s.pending_after_announce = None

    def _after_sheriff_badge_settled(self) -> None:
        """警徽落地（当选/流失/无人上警）后：若有首夜待公布则先宣布。"""
        if self.s.first_night_announce_pending:
            pending = self.s.pending_after_announce or {
                "hunter_seat": None,
                "hunter_from": "night",
                "default_next": "day_flow",
            }
            pending["default_next"] = "day_flow"
            self.s.pending_after_announce = pending
            self._start_day_announce()
            return
        self.s.phase = "day_talk"
        self.s.add_log("进入白天讨论。")

    def _continue_after_deaths(
        self,
        *,
        hunter_seat: int | None,
        hunter_from: str | None,
        default_next: str,
    ) -> None:
        """死亡后的链式流程：警长移交 → 猎人开枪 → 白天/夜晚。"""
        if self._sheriff_needs_transfer():
            self.s.after_sheriff_next = (
                "hunter" if hunter_seat is not None else default_next
            )
            self.s.pending_hunter_after_sheriff = hunter_seat
            self.s.last_hunter_from = hunter_from
            self.s.after_hunter_next = default_next
            self.s.phase = "sheriff_transfer"
            self.s.add_log(
                f"{self.s.sheriff_seat} 号警长出局，请移交或撕毁警徽。"
            )
            return
        if hunter_seat is not None:
            self.s.pending_hunter_seat = hunter_seat
            self.s.last_hunter_from = hunter_from
            self.s.after_hunter_next = default_next
            self.s.phase = "hunter_shot"
            self.s.add_log(f"{hunter_seat} 号可以开枪。")
            return
        if default_next == "night":
            self._begin_night()
        else:
            self._enter_day_flow()

    def _sheriff_needs_transfer(self) -> bool:
        if self.s.sheriff_seat is None:
            return False
        p = self.s.player_by_seat(self.s.sheriff_seat)
        return p is not None and not p.alive

    def _enter_day_flow(self) -> None:
        """天亮后：首日上警；若竞选被自爆暂停则次日续办；否则讨论。"""
        if not self.s.sheriff_elected:
            if self.s.sheriff_paused and self.s.sheriff_resume_phase:
                resume = self.s.sheriff_resume_phase
                self.s.sheriff_paused = False
                self.s.sheriff_votes.clear()
                if resume == "sheriff_withdraw":
                    self.s.sheriff_withdraw_choice.clear()
                    self.s.phase = "sheriff_withdraw"
                    self.s.add_log(
                        "继续警长竞选 · 退水环节（再有狼人自爆将【双爆吞警徽】）。"
                        f" 当前警上：{'、'.join(str(x) for x in self.s.sheriff_candidates) or '无'}。"
                    )
                else:
                    self.s.phase = "sheriff_elect"
                    self.s.add_log(
                        "继续警长竞选 · 警下投票（再有狼人自爆将【双爆吞警徽】）。"
                        f" 候选人：{'、'.join(str(x) for x in self.s.sheriff_candidates)}。"
                    )
                return
            self.s.sheriff_votes.clear()
            self.s.sheriff_run_choice.clear()
            self.s.sheriff_candidates = []
            self.s.sheriff_withdraw_choice.clear()
            self.s.election_explode_count = 0
            self.s.sheriff_resume_phase = None
            self.s.phase = "sheriff_run"
            self.s.add_log("进入警长环节：请选择【上警】或【不上警】。")
            return
        self.s.phase = "day_talk"
        self.s.add_log("进入白天讨论。")

    def ack_announce(self, sid: str) -> str | None:
        if self.s.phase != "day_announce":
            return "当前不是公布阶段"
        if sid != self.s.host_sid:
            return "只有房主可以确认昨夜结果"
        pending = self.s.pending_after_announce or {
            "hunter_seat": None,
            "hunter_from": None,
            "default_next": "day_flow",
        }
        self.s.pending_after_announce = None
        self._continue_after_deaths(
            hunter_seat=pending.get("hunter_seat"),
            hunter_from=pending.get("hunter_from"),
            default_next=pending.get("default_next") or "day_flow",
        )
        return None

    def _candidate_seats(self) -> list[int]:
        return list(self.s.sheriff_candidates)

    def _is_candidate_seat(self, seat: int) -> bool:
        return seat in self.s.sheriff_candidates

    def sheriff_run(self, sid: str, run: bool) -> str | None:
        """上警报名：run=True 上警，False 不上警（成为警下）。"""
        if self.s.phase != "sheriff_run":
            return "当前不是上警报名阶段"
        me = self.s.player_by_sid(sid)
        if not me or not me.alive:
            return "只有存活玩家可以报名"
        if sid in self.s.sheriff_run_choice:
            return "你已经做过上警选择"
        self.s.sheriff_run_choice[sid] = run
        self.s.add_log(
            f"{me.seat} 号选择了{'上警' if run else '不上警'}。"
        )
        alive = self.s.alive_players()
        if all(p.sid in self.s.sheriff_run_choice for p in alive):
            self._after_sheriff_run()
        return None

    def _after_sheriff_run(self) -> None:
        cands = [
            p.seat
            for p in self.s.alive_players()
            if self.s.sheriff_run_choice.get(p.sid) is True
        ]
        self.s.sheriff_candidates = cands
        if not cands:
            self.s.sheriff_elected = True
            self.s.sheriff_seat = None
            self.s.add_log("无人上警，本局无警长。")
            self._after_sheriff_badge_settled()
            return
        self.s.sheriff_withdraw_choice.clear()
        self.s.phase = "sheriff_withdraw"
        seats = "、".join(str(x) for x in cands)
        self.s.add_log(
            f"上警玩家：{seats} 号。警上可选择【继续竞选】或【退水】；警下等待。"
        )

    def sheriff_withdraw(self, sid: str, withdraw: bool) -> str | None:
        """警上退水：withdraw=True 退水，False 继续竞选。"""
        if self.s.phase != "sheriff_withdraw":
            return "当前不是退水阶段"
        me = self.s.player_by_sid(sid)
        if not me or not me.alive:
            return "行动无效"
        if me.seat not in self.s.sheriff_candidates:
            return "只有警上玩家可以退水/确认竞选"
        if sid in self.s.sheriff_withdraw_choice:
            return "你已经做过退水选择"
        self.s.sheriff_withdraw_choice[sid] = withdraw
        if withdraw:
            self.s.sheriff_candidates = [
                s for s in self.s.sheriff_candidates if s != me.seat
            ]
            self.s.add_log(f"{me.seat} 号退水，不再竞选警长。")
        else:
            self.s.add_log(f"{me.seat} 号确认继续竞选。")

        # 所有仍在警上的人（按报名时的警上）都要表态；已退水的也算表态过
        original_cands = [
            p
            for p in self.s.alive_players()
            if self.s.sheriff_run_choice.get(p.sid) is True
        ]
        if all(p.sid in self.s.sheriff_withdraw_choice for p in original_cands):
            self._after_sheriff_withdraw()
        return None

    def _after_sheriff_withdraw(self) -> None:
        cands = [s for s in self.s.sheriff_candidates]
        if not cands:
            self.s.sheriff_elected = True
            self.s.sheriff_seat = None
            self.s.add_log("全部退水，本局无警长。")
            self._after_sheriff_badge_settled()
            return
        if len(cands) == 1:
            seat = cands[0]
            p = self.s.player_by_seat(seat)
            self.s.sheriff_elected = True
            self.s.sheriff_seat = seat
            self.s.add_log(
                f"仅剩 {seat} 号（{p.name if p else '?'}）在警上，直接当选警长（1.5票权）。"
            )
            self._after_sheriff_badge_settled()
            return
        self.s.sheriff_votes.clear()
        self.s.phase = "sheriff_elect"
        seats = "、".join(str(x) for x in cands)
        self.s.add_log(
            f"进入警下投票：候选人 {seats} 号。仅警下可投票，警上不可投票。"
        )

    def sheriff_vote(self, sid: str, target_seat: int) -> str | None:
        """警下投票选警长。警上不可投票。"""
        if self.s.phase != "sheriff_elect":
            return "当前不是警下投票阶段"
        me = self.s.player_by_sid(sid)
        if not me or not me.alive:
            return "只有存活的警下玩家可以投票"
        if me.seat in self.s.sheriff_candidates:
            return "警上玩家不能投票，只能等待结果（可先退水）"
        if target_seat != 0:
            if target_seat not in self.s.sheriff_candidates:
                return "只能投票给仍在警上的候选人"
            target = self.s.player_by_seat(target_seat)
            if not target or not target.alive:
                return "投票目标无效"
        self.s.sheriff_votes[sid] = target_seat
        # 只有警下需要投完
        below = [
            p
            for p in self.s.alive_players()
            if p.seat not in self.s.sheriff_candidates
        ]
        if not below:
            # 极端情况：全员都在警上（理论上退水后不会进投票）
            self._resolve_sheriff_election()
            return None
        if all(p.sid in self.s.sheriff_votes for p in below):
            self._resolve_sheriff_election()
        return None

    def _resolve_sheriff_election(self) -> None:
        counts: dict[int, int] = {}
        for seat in self.s.sheriff_votes.values():
            if seat == 0:
                continue
            if seat not in self.s.sheriff_candidates:
                continue
            counts[seat] = counts.get(seat, 0) + 1
        self.s.sheriff_elected = True
        if not counts:
            self.s.sheriff_seat = None
            self.s.add_log("警下全员弃权，本局无警长。")
        else:
            max_v = max(counts.values())
            top = [s for s, c in counts.items() if c == max_v]
            if len(top) > 1:
                self.s.sheriff_seat = None
                self.s.add_log(
                    f"警长竞选平票（{'、'.join(map(str, top))}），警徽流失。"
                )
            else:
                self.s.sheriff_seat = top[0]
                p = self.s.player_by_seat(top[0])
                name = p.name if p else "?"
                self.s.add_log(
                    f"{top[0]} 号（{name}）当选警长（投票权 1.5票）。"
                )
        self.s.sheriff_candidates = []
        self._after_sheriff_badge_settled()

    def sheriff_transfer(self, sid: str, target_seat: int | None) -> str | None:
        if self.s.phase != "sheriff_transfer":
            return "当前不是警徽移交阶段"
        if self.s.sheriff_seat is None:
            return "没有警徽可移交"
        me = self.s.player_by_sid(sid)
        if not me or me.seat != self.s.sheriff_seat:
            return "只有出局的警长可以移交警徽"
        if target_seat is None or target_seat == 0:
            self.s.add_log(f"{me.seat} 号撕毁警徽。")
            self.s.sheriff_seat = None
        else:
            target = self.s.player_by_seat(target_seat)
            if not target or not target.alive:
                return "移交目标无效"
            if target.seat == me.seat:
                return "不能移交给自己"
            self.s.sheriff_seat = target.seat
            self.s.add_log(
                f"{me.seat} 号将警徽移交给 {target.seat} 号（{target.name}）。"
            )
        next_step = self.s.after_sheriff_next or "day_flow"
        hunter = self.s.pending_hunter_after_sheriff
        self.s.after_sheriff_next = None
        self.s.pending_hunter_after_sheriff = None
        if next_step == "hunter" and hunter is not None:
            self.s.pending_hunter_seat = hunter
            self.s.phase = "hunter_shot"
            self.s.add_log(f"{hunter} 号可以开枪。")
        elif next_step == "night":
            self._begin_night()
        else:
            self._enter_day_flow()
        return None

    def _can_wolf_explode(self, me: Player) -> bool:
        pending_poison = (
            self.s.first_night_announce_pending
            and me.seat in self.s.deferred_poison_deaths
        )
        return (
            (me.alive or pending_poison)
            and me.role == Role.WEREWOLF
            and self.s.phase in EXPLODE_PHASES
            and me.sid not in self.s.explode_passes
        )

    def _in_sheriff_election(self) -> bool:
        return (not self.s.sheriff_elected) and self.s.phase in {
            "sheriff_run",
            "sheriff_withdraw",
            "sheriff_elect",
        }

    def _day_kill(self, seat: int, reason: str) -> None:
        p = self.s.player_by_seat(seat)
        if not p or not p.alive:
            return
        p.alive = False
        role_zh = ROLE_NAME_ZH.get(p.role, "?") if p.role else "?"
        self.s.add_log(f"{seat} 号（{p.name}）因{reason}出局，身份是{role_zh}。")
        if seat in self.s.sheriff_candidates:
            self.s.sheriff_candidates = [
                s for s in self.s.sheriff_candidates if s != seat
            ]

    def _swallow_badge(self, reason: str) -> None:
        self.s.sheriff_seat = None
        self.s.sheriff_elected = True
        self.s.sheriff_candidates = []
        self.s.sheriff_paused = False
        self.s.sheriff_resume_phase = None
        self.s.after_sheriff_next = None
        self.s.pending_hunter_after_sheriff = None
        self.s.add_log(reason or "警徽作废，本局不再有警长。")

    def _pause_sheriff_election(self) -> None:
        """竞选首爆：保存警上名单，次日续办；若候选归 0/1 则当场结算。"""
        phase = self.s.phase
        if phase == "sheriff_run":
            for p in self.s.alive_players():
                if p.sid not in self.s.sheriff_run_choice:
                    self.s.sheriff_run_choice[p.sid] = False
            self.s.sheriff_candidates = [
                p.seat
                for p in self.s.alive_players()
                if self.s.sheriff_run_choice.get(p.sid) is True
            ]
            resume = "sheriff_withdraw"
        elif phase == "sheriff_withdraw":
            resume = "sheriff_withdraw"
        else:
            resume = "sheriff_elect"

        cands = [s for s in self.s.sheriff_candidates]
        if len(cands) == 0:
            self.s.sheriff_elected = True
            self.s.sheriff_seat = None
            self.s.sheriff_paused = False
            self.s.sheriff_resume_phase = None
            self.s.add_log("自爆后无人留在警上，警徽流失。进入黑夜。")
            self._after_explode_to_night()
            return
        if len(cands) == 1:
            seat = cands[0]
            self.s.sheriff_elected = True
            self.s.sheriff_seat = seat
            self.s.sheriff_paused = False
            self.s.sheriff_resume_phase = None
            self.s.sheriff_candidates = []
            p = self.s.player_by_seat(seat)
            name = p.name if p else "?"
            self.s.add_log(f"自爆后仅剩 {seat} 号（{name}），直接当选警长。进入黑夜。")
            self._after_explode_to_night()
            return

        self.s.sheriff_paused = True
        self.s.sheriff_resume_phase = resume
        self.s.sheriff_votes.clear()
        if resume == "sheriff_withdraw":
            self.s.sheriff_withdraw_choice.clear()
        self.s.add_log(
            f"警长竞选因自爆暂停（已保存警上：{'、'.join(str(x) for x in cands)}）。"
            "公布后进入黑夜；次日继续竞选，若再自爆则【双爆吞警徽】。"
        )
        self._after_explode_to_night()

    def _after_explode_to_night(self) -> None:
        if self._check_win():
            return
        # 首日自爆：先公布昨夜，再（猎人开枪后）入夜
        if self.s.first_night_announce_pending:
            pending = self.s.pending_after_announce or {
                "hunter_seat": None,
                "hunter_from": "night",
                "default_next": "night",
            }
            pending["default_next"] = "night"
            self.s.pending_after_announce = pending
            self.s.add_log("狼人自爆，现公布首夜情况，随后进入黑夜。")
            self._start_day_announce()
            return
        if self._sheriff_needs_transfer():
            self.s.after_sheriff_next = "night"
            self.s.pending_hunter_after_sheriff = None
            self.s.phase = "sheriff_transfer"
            self.s.add_log(
                f"{self.s.sheriff_seat} 号警长已出局，请移交或撕毁警徽后进入黑夜。"
            )
            return
        self._begin_night()

    def wolf_explode(self, sid: str) -> str | None:
        """普通狼人自爆。竞选中：首爆暂停次日续办，次爆吞徽；白天：可接双爆吞徽。
        双爆板支持首夜「吞毒」：被毒狼人在竞选中仍可自爆并撤销该毒杀。"""
        me = self.s.player_by_sid(sid)
        if not me:
            return "只有存活玩家可以自爆"
        # 首夜暂缓毒杀的狼人仍视为可自爆（吞毒）
        pending_poison = me.seat in self.s.deferred_poison_deaths
        if not me.alive and not (
            pending_poison and self.s.first_night_announce_pending
        ):
            return "只有存活玩家可以自爆"
        if me.role == Role.MECHANICAL_WOLF:
            return "机械狼不能自爆"
        if me.role != Role.WEREWOLF:
            return "只有普通狼人可以自爆"
        if self.s.phase not in EXPLODE_PHASES:
            return "当前阶段不能自爆"
        if sid in self.s.explode_passes:
            return "你已选择不双爆"

        self.s.day_votes.clear()
        self.s.sheriff_votes.clear()
        seat = me.seat
        in_election = self._in_sheriff_election()
        # 竞选中自爆可吞掉作用在自己身上的首夜毒药
        if in_election and self.s.first_night_announce_pending:
            self._swallow_poison_if_any(seat)
        # 若此前因毒暂缓未死，这里按自爆出局
        if me.alive:
            self._day_kill(seat, "自爆")
        else:
            self.s.add_log(f"{seat} 号（{me.name}）因自爆出局，身份是狼人。")

        # —— 警长竞选中的双爆吞警徽（先结算徽再判胜负）——
        if in_election:
            self.s.election_explode_count += 1
            self.s.explode_passes.clear()
            if self.s.election_explode_count >= 2:
                self._swallow_badge("双爆吞警徽！警长竞选作废，本局不再有警长。")
                self.s.election_explode_count = 0
                self.s.explode_count = 0
                if self._check_win():
                    return None
                self._after_explode_to_night()
                return None
            if self._check_win():
                return None
            self._pause_sheriff_election()
            return None

        # —— 已选出警长后的白天自爆：给同日双爆窗口 ——
        self.s.explode_count += 1
        self.s.explode_passes.clear()

        if self.s.explode_count >= 2:
            if self.s.sheriff_seat is not None:
                self.s.sheriff_seat = None
                self.s.add_log("双爆吞警徽！警徽作废，本局不再有警长。")
            else:
                self.s.add_log("双爆成立（当前无警徽可吞），直接进入黑夜。")
            self.s.explode_count = 0
            self.s.explode_passes.clear()
            if self._check_win():
                return None
            self._after_explode_to_night()
            return None

        if self._check_win():
            return None

        self.s.phase = "day_double_explode"
        self.s.add_log(
            f"{seat} 号狼人自爆！其余普通狼人可选择【双爆吞警徽】；"
            "若无人双爆，则进入交徽（如有）或黑夜。"
        )
        if not self._alive_normal_wolves():
            self._finish_explode_window()
        return None

    def explode_pass(self, sid: str) -> str | None:
        """双爆窗口：普通狼选择不双爆。"""
        if self.s.phase != "day_double_explode":
            return "当前不是双爆窗口"
        me = self.s.player_by_sid(sid)
        if not me or not me.alive or me.role != Role.WEREWOLF:
            return "只有存活的普通狼人可以表态"
        if sid in self.s.explode_passes:
            return "你已经表态过"
        self.s.explode_passes[sid] = True
        self.s.add_log(f"{me.seat} 号选择不双爆。")
        wolves = self._alive_normal_wolves()
        if wolves and all(w.sid in self.s.explode_passes for w in wolves):
            self._finish_explode_window()
        return None

    def explode_skip_window(self, sid: str) -> str | None:
        """房主跳过双爆窗口（无人再爆）。"""
        if self.s.phase != "day_double_explode":
            return "当前不是双爆窗口"
        if sid != self.s.host_sid:
            return "只有房主可以跳过双爆窗口"
        self.s.add_log("房主确认：无人双爆，结束双爆窗口。")
        self._finish_explode_window()
        return None

    def _finish_explode_window(self) -> None:
        self.s.explode_count = 0
        self.s.explode_passes.clear()
        self._after_explode_to_night()

    def advance_to_vote(self, sid: str) -> str | None:
        if self.s.phase != "day_talk":
            return "当前不是讨论阶段"
        if sid != self.s.host_sid:
            return "只有房主可以结束讨论进入投票"
        self.s.day_votes.clear()
        self.s.phase = "day_vote"
        self.s.add_log("进入投票阶段。")
        return None

    def vote(self, sid: str, target_seat: int) -> str | None:
        if self.s.phase != "day_vote":
            return "当前不是投票阶段"
        me = self.s.player_by_sid(sid)
        if not me or not me.alive:
            return "只有存活玩家可以投票"
        if target_seat != 0:
            target = self.s.player_by_seat(target_seat)
            if not target or not target.alive:
                return "投票目标无效"
            if target.sid == sid:
                return "不能投自己"
        self.s.day_votes[sid] = target_seat
        alive = self.s.alive_players()
        if all(p.sid in self.s.day_votes for p in alive):
            self._resolve_vote()
        return None

    def _resolve_vote(self) -> None:
        # 票权：普通 1.0，警长 1.5（用十分制：10 / 15）
        counts: dict[int, int] = {}
        for sid, seat in self.s.day_votes.items():
            if seat == 0:
                continue
            voter = self.s.player_by_sid(sid)
            weight = 15 if voter and voter.seat == self.s.sheriff_seat else 10
            counts[seat] = counts.get(seat, 0) + weight
        if not counts:
            self.s.add_log("全员弃权，今日无人出局。")
            self._begin_night()
            return
        max_v = max(counts.values())
        top = [s for s, c in counts.items() if c == max_v]
        if len(top) > 1:
            detail = "、".join(
                f"{s}号({counts[s]/10:g}票)" for s in top
            )
            self.s.add_log(f"平票（{detail}），今日无人出局。")
            self._begin_night()
            return
        seat = top[0]
        p = self.s.player_by_seat(seat)
        assert p is not None
        can_shoot = self._can_shoot_as_hunter(p)
        p.alive = False
        role_zh = ROLE_NAME_ZH.get(p.role, "?") if p.role else "?"
        self.s.add_log(
            f"{seat} 号（{p.name}）被放逐（{counts[seat]/10:g}票），身份是{role_zh}。"
        )
        # 猎人可开枪时先开枪，再判胜（避免票出猎人后直接结束）
        if not can_shoot and self._check_win():
            return
        self._continue_after_deaths(
            hunter_seat=seat if can_shoot else None,
            hunter_from="vote",
            default_next="night",
        )

    def hunter_shoot(self, sid: str, target_seat: int | None) -> str | None:
        if self.s.phase != "hunter_shot":
            return "当前不是开枪阶段"
        me = self.s.player_by_sid(sid)
        if not me or me.seat != self.s.pending_hunter_seat:
            return "只有出局的猎人（或学到猎人的机械狼）可以开枪"
        if target_seat is None or target_seat == 0:
            self.s.add_log(f"{me.seat} 号选择不开枪。")
            self.s.pending_hunter_seat = None
            if self._check_win():
                return None
            self._after_hunter()
            return None
        target = self.s.player_by_seat(target_seat)
        if not target or not target.alive:
            return "开枪目标无效"
        target.alive = False
        role_zh = ROLE_NAME_ZH.get(target.role, "?") if target.role else "?"
        self.s.add_log(
            f"开枪带走了 {target_seat} 号（{target.name}），身份是{role_zh}。"
        )
        self.s.pending_hunter_seat = None
        # 若带走警长，需先交警徽
        if self._check_win():
            return None
        if self._sheriff_needs_transfer():
            self.s.after_sheriff_next = (
                "day_flow" if self.s.last_hunter_from == "night" else "night"
            )
            self.s.phase = "sheriff_transfer"
            self.s.add_log(
                f"{self.s.sheriff_seat} 号警长被带走，请移交或撕毁警徽。"
            )
            return None
        self._after_hunter()
        return None

    def _after_hunter(self) -> None:
        nxt = self.s.after_hunter_next
        self.s.after_hunter_next = None
        if nxt is None:
            nxt = "day_flow" if self.s.last_hunter_from == "night" else "night"
        if nxt == "night":
            self._begin_night()
        else:
            self._enter_day_flow()

    def _check_win(self) -> bool:
        """胜负：好人屠狼；狼人屠边（屠光神牌或屠光平民）。"""
        alive = self.s.alive_players()
        wolves = [p for p in alive if is_wolf_role(p.role)]
        gods = [p for p in alive if is_god_role(p.role)]
        villagers = [p for p in alive if is_villager_role(p.role)]
        if not wolves:
            self.s.winner = "好人阵营"
            self.s.phase = "ended"
            self.s.add_log("好人阵营获胜！（狼人全灭）")
            return True
        # 屠边：神牌全灭或平民全灭（仍有狼存活）
        if not gods:
            self.s.winner = "狼人阵营"
            self.s.phase = "ended"
            self.s.add_log("狼人阵营获胜！（屠神）")
            return True
        if not villagers:
            self.s.winner = "狼人阵营"
            self.s.phase = "ended"
            self.s.add_log("狼人阵营获胜！（屠民）")
            return True
        return False

    def view_for(self, sid: str) -> dict[str, Any]:
        me = self.s.player_by_sid(sid)
        reveal_all = self.s.phase == "ended"
        players = []
        for p in self.s.players:
            show_role = reveal_all or (me is not None and p.sid == me.sid)
            # 普通狼人互认；机械狼不与狼队互认
            if (
                me
                and me.role == Role.WEREWOLF
                and p.role == Role.WEREWOLF
                and me.alive
            ):
                show_role = True
            data = p.public_dict(
                reveal_role=show_role,
                is_sheriff=(p.seat == self.s.sheriff_seat),
            )
            if self.s.phase in (
                "sheriff_run",
                "sheriff_withdraw",
                "sheriff_elect",
            ):
                data["is_candidate"] = p.seat in self.s.sheriff_candidates or (
                    self.s.phase == "sheriff_run"
                    and self.s.sheriff_run_choice.get(p.sid) is True
                )
            players.append(data)

        private: dict[str, Any] = {}
        if me and me.role:
            private["role"] = me.role.value
            private["role_zh"] = ROLE_NAME_ZH[me.role]
            private["seat"] = me.seat
            private["alive"] = me.alive
            if me.role in (Role.MEDIUM, Role.SEER) and self.s.seer_result and self.s.seer_check:
                private["check_last"] = {
                    "seat": self.s.seer_check,
                    "result": self.s.seer_result,
                }
            if me.role == Role.WITCH:
                private["witch"] = {
                    "has_save": self.s.witch_has_save,
                    "has_poison": self.s.witch_has_poison,
                    "night_victim": self.s.night_victim
                    if self.s.phase == "night_witch"
                    else None,
                }
            if me.role == Role.GUARD:
                private["guard"] = {
                    "last_protect": self.s.last_guard_seat,
                }
            if me.role == Role.MECHANICAL_WOLF:
                private["mech"] = {
                    "learned": self.s.mech_learned,
                    "learned_role": self.s.mech_learned_role.value
                    if self.s.mech_learned_role
                    else None,
                    "learned_role_zh": ROLE_NAME_ZH[self.s.mech_learned_role]
                    if self.s.mech_learned_role
                    else None,
                    "learned_seat": self.s.mech_learned_seat,
                    "skills_ready": self._mech_skills_ready(),
                    "has_knife": me in self._knife_actors()
                    and self.s.phase == "night_werewolf",
                    "has_hunter": self.s.mech_has_hunter,
                    "poison_left": self.s.mech_poison_left,
                    "dual_wolf": self._mech_is_dual_wolf(),
                    "pierce_knife": self._mech_is_dual_wolf(),
                    "note": getattr(me, "_mech_private_note", None),
                }
            if me.role == Role.WEREWOLF and self.s.phase == "night_werewolf":
                private["my_wolf_vote"] = self.s.wolf_votes.get(sid)
            if self.s.phase == "night_hunter" and sid in self.s.hunter_night_info:
                private["hunter_night"] = self.s.hunter_night_info[sid]

        return {
            "room_code": self.s.room_code,
            "phase": self.s.phase,
            "phase_zh": PHASE_ZH.get(self.s.phase, self.s.phase),
            "day": self.s.day,
            "winner": self.s.winner,
            "players": players,
            "log": list(self.s.log),
            "you": private,
            "actions": self._available_actions(me),
            "is_host": sid == self.s.host_sid,
            # 首日上警期间隐藏死讯列表，正式公布阶段再展示
            "night_deaths": (
                []
                if self.s.first_night_announce_pending
                and self.s.phase != "day_announce"
                else list(self.s.night_deaths)
            ),
            "first_night_announce_pending": self.s.first_night_announce_pending,
            "pending_hunter_seat": self.s.pending_hunter_seat,
            "sheriff_seat": self.s.sheriff_seat,
            "sheriff_candidates": list(self.s.sheriff_candidates),
            "sheriff_paused": self.s.sheriff_paused,
            "election_explode_count": self.s.election_explode_count,
            "board": "mech12" if len(self.s.players) == 12 else "standard",
            "free_seats": self._free_seats() if self.s.phase == "lobby" else [],
            "can_pick_seat": self.s.phase == "lobby",
        }

    def _annotate_explode(self, me: Player, acts: dict[str, Any]) -> dict[str, Any]:
        if self._can_wolf_explode(me):
            acts = dict(acts)
            acts["can_explode"] = True
        return acts

    def _available_actions(self, me: Player | None) -> dict[str, Any]:
        acts = self._available_actions_core(me)
        if me and me.alive:
            return self._annotate_explode(me, acts)
        return acts

    def _available_actions_core(self, me: Player | None) -> dict[str, Any]:
        if not me:
            return {"type": "none"}
        phase = self.s.phase
        if phase == "lobby":
            return {"type": "lobby", "can_start": me.sid == self.s.host_sid}

        # 出局警长仍可移交警徽（存活狼人仍可在交徽时自爆）
        if phase == "sheriff_transfer" and me.seat == self.s.sheriff_seat:
            return {
                "type": "sheriff_transfer",
                "targets": [p.seat for p in self.s.alive_players()],
            }

        if phase == "hunter_shot" and me.seat == self.s.pending_hunter_seat:
            return {
                "type": "hunter_shot",
                "targets": [p.seat for p in self.s.alive_players()],
            }

        if phase == "night_hunter" and me.sid in self.s.hunter_night_info:
            info = self.s.hunter_night_info[me.sid]
            if me.sid in self.s.hunter_night_ack:
                return {
                    "type": "wait",
                    "hint": "已确认开枪情况，等待其他猎人",
                }
            return {
                "type": "hunter_status",
                "text": info.get("text"),
                "can_shoot": info.get("can_shoot"),
                "died": info.get("died"),
                "reason": info.get("reason"),
            }

        if not me.alive:
            return {"type": "spectate"}

        if phase == "day_double_explode":
            if me.role == Role.WEREWOLF:
                if me.sid in self.s.explode_passes:
                    return {
                        "type": "wait",
                        "hint": "已选择不双爆，等待其他狼人 / 房主确认",
                    }
                return {
                    "type": "day_double_explode",
                    "can_explode": True,
                    "can_pass": True,
                    "can_host_skip": me.sid == self.s.host_sid,
                }
            if me.sid == self.s.host_sid:
                return {
                    "type": "day_double_explode",
                    "can_host_skip": True,
                }
            return {
                "type": "wait",
                "hint": "狼人自爆后的双爆窗口：等待普通狼人决定是否双爆吞警徽",
            }

        if phase == "sheriff_run" and me.alive:
            if me.sid in self.s.sheriff_run_choice:
                return {"type": "wait", "hint": "已报名，等待其他人"}
            return {"type": "sheriff_run"}

        if phase == "sheriff_withdraw" and me.alive:
            if me.seat in self.s.sheriff_candidates:
                if me.sid in self.s.sheriff_withdraw_choice:
                    return {"type": "wait", "hint": "已表态，等待其他警上"}
                return {
                    "type": "sheriff_withdraw",
                    "candidates": list(self.s.sheriff_candidates),
                }
            return {
                "type": "wait",
                "hint": "你是警下，等待警上决定是否退水",
                "candidates": list(self.s.sheriff_candidates),
            }

        if phase == "sheriff_elect" and me.alive:
            if me.seat in self.s.sheriff_candidates:
                return {
                    "type": "wait",
                    "hint": "你在警上，不能投票，等待警下投票",
                    "candidates": list(self.s.sheriff_candidates),
                }
            if me.sid in self.s.sheriff_votes:
                return {"type": "wait", "hint": "已投票，等待其他警下"}
            return {
                "type": "sheriff_elect",
                "targets": list(self.s.sheriff_candidates),
                "candidates": list(self.s.sheriff_candidates),
            }

        if phase == "night_guard":
            if me.role == Role.GUARD and me.alive:
                banned = self.s.last_guard_seat
                targets = [
                    p.seat
                    for p in self.s.alive_players()
                    if p.seat != banned
                ]
                return {"type": "guard", "targets": targets, "can_skip": True}
            if (
                me.role == Role.MECHANICAL_WOLF
                and self._mech_skills_ready()
                and self.s.mech_learned_role == Role.GUARD
                and me.alive
            ):
                banned = self.s.mech_last_guard_seat
                targets = [
                    p.seat for p in self.s.alive_players() if p.seat != banned
                ]
                return {"type": "guard", "targets": targets, "can_skip": True}

        if phase == "night_werewolf" and me in self._knife_actors() and me.alive:
            if me.role == Role.WEREWOLF:
                targets = [
                    p.seat
                    for p in self.s.alive_players()
                    if p.role != Role.WEREWOLF
                ]
            else:
                targets = [p.seat for p in self.s.alive_players() if p.sid != me.sid]
            return {"type": "wolf_kill", "targets": targets}

        if phase == "night_mech_learn" and me.role == Role.MECHANICAL_WOLF and me.alive:
            targets = [p.seat for p in self.s.alive_players() if p.sid != me.sid]
            return {
                "type": "mech_learn",
                "targets": targets,
                "must_learn": self.s.day == 1,
            }

        if phase == "night_medium" and me.alive:
            if me.role == Role.MEDIUM or (
                me.role == Role.MECHANICAL_WOLF
                and self._mech_skills_ready()
                and self.s.mech_learned_role == Role.MEDIUM
            ):
                targets = [p.seat for p in self.s.alive_players() if p.sid != me.sid]
                return {"type": "medium_check", "targets": targets}

        if phase == "night_seer" and me.role == Role.SEER and me.alive:
            targets = [p.seat for p in self.s.alive_players() if p.sid != me.sid]
            return {"type": "seer_check", "targets": targets}

        if phase == "night_witch" and me.alive:
            if me.role == Role.WITCH and not self.s.witch_acted:
                return {
                    "type": "witch_act",
                    "has_save": self.s.witch_has_save,
                    "has_poison": self.s.witch_has_poison,
                    "victim": self.s.night_victim,
                    "poison_targets": [
                        p.seat for p in self.s.alive_players() if p.sid != me.sid
                    ],
                }
            if (
                me.role == Role.MECHANICAL_WOLF
                and not self.s.mech_witch_acted
                and self._mech_skills_ready()
                and self.s.mech_learned_role == Role.WITCH
                and self.s.mech_poison_left
            ):
                return {
                    "type": "witch_act",
                    "has_save": False,
                    "has_poison": True,
                    "victim": None,
                    "poison_targets": [
                        p.seat for p in self.s.alive_players() if p.sid != me.sid
                    ],
                    "mech_poison_only": True,
                }

        if phase == "day_talk":
            return {"type": "day_talk", "can_end_talk": me.sid == self.s.host_sid}
        if phase == "day_vote" and me.alive:
            return {
                "type": "vote",
                "targets": [p.seat for p in self.s.alive_players() if p.sid != me.sid],
                "is_sheriff": me.seat == self.s.sheriff_seat,
            }
        if phase == "day_announce":
            return {"type": "wait"}
        if phase == "ended":
            return {"type": "ended", "winner": self.s.winner}
        return {"type": "wait"}

    def reset_to_lobby(self) -> None:
        for p in self.s.players:
            p.role = None
            p.alive = True
            p.ready = False
            if hasattr(p, "_mech_private_note"):
                delattr(p, "_mech_private_note")
        self.s.phase = "lobby"
        self.s.day = 0
        self.s.winner = None
        self.s.wolf_votes.clear()
        self.s.seer_check = None
        self.s.seer_result = None
        self.s.witch_save = None
        self.s.witch_poison = None
        self.s.witch_poison_source = None
        self.s.witch_has_save = True
        self.s.witch_has_poison = True
        self.s.night_victim = None
        self.s.knife_pierces_shield = False
        self.s.night_deaths = []
        self.s.day_votes.clear()
        self.s.pending_hunter_seat = None
        self.s.last_hunter_from = None
        self.s.hunter_night_info.clear()
        self.s.hunter_night_ack.clear()
        self.s.guard_protect = None
        self.s.last_guard_seat = None
        self.s.mech_learned = False
        self.s.mech_learned_role = None
        self.s.mech_learned_seat = None
        self.s.mech_skill_from_day = 0
        self.s.mech_has_hunter = False
        self.s.mech_poison_left = False
        self.s.mech_guard_protect = None
        self.s.mech_last_guard_seat = None
        self.s.witch_acted = False
        self.s.mech_witch_acted = False
        self.s.medium_acted = False
        self.s.sheriff_seat = None
        self.s.sheriff_elected = False
        self.s.sheriff_votes.clear()
        self.s.sheriff_run_choice.clear()
        self.s.sheriff_candidates = []
        self.s.sheriff_withdraw_choice.clear()
        self.s.after_sheriff_next = None
        self.s.pending_hunter_after_sheriff = None
        self.s.hunter_night_info.clear()
        self.s.hunter_night_ack.clear()
        self.s.explode_count = 0
        self.s.explode_passes.clear()
        self.s.election_explode_count = 0
        self.s.sheriff_paused = False
        self.s.sheriff_resume_phase = None
        self.s.pending_after_announce = None
        self.s.first_night_announce_pending = False
        self.s.deferred_night_logs.clear()
        self.s.deferred_poison_deaths.clear()
        self.s.after_hunter_next = None
        self.s.log = []
        self.s.add_log("对局已重置，回到大厅。")

    def fill_bots(self, target: int = 6) -> str | None:
        if self.s.phase != "lobby":
            return "只能在大厅补位"
        if target < 6 or target > 12:
            return "补位目标需在 6~12 人"
        if len(self.s.players) >= target:
            return f"当前已有 {len(self.s.players)} 人，无需补位"
        used = {p.name for p in self.s.players}
        free = self._free_seats()
        added = 0
        for name in BOT_NAMES:
            if len(self.s.players) >= target or not free:
                break
            if name in used:
                continue
            seat = free.pop(0)
            self.s.players.append(
                Player(sid=f"bot-{uuid4().hex[:8]}", name=name, seat=seat, is_bot=True)
            )
            used.add(name)
            added += 1
            self.s.add_log(f"机器人 {name} 加入（{seat} 号）。")
        if added == 0:
            return "没有可用的机器人昵称或空座位"
        return None

    def _free_seats(self) -> list[int]:
        taken = {p.seat for p in self.s.players}
        return [s for s in range(1, 13) if s not in taken]

    def claim_seat(self, sid: str, seat: int) -> str | None:
        """大厅内自选座位号。"""
        if self.s.phase != "lobby":
            return "只能在大厅换座位"
        if seat < 1 or seat > 12:
            return "座位号须在 1~12"
        me = self.s.player_by_sid(sid)
        if not me:
            return "你不在房间中"
        if me.seat == seat:
            return None
        occupied = self.s.player_by_seat(seat)
        if occupied is not None:
            return f"{seat} 号座位已被 {occupied.name} 占用"
        old = me.seat
        me.seat = seat
        self.s.add_log(f"{me.name} 从 {old} 号换到 {seat} 号座位。")
        return None

    def run_bots(self, max_steps: int = 50) -> None:
        for _ in range(max_steps):
            if not self._bot_step_once():
                break

    def _anyone_can_act(self, action_type: str) -> bool:
        for p in self.s.alive_players():
            if self._available_actions(p).get("type") == action_type:
                return True
        return False

    def _bot_maybe_explode(self) -> bool:
        """白天阶段机器人小概率自爆，便于覆盖双爆路径。"""
        if self.s.phase not in EXPLODE_PHASES:
            return False
        rate = 0.05 if self._in_sheriff_election() else 0.02
        if self.s.phase == "day_double_explode":
            rate = 0.1
        for p in self._alive_normal_wolves():
            if p.is_bot and random.random() < rate:
                self.wolf_explode(p.sid)
                return True
        return False

    def _bot_step_once(self) -> bool:
        phase = self.s.phase
        if phase in ("lobby", "ended", "day_announce"):
            return False

        if phase == "day_talk":
            return self._bot_maybe_explode()

        if phase == "day_double_explode":
            if self._bot_maybe_explode():
                return True
            acted = False
            for p in self._alive_normal_wolves():
                if p.is_bot and p.sid not in self.s.explode_passes:
                    self.explode_pass(p.sid)
                    acted = True
            if acted:
                return True
            # 无人可表态则结束窗口
            wolves = self._alive_normal_wolves()
            if not wolves or all(w.sid in self.s.explode_passes for w in wolves):
                self._finish_explode_window()
                return True
            # 人类狼未表态：若房主是 bot 则跳过
            host = self.s.player_by_sid(self.s.host_sid)
            if host and host.is_bot:
                self.explode_skip_window(self.s.host_sid)
                return True
            return False

        # 防卡死：阶段里已无人可行动则自动推进
        if phase == "night_witch" and not self._anyone_can_act("witch_act"):
            self._resolve_night()
            return True
        if phase == "night_hunter" and not self._anyone_can_act("hunter_status"):
            self._enter_day_announce_after_hunter_night()
            return True
        if phase == "night_guard" and not self._anyone_can_act("guard"):
            self._after_guard()
            return True
        if phase == "night_werewolf" and not self._anyone_can_act("wolf_kill"):
            self.s.night_victim = None
            self._after_wolves()
            return True
        if phase == "night_mech_learn" and not self._anyone_can_act("mech_learn"):
            self._after_mech_learn()
            return True
        if phase == "night_medium" and not self._anyone_can_act("medium_check"):
            self._after_check()
            return True
        if phase == "night_seer" and not self._anyone_can_act("seer_check"):
            self._after_check()
            return True
        if phase == "sheriff_run" and not self._anyone_can_act("sheriff_run"):
            self._after_sheriff_run()
            return True
        if phase == "sheriff_withdraw" and not self._anyone_can_act(
            "sheriff_withdraw"
        ):
            self._after_sheriff_withdraw()
            return True
        if phase == "sheriff_elect" and not self._anyone_can_act("sheriff_elect"):
            self._resolve_sheriff_election()
            return True
        if phase == "sheriff_transfer" and not self._anyone_can_act("sheriff_transfer"):
            # 无人可交则撕毁
            if self.s.sheriff_seat is not None:
                self.s.add_log("警徽自动撕毁。")
                self.s.sheriff_seat = None
            nxt = self.s.after_sheriff_next or "day_flow"
            hunter = self.s.pending_hunter_after_sheriff
            self.s.after_sheriff_next = None
            self.s.pending_hunter_after_sheriff = None
            if nxt == "hunter" and hunter is not None:
                self.s.pending_hunter_seat = hunter
                self.s.phase = "hunter_shot"
            elif nxt == "night":
                self._begin_night()
            else:
                self._enter_day_flow()
            return True

        if phase in ("sheriff_run", "sheriff_withdraw", "sheriff_elect", "day_vote", "sheriff_transfer"):
            if self._bot_maybe_explode():
                return True

        if phase == "sheriff_run":
            acted = False
            for p in self.s.alive_players():
                if p.is_bot and p.sid not in self.s.sheriff_run_choice:
                    # 约 35% 上警
                    self.sheriff_run(p.sid, random.random() < 0.35)
                    acted = True
            return acted

        if phase == "sheriff_withdraw":
            acted = False
            for p in self.s.alive_players():
                if (
                    p.is_bot
                    and p.seat in self.s.sheriff_candidates
                    and p.sid not in self.s.sheriff_withdraw_choice
                ):
                    # 约 25% 退水
                    self.sheriff_withdraw(p.sid, random.random() < 0.25)
                    acted = True
            return acted

        if phase == "sheriff_elect":
            acted = False
            for p in self.s.alive_players():
                if (
                    p.is_bot
                    and p.seat not in self.s.sheriff_candidates
                    and p.sid not in self.s.sheriff_votes
                ):
                    targets = list(self.s.sheriff_candidates)
                    choice = random.choice(targets + [0]) if targets else 0
                    self.sheriff_vote(p.sid, choice)
                    acted = True
            return acted

        if phase == "sheriff_transfer":
            for p in self.s.players:
                if p.seat != self.s.sheriff_seat or not p.is_bot:
                    continue
                alive = [x.seat for x in self.s.alive_players()]
                if alive and random.random() < 0.7:
                    self.sheriff_transfer(p.sid, random.choice(alive))
                else:
                    self.sheriff_transfer(p.sid, None)
                return True
            return False

        if phase == "night_guard":
            acted = False
            for p in self.s.alive_players():
                if not p.is_bot:
                    continue
                acts = self._available_actions(p)
                if acts.get("type") != "guard":
                    continue
                targets = acts.get("targets") or []
                if targets:
                    self.guard_protect(p.sid, random.choice(targets))
                else:
                    self.guard_skip(p.sid)
                acted = True
            return acted

        if phase == "night_werewolf":
            acted = False
            for w in self._knife_actors():
                if w.is_bot and w.sid not in self.s.wolf_votes:
                    acts = self._available_actions(w)
                    targets = acts.get("targets") or []
                    if targets:
                        self.wolf_kill(w.sid, random.choice(targets))
                        acted = True
            return acted

        if phase == "night_mech_learn":
            for p in self._alive_mech():
                if p.is_bot and not self.s.mech_learned:
                    others = [x for x in self.s.alive_players() if x.sid != p.sid]
                    # 第一夜强制学习；之后 70% 学习
                    must = self.s.day == 1
                    if others and (must or random.random() < 0.7):
                        self.mech_learn(p.sid, random.choice(others).seat)
                    else:
                        self.mech_learn(p.sid, None)
                    return True
            return False

        if phase == "night_medium":
            for p in self.s.alive_players():
                if not p.is_bot:
                    continue
                acts = self._available_actions(p)
                if acts.get("type") == "medium_check":
                    targets = acts.get("targets") or []
                    if targets:
                        self.medium_check(p.sid, random.choice(targets))
                        return True
            return False

        if phase == "night_seer":
            for p in self.s.alive_by_role(Role.SEER):
                if p.is_bot:
                    others = [x for x in self.s.alive_players() if x.sid != p.sid]
                    if others:
                        self.seer_check(p.sid, random.choice(others).seat)
                        return True
            return False

        if phase == "night_witch":
            for p in self.s.alive_players():
                if not p.is_bot:
                    continue
                acts = self._available_actions(p)
                if acts.get("type") != "witch_act":
                    continue
                if acts.get("mech_poison_only"):
                    if random.random() < 0.2 and acts.get("poison_targets"):
                        self.witch_act(
                            p.sid, poison_seat=random.choice(acts["poison_targets"])
                        )
                    else:
                        self.witch_act(p.sid)
                    return True
                use_save = False
                poison = None
                if (
                    acts.get("has_save")
                    and acts.get("victim") is not None
                    and acts["victim"] != p.seat
                    and random.random() < 0.55
                ):
                    use_save = True
                elif acts.get("has_poison") and random.random() < 0.12:
                    pts = acts.get("poison_targets") or []
                    if pts:
                        poison = random.choice(pts)
                self.witch_act(p.sid, use_save=use_save, poison_seat=poison)
                return True
            return False

        if phase == "night_hunter":
            acted = False
            for sid in list(self.s.hunter_night_info.keys()):
                if sid in self.s.hunter_night_ack:
                    continue
                p = self.s.player_by_sid(sid)
                if p and p.is_bot:
                    self.hunter_status_ack(sid)
                    acted = True
            return acted

        if phase == "day_vote":
            acted = False
            for p in self.s.alive_players():
                if p.is_bot and p.sid not in self.s.day_votes:
                    others = [x.seat for x in self.s.alive_players() if x.sid != p.sid]
                    self.vote(p.sid, random.choice(others + [0]))
                    acted = True
            return acted

        if phase == "hunter_shot" and self.s.pending_hunter_seat is not None:
            hunter = self.s.player_by_seat(self.s.pending_hunter_seat)
            if hunter and hunter.is_bot:
                targets = [p.seat for p in self.s.alive_players()]
                if targets and random.random() < 0.7:
                    self.hunter_shoot(hunter.sid, random.choice(targets))
                else:
                    self.hunter_shoot(hunter.sid, None)
                return True
            return False

        return False


class RoomManager:
    def __init__(self) -> None:
        self.rooms: dict[str, GameState] = {}

    def _code(self) -> str:
        while True:
            code = "".join(random.choices(string.ascii_uppercase + string.digits, k=5))
            if code not in self.rooms:
                return code

    def _pick_seat(self, state: GameState, preferred: int | None) -> int | None:
        taken = {p.seat for p in state.players}
        if preferred is not None and 1 <= preferred <= 12 and preferred not in taken:
            return preferred
        for s in range(1, 13):
            if s not in taken:
                return s
        return None

    def create_room(
        self, host_sid: str, host_name: str, preferred_seat: int | None = None
    ) -> GameState:
        code = self._code()
        state = GameState(room_code=code, host_sid=host_sid)
        seat = self._pick_seat(state, preferred_seat) or 1
        state.players.append(Player(sid=host_sid, name=host_name, seat=seat))
        state.add_log(f"{host_name} 创建了房间，坐在 {seat} 号。")
        self.rooms[code] = state
        return state

    def join_room(
        self,
        code: str,
        sid: str,
        name: str,
        preferred_seat: int | None = None,
    ) -> tuple[GameState | None, str | None]:
        state = self.rooms.get(code.upper())
        if not state:
            return None, "房间不存在"
        if state.phase != "lobby":
            return None, "游戏已开始，无法加入"
        if len(state.players) >= 12:
            return None, "房间已满（最多 12 人）"
        if any(p.name == name for p in state.players):
            return None, "昵称已被占用"
        seat = self._pick_seat(state, preferred_seat)
        if seat is None:
            return None, "没有空座位"
        if preferred_seat is not None and preferred_seat != seat:
            return None, f"{preferred_seat} 号座位已被占用，请换一个或留空自动分配"
        state.players.append(Player(sid=sid, name=name, seat=seat))
        state.add_log(f"{name} 加入了房间（{seat} 号）。")
        return state, None

    def reconnect(self, code: str, name: str, new_sid: str) -> GameState | None:
        state = self.rooms.get(code.upper())
        if not state:
            return None
        for p in state.players:
            if p.name == name:
                if p.sid == state.host_sid:
                    state.host_sid = new_sid
                p.sid = new_sid
                return state
        return None

    def leave(self, sid: str, *, force: bool = False) -> GameState | None:
        for code, state in list(self.rooms.items()):
            player = state.player_by_sid(sid)
            if not player:
                continue
            if state.phase == "lobby" or force:
                if player.is_bot and not force:
                    return state
                left_seat = player.seat
                state.players = [p for p in state.players if p.sid != sid]
                humans = [p for p in state.players if not p.is_bot]
                if not humans:
                    del self.rooms[code]
                    return None
                # 固定座位号：离开后空出席位，不重排
                state.add_log(f"{player.name} 离开了房间（原 {left_seat} 号空出）。")
                if state.host_sid == sid:
                    state.host_sid = humans[0].sid
                    state.add_log(f"{humans[0].name} 成为新房主。")
                if force and state.phase != "lobby":
                    GameEngine(state).reset_to_lobby()
                return state
            state.add_log(f"{player.name} 暂时断开连接。")
            return state
        return None

    def engine(self, state: GameState) -> GameEngine:
        return GameEngine(state)
