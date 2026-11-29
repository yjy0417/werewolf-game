"""角色与标准人数配置。"""

from __future__ import annotations

from enum import Enum


class Role(str, Enum):
    WEREWOLF = "werewolf"
    VILLAGER = "villager"
    SEER = "seer"
    WITCH = "witch"
    HUNTER = "hunter"


class Camp(str, Enum):
    WOLF = "wolf"
    HUMAN = "human"


ROLE_NAME_ZH = {
    Role.WEREWOLF: "狼人",
    Role.VILLAGER: "村民",
    Role.SEER: "预言家",
    Role.WITCH: "女巫",
    Role.HUNTER: "猎人",
}

ROLE_CAMP = {
    Role.WEREWOLF: Camp.WOLF,
    Role.VILLAGER: Camp.HUMAN,
    Role.SEER: Camp.HUMAN,
    Role.WITCH: Camp.HUMAN,
    Role.HUNTER: Camp.HUMAN,
}


def role_list_for_count(n: int) -> list[Role]:
    """按人数返回标准发牌列表。"""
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
    }
    if n not in presets:
        raise ValueError("仅支持 6~9 人局")
    return list(presets[n])
