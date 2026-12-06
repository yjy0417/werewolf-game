"""角色与人数配置。12 人为「通灵师+机械狼」进阶板。"""

from __future__ import annotations

from enum import Enum


class Role(str, Enum):
    WEREWOLF = "werewolf"  # 普通狼人
    MECHANICAL_WOLF = "mechanical_wolf"  # 机械狼
    VILLAGER = "villager"  # 平民
    MEDIUM = "medium"  # 通灵师
    SEER = "seer"  # 预言家（小数局沿用）
    WITCH = "witch"
    HUNTER = "hunter"
    GUARD = "guard"  # 守卫


class Camp(str, Enum):
    WOLF = "wolf"
    HUMAN = "human"


ROLE_NAME_ZH = {
    Role.WEREWOLF: "狼人",
    Role.MECHANICAL_WOLF: "机械狼",
    Role.VILLAGER: "平民",
    Role.MEDIUM: "通灵师",
    Role.SEER: "预言家",
    Role.WITCH: "女巫",
    Role.HUNTER: "猎人",
    Role.GUARD: "守卫",
}

ROLE_CAMP = {
    Role.WEREWOLF: Camp.WOLF,
    Role.MECHANICAL_WOLF: Camp.WOLF,
    Role.VILLAGER: Camp.HUMAN,
    Role.MEDIUM: Camp.HUMAN,
    Role.SEER: Camp.HUMAN,
    Role.WITCH: Camp.HUMAN,
    Role.HUNTER: Camp.HUMAN,
    Role.GUARD: Camp.HUMAN,
}


def is_wolf_role(role: Role | None) -> bool:
    return role in (Role.WEREWOLF, Role.MECHANICAL_WOLF)


def is_villager_role(role: Role | None) -> bool:
    return role == Role.VILLAGER


def is_god_role(role: Role | None) -> bool:
    """神牌：好人阵营中除平民以外的身份。"""
    return role in (
        Role.MEDIUM,
        Role.SEER,
        Role.WITCH,
        Role.HUNTER,
        Role.GUARD,
    )


def role_list_for_count(n: int) -> list[Role]:
    """按人数返回发牌列表。"""
    presets: dict[int, list[Role]] = {
        6: [
            Role.WEREWOLF,
            Role.WEREWOLF,
            Role.SEER,
            Role.WITCH,
            Role.VILLAGER,
            Role.VILLAGER,
        ],
        7: [
            Role.WEREWOLF,
            Role.WEREWOLF,
            Role.SEER,
            Role.WITCH,
            Role.HUNTER,
            Role.VILLAGER,
            Role.VILLAGER,
        ],
        8: [
            Role.WEREWOLF,
            Role.WEREWOLF,
            Role.WEREWOLF,
            Role.SEER,
            Role.WITCH,
            Role.HUNTER,
            Role.VILLAGER,
            Role.VILLAGER,
        ],
        9: [
            Role.WEREWOLF,
            Role.WEREWOLF,
            Role.WEREWOLF,
            Role.SEER,
            Role.WITCH,
            Role.HUNTER,
            Role.VILLAGER,
            Role.VILLAGER,
            Role.VILLAGER,
        ],
        10: [
            Role.WEREWOLF,
            Role.WEREWOLF,
            Role.WEREWOLF,
            Role.SEER,
            Role.WITCH,
            Role.HUNTER,
            Role.GUARD,
            Role.VILLAGER,
            Role.VILLAGER,
            Role.VILLAGER,
        ],
        11: [
            Role.WEREWOLF,
            Role.WEREWOLF,
            Role.WEREWOLF,
            Role.MEDIUM,
            Role.WITCH,
            Role.HUNTER,
            Role.GUARD,
            Role.VILLAGER,
            Role.VILLAGER,
            Role.VILLAGER,
            Role.VILLAGER,
        ],
        # 机械狼通灵师 12 人进阶板
        12: [
            Role.MEDIUM,
            Role.WITCH,
            Role.HUNTER,
            Role.GUARD,
            Role.VILLAGER,
            Role.VILLAGER,
            Role.VILLAGER,
            Role.VILLAGER,
            Role.WEREWOLF,
            Role.WEREWOLF,
            Role.WEREWOLF,
            Role.MECHANICAL_WOLF,
        ],
    }
    if n not in presets:
        raise ValueError("仅支持 6~12 人局")
    return list(presets[n])
