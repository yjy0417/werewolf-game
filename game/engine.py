"""房间管理与狼人杀游戏引擎。"""

from __future__ import annotations

import random
import string
from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

from .roles import (
    ROLE_CAMP,
    ROLE_NAME_ZH,
    Camp,
    Role,
    role_list_for_count,
)


PHASE_ZH = {
    "lobby": "大厅等待",
    "night_werewolf": "夜晚 · 狼人行动",
    "night_seer": "夜晚 · 预言家查验",
    "night_witch": "夜晚 · 女巫行动",
    "day_announce": "白天 · 公布昨夜",
    "day_talk": "白天 · 发言讨论",
    "day_vote": "白天 · 投票放逐",
    "hunter_shot": "猎人开枪",
    "ended": "游戏结束",
}


@dataclass
class Player:
    sid: str
    name: str
    seat: int
    role: Role | None = None
    alive: bool = True
    ready: bool = False

    def public_dict(self, reveal_role: bool = False) -> dict[str, Any]:
        data = {
            "seat": self.seat,
            "name": self.name,
            "alive": self.alive,
            "ready": self.ready,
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
    # 夜间行动缓存
    wolf_votes: dict[str, int] = field(default_factory=dict)  # sid -> seat
    seer_check: int | None = None
    seer_result: str | None = None
    witch_save: bool | None = None
    witch_poison: int | None = None
    witch_has_save: bool = True
    witch_has_poison: bool = True
    night_victim: int | None = None
    night_deaths: list[int] = field(default_factory=list)
    day_votes: dict[str, int] = field(default_factory=dict)  # sid -> seat (0=弃权)
    pending_hunter_seat: int | None = None
    last_hunter_from: str | None = None  # "night" | "vote"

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
        if len(self.log) > 80:
            self.log = self.log[-80:]


class GameEngine:
    def __init__(self, state: GameState):
        self.s = state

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
        self.s.add_log(f"游戏开始，共 {n} 名玩家，进入第 1 夜。")
        self._begin_night()

    def _begin_night(self) -> None:
        self.s.day += 1
        self.s.wolf_votes.clear()
        self.s.seer_check = None
        self.s.seer_result = None
        self.s.witch_save = None
        self.s.witch_poison = None
        self.s.night_victim = None
        self.s.night_deaths = []
        self.s.day_votes.clear()
        self.s.phase = "night_werewolf"
        self.s.add_log(f"—— 第 {self.s.day} 夜 ——")

        if not self.s.alive_by_role(Role.WEREWOLF):
            self._after_wolves()

    def wolf_kill(self, sid: str, target_seat: int) -> str | None:
        if self.s.phase != "night_werewolf":
            return "当前不是狼人行动阶段"
        me = self.s.player_by_sid(sid)
        if not me or not me.alive or me.role != Role.WEREWOLF:
            return "只有存活狼人可以行动"
        target = self.s.player_by_seat(target_seat)
        if not target or not target.alive:
            return "目标无效"
        if target.role == Role.WEREWOLF:
            return "不能刀队友"
        self.s.wolf_votes[sid] = target_seat

        wolves = self.s.alive_by_role(Role.WEREWOLF)
        if all(w.sid in self.s.wolf_votes for w in wolves):
            self._resolve_wolf_votes()
            self._after_wolves()
        return None

    def _resolve_wolf_votes(self) -> None:
        counts: dict[int, int] = {}
        for seat in self.s.wolf_votes.values():
            counts[seat] = counts.get(seat, 0) + 1
        # 票数最高；平票随机
        max_v = max(counts.values())
        candidates = [s for s, c in counts.items() if c == max_v]
        self.s.night_victim = random.choice(candidates)
        self.s.add_log("狼人已选定袭击目标。")

    def _after_wolves(self) -> None:
        seers = self.s.alive_by_role(Role.SEER)
        if seers:
            self.s.phase = "night_seer"
        else:
            self._after_seer()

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
        camp = ROLE_CAMP[target.role]  # type: ignore[index]
        result = "狼人" if camp == Camp.WOLF else "好人"
        self.s.seer_check = target_seat
        self.s.seer_result = result
        self.s.add_log(f"预言家查验了 {target_seat} 号玩家。")
        self._after_seer()
        return None, result

    def _after_seer(self) -> None:
        witches = self.s.alive_by_role(Role.WITCH)
        if witches and (self.s.witch_has_save or self.s.witch_has_poison):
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
        if not me or not me.alive or me.role != Role.WITCH:
            return "只有存活女巫可以行动"
        if use_save and poison_seat is not None:
            return "同一晚只能使用一瓶药"
        if use_save:
            if not self.s.witch_has_save:
                return "解药已用完"
            if self.s.night_victim is None:
                return "今夜无人被刀，无需解药"
            self.s.witch_save = True
            self.s.witch_has_save = False
            self.s.add_log("女巫使用了解药。")
        if poison_seat is not None:
            if not self.s.witch_has_poison:
                return "毒药已用完"
            target = self.s.player_by_seat(poison_seat)
            if not target or not target.alive:
                return "毒杀目标无效"
            self.s.witch_poison = poison_seat
            self.s.witch_has_poison = False
            self.s.add_log(f"女巫对 {poison_seat} 号使用了毒药。")
        if not use_save and poison_seat is None:
            self.s.add_log("女巫选择不开药。")
        self._resolve_night()
        return None

    def _kill(self, seat: int, reason: str) -> None:
        p = self.s.player_by_seat(seat)
        if not p or not p.alive:
            return
        p.alive = False
        self.s.night_deaths.append(seat)
        role_zh = ROLE_NAME_ZH.get(p.role, "?") if p.role else "?"
        self.s.add_log(f"{seat} 号（{p.name}）因{reason}出局，身份是{role_zh}。")

    def _resolve_night(self) -> None:
        deaths: list[tuple[int, str]] = []
        victim = self.s.night_victim
        saved = bool(self.s.witch_save)
        if victim is not None and not saved:
            deaths.append((victim, "狼人袭击"))
        if self.s.witch_poison is not None:
            deaths.append((self.s.witch_poison, "女巫毒药"))

        self.s.night_deaths = []
        hunter_trigger: int | None = None
        for seat, reason in deaths:
            p = self.s.player_by_seat(seat)
            if not p or not p.alive:
                continue
            # 猎人被刀可开枪；被毒不能开枪
            if p.role == Role.HUNTER and reason == "狼人袭击":
                hunter_trigger = seat
            self._kill(seat, reason)

        self.s.phase = "day_announce"
        if not self.s.night_deaths:
            self.s.add_log("昨夜是平安夜，无人死亡。")
        else:
            seats = "、".join(str(x) for x in self.s.night_deaths)
            self.s.add_log(f"天亮了，昨夜死亡：{seats} 号。")

        if self._check_win():
            return

        if hunter_trigger is not None:
            self.s.pending_hunter_seat = hunter_trigger
            self.s.last_hunter_from = "night"
            self.s.phase = "hunter_shot"
            self.s.add_log(f"{hunter_trigger} 号猎人可以开枪。")
            return

        self.s.phase = "day_talk"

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
        """target_seat=0 表示弃权。"""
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
        counts: dict[int, int] = {}
        for seat in self.s.day_votes.values():
            if seat == 0:
                continue
            counts[seat] = counts.get(seat, 0) + 1
        if not counts:
            self.s.add_log("全员弃权，今日无人出局。")
            self._begin_night()
            return
        max_v = max(counts.values())
        top = [s for s, c in counts.items() if c == max_v]
        if len(top) > 1:
            self.s.add_log(f"平票（{ '、'.join(map(str, top)) }），今日无人出局。")
            self._begin_night()
            return
        seat = top[0]
        p = self.s.player_by_seat(seat)
        assert p is not None
        was_hunter = p.role == Role.HUNTER
        p.alive = False
        role_zh = ROLE_NAME_ZH.get(p.role, "?") if p.role else "?"
        self.s.add_log(f"{seat} 号（{p.name}）被放逐，身份是{role_zh}。")

        if self._check_win():
            return
        if was_hunter:
            self.s.pending_hunter_seat = seat
            self.s.last_hunter_from = "vote"
            self.s.phase = "hunter_shot"
            self.s.add_log(f"{seat} 号猎人可以开枪。")
            return
        self._begin_night()

    def hunter_shoot(self, sid: str, target_seat: int | None) -> str | None:
        if self.s.phase != "hunter_shot":
            return "当前不是猎人开枪阶段"
        me = self.s.player_by_sid(sid)
        if not me or me.seat != self.s.pending_hunter_seat:
            return "只有出局的猎人可以开枪"
        if target_seat is None or target_seat == 0:
            self.s.add_log(f"{me.seat} 号猎人选择不开枪。")
            self.s.pending_hunter_seat = None
            if self._check_win():
                return None
            if self.s.last_hunter_from == "night":
                self.s.phase = "day_talk"
            else:
                self._begin_night()
            return None

        target = self.s.player_by_seat(target_seat)
        if not target or not target.alive:
            return "开枪目标无效"
        target.alive = False
        role_zh = ROLE_NAME_ZH.get(target.role, "?") if target.role else "?"
        self.s.add_log(
            f"猎人带走了 {target_seat} 号（{target.name}），身份是{role_zh}。"
        )
        self.s.pending_hunter_seat = None
        if self._check_win():
            return None
        if self.s.last_hunter_from == "night":
            self.s.phase = "day_talk"
        else:
            self._begin_night()
        return None

    def _check_win(self) -> bool:
        alive = self.s.alive_players()
        wolves = [p for p in alive if p.role == Role.WEREWOLF]
        humans = [p for p in alive if p.role != Role.WEREWOLF]
        if not wolves:
            self.s.winner = "好人阵营"
            self.s.phase = "ended"
            self.s.add_log("好人阵营获胜！")
            return True
        if len(wolves) >= len(humans):
            self.s.winner = "狼人阵营"
            self.s.phase = "ended"
            self.s.add_log("狼人阵营获胜！")
            return True
        return False

    def view_for(self, sid: str) -> dict[str, Any]:
        me = self.s.player_by_sid(sid)
        reveal_all = self.s.phase == "ended"
        players = []
        for p in self.s.players:
            show_role = reveal_all or (me is not None and p.sid == me.sid)
            # 狼人互相可见身份
            if (
                me
                and me.role == Role.WEREWOLF
                and p.role == Role.WEREWOLF
                and me.alive
            ):
                show_role = True
            players.append(p.public_dict(reveal_role=show_role))

        private: dict[str, Any] = {}
        if me and me.role:
            private["role"] = me.role.value
            private["role_zh"] = ROLE_NAME_ZH[me.role]
            private["seat"] = me.seat
            private["alive"] = me.alive
            if me.role == Role.SEER and self.s.seer_result and self.s.seer_check:
                private["seer_last"] = {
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
            if me.role == Role.WEREWOLF and self.s.phase == "night_werewolf":
                private["wolf_votes_done"] = sorted(
                    {
                        self.s.player_by_sid(ws).seat  # type: ignore[union-attr]
                        for ws in self.s.wolf_votes
                        if self.s.player_by_sid(ws)
                    }
                )
                private["my_wolf_vote"] = self.s.wolf_votes.get(sid)

        actions = self._available_actions(me)
        return {
            "room_code": self.s.room_code,
            "phase": self.s.phase,
            "phase_zh": PHASE_ZH.get(self.s.phase, self.s.phase),
            "day": self.s.day,
            "winner": self.s.winner,
            "players": players,
            "log": list(self.s.log),
            "you": private,
            "actions": actions,
            "is_host": sid == self.s.host_sid,
            "night_deaths": list(self.s.night_deaths),
            "pending_hunter_seat": self.s.pending_hunter_seat,
        }

    def _available_actions(self, me: Player | None) -> dict[str, Any]:
        if not me:
            return {"type": "none"}
        phase = self.s.phase
        if phase == "lobby":
            return {"type": "lobby", "can_start": me.sid == self.s.host_sid}
        if not me.alive and phase != "hunter_shot":
            return {"type": "spectate"}
        if phase == "night_werewolf" and me.role == Role.WEREWOLF and me.alive:
            targets = [
                p.seat
                for p in self.s.alive_players()
                if p.role != Role.WEREWOLF
            ]
            return {"type": "wolf_kill", "targets": targets}
        if phase == "night_seer" and me.role == Role.SEER and me.alive:
            targets = [p.seat for p in self.s.alive_players() if p.sid != me.sid]
            return {"type": "seer_check", "targets": targets}
        if phase == "night_witch" and me.role == Role.WITCH and me.alive:
            return {
                "type": "witch_act",
                "has_save": self.s.witch_has_save,
                "has_poison": self.s.witch_has_poison,
                "victim": self.s.night_victim,
                "poison_targets": [
                    p.seat for p in self.s.alive_players() if p.sid != me.sid
                ],
            }
        if phase == "day_talk":
            return {
                "type": "day_talk",
                "can_end_talk": me.sid == self.s.host_sid,
            }
        if phase == "day_vote" and me.alive:
            return {
                "type": "vote",
                "targets": [p.seat for p in self.s.alive_players() if p.sid != me.sid],
            }
        if phase == "hunter_shot" and me.seat == self.s.pending_hunter_seat:
            return {
                "type": "hunter_shot",
                "targets": [p.seat for p in self.s.alive_players()],
            }
        if phase == "day_announce":
            return {"type": "wait"}
        if phase == "ended":
            return {"type": "ended", "winner": self.s.winner}
        return {"type": "wait"}


class RoomManager:
    def __init__(self) -> None:
        self.rooms: dict[str, GameState] = {}

    def _code(self) -> str:
        while True:
            code = "".join(random.choices(string.ascii_uppercase + string.digits, k=5))
            if code not in self.rooms:
                return code

    def create_room(self, host_sid: str, host_name: str) -> GameState:
        code = self._code()
        state = GameState(room_code=code, host_sid=host_sid)
        state.players.append(Player(sid=host_sid, name=host_name, seat=1))
        state.add_log(f"{host_name} 创建了房间。")
        self.rooms[code] = state
        return state

    def join_room(self, code: str, sid: str, name: str) -> tuple[GameState | None, str | None]:
        state = self.rooms.get(code.upper())
        if not state:
            return None, "房间不存在"
        if state.phase != "lobby":
            return None, "游戏已开始，无法加入"
        if len(state.players) >= 9:
            return None, "房间已满（最多 9 人）"
        if any(p.name == name for p in state.players):
            return None, "昵称已被占用"
        seat = len(state.players) + 1
        state.players.append(Player(sid=sid, name=name, seat=seat))
        state.add_log(f"{name} 加入了房间（{seat} 号）。")
        return state, None

    def reconnect(self, code: str, name: str, new_sid: str) -> GameState | None:
        state = self.rooms.get(code.upper())
        if not state:
            return None
        for p in state.players:
            if p.name == name:
                # 若是房主，更新 host
                if p.sid == state.host_sid:
                    state.host_sid = new_sid
                p.sid = new_sid
                return state
        return None

    def leave(self, sid: str) -> GameState | None:
        for code, state in list(self.rooms.items()):
            player = state.player_by_sid(sid)
            if not player:
                continue
            if state.phase == "lobby":
                state.players = [p for p in state.players if p.sid != sid]
                # 重排座位
                for i, p in enumerate(state.players, start=1):
                    p.seat = i
                state.add_log(f"{player.name} 离开了房间。")
                if not state.players:
                    del self.rooms[code]
                    return None
                if state.host_sid == sid:
                    state.host_sid = state.players[0].sid
                    state.add_log(f"{state.players[0].name} 成为新房主。")
                return state
            # 游戏中仅标记离线，不删人
            state.add_log(f"{player.name} 暂时断开连接。")
            return state
        return None

    def engine(self, state: GameState) -> GameEngine:
        return GameEngine(state)
