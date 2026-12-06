"""网页版狼人杀 — Flask + Socket.IO。"""

from __future__ import annotations

from flask import Flask, render_template, request
from flask_socketio import SocketIO, emit, join_room, leave_room

from game import RoomManager

app = Flask(__name__)
app.config["SECRET_KEY"] = "werewolf-homework-secret"
socketio = SocketIO(app, cors_allowed_origins="*", async_mode="threading")
rooms = RoomManager()


@app.route("/")
def index():
    return render_template("index.html")


def _broadcast(state) -> None:
    eng = rooms.engine(state)
    for p in state.players:
        if p.is_bot:
            continue
        socketio.emit("state", eng.view_for(p.sid), to=p.sid)


def _after_change(state) -> None:
    """状态变化后：机器人行动，再广播给人类。"""
    rooms.engine(state).run_bots()
    _broadcast(state)


def _parse_seat(data) -> int | None:
    raw = (data or {}).get("seat")
    if raw in (None, "", "auto", 0, "0"):
        return None
    try:
        seat = int(raw)
    except (TypeError, ValueError):
        return None
    return seat if 1 <= seat <= 12 else None


@socketio.on("create_room")
def on_create(data):
    name = (data or {}).get("name", "").strip()
    if not name:
        emit("error", {"message": "请输入昵称"})
        return
    state = rooms.create_room(request.sid, name, preferred_seat=_parse_seat(data))
    join_room(state.room_code)
    emit("joined", {"room_code": state.room_code, "name": name})
    _broadcast(state)


@socketio.on("join_room")
def on_join(data):
    data = data or {}
    name = str(data.get("name", "")).strip()
    code = str(data.get("room_code", "")).strip().upper()
    if not name or not code:
        emit("error", {"message": "请填写昵称和房间号"})
        return
    state, err = rooms.join_room(
        code, request.sid, name, preferred_seat=_parse_seat(data)
    )
    if err:
        emit("error", {"message": err})
        return
    join_room(state.room_code)
    emit("joined", {"room_code": state.room_code, "name": name})
    _broadcast(state)


@socketio.on("claim_seat")
def on_claim_seat(data):
    state = _find_state(request.sid)
    if not state:
        emit("error", {"message": "你不在任何房间中"})
        return
    seat = _parse_seat(data)
    if seat is None:
        emit("error", {"message": "请选择 1~12 号座位"})
        return
    err = rooms.engine(state).claim_seat(request.sid, seat)
    if err:
        emit("error", {"message": err})
        return
    _broadcast(state)


@socketio.on("reconnect_room")
def on_reconnect(data):
    data = data or {}
    name = str(data.get("name", "")).strip()
    code = str(data.get("room_code", "")).strip().upper()
    state = rooms.reconnect(code, name, request.sid)
    if not state:
        emit("error", {"message": "重连失败，请重新加入"})
        return
    join_room(state.room_code)
    emit("joined", {"room_code": state.room_code, "name": name})
    _after_change(state)


@socketio.on("start_game")
def on_start(_data=None):
    state = _find_state(request.sid)
    if not state:
        return
    if request.sid != state.host_sid:
        emit("error", {"message": "只有房主可以开始游戏"})
        return
    n = len(state.players)
    if n < 6:
        emit("error", {"message": "至少需要 6 名玩家才能开始（可点「补机器人」）"})
        return
    if n > 12:
        emit("error", {"message": "最多 12 名玩家"})
        return
    try:
        rooms.engine(state).start()
    except ValueError as e:
        emit("error", {"message": str(e)})
        return
    _after_change(state)


@socketio.on("fill_bots")
def on_fill_bots(data=None):
    state = _find_state(request.sid)
    if not state:
        return
    if request.sid != state.host_sid:
        emit("error", {"message": "只有房主可以补位机器人"})
        return
    target = 6
    if isinstance(data, dict) and data.get("target"):
        try:
            target = int(data["target"])
        except (TypeError, ValueError):
            target = 6
    err = rooms.engine(state).fill_bots(target=target)
    if err:
        emit("error", {"message": err})
        return
    _broadcast(state)


@socketio.on("restart_game")
def on_restart(_data=None):
    state = _find_state(request.sid)
    if not state:
        return
    if request.sid != state.host_sid:
        emit("error", {"message": "只有房主可以重新开局"})
        return
    rooms.engine(state).reset_to_lobby()
    _broadcast(state)
    socketio.emit("game_reset", {}, room=state.room_code)


@socketio.on("leave_room")
def on_leave_room(_data=None):
    state = _find_state(request.sid)
    if not state:
        emit("left", {})
        return
    code = state.room_code
    leave_room(code)
    new_state = rooms.leave(request.sid, force=True)
    emit("left", {})
    if new_state:
        _broadcast(new_state)


@socketio.on("action")
def on_action(data):
    state = _find_state(request.sid)
    if not state:
        emit("error", {"message": "你不在任何房间中"})
        return
    eng = rooms.engine(state)
    data = data or {}
    kind = data.get("kind")
    err = None
    extra = None

    if kind == "wolf_kill":
        err = eng.wolf_kill(request.sid, int(data["target"]))
    elif kind == "guard":
        err = eng.guard_protect(request.sid, int(data["target"]))
    elif kind == "guard_skip":
        err = eng.guard_skip(request.sid)
    elif kind == "mech_learn":
        target = data.get("target")
        seat = int(target) if target not in (None, "", "skip", 0, "0") else None
        err, learn_info = eng.mech_learn(request.sid, seat)
        if learn_info and not learn_info.get("skipped"):
            extra = {"mech_learn": learn_info}
    elif kind == "medium_check":
        err, result = eng.medium_check(request.sid, int(data["target"]))
        if result:
            extra = {"seer_result": result, "target": int(data["target"])}
    elif kind == "seer_check":
        err, result = eng.seer_check(request.sid, int(data["target"]))
        if result:
            extra = {"seer_result": result, "target": int(data["target"])}
    elif kind == "witch_act":
        use_save = bool(data.get("use_save"))
        poison = data.get("poison_seat")
        poison_seat = int(poison) if poison not in (None, "", 0, "0") else None
        err = eng.witch_act(request.sid, use_save=use_save, poison_seat=poison_seat)
    elif kind == "end_talk":
        err = eng.advance_to_vote(request.sid)
    elif kind == "vote":
        err = eng.vote(request.sid, int(data.get("target", 0)))
    elif kind == "hunter_status_ack":
        err = eng.hunter_status_ack(request.sid)
    elif kind == "hunter_shot":
        target = data.get("target")
        target_seat = int(target) if target not in (None, "", "skip") else None
        err = eng.hunter_shoot(request.sid, target_seat)
    elif kind == "ack_announce":
        err = eng.ack_announce(request.sid)
    elif kind == "sheriff_run":
        err = eng.sheriff_run(request.sid, bool(data.get("run")))
    elif kind == "sheriff_withdraw":
        err = eng.sheriff_withdraw(request.sid, bool(data.get("withdraw")))
    elif kind == "sheriff_elect":
        err = eng.sheriff_vote(request.sid, int(data.get("target", 0)))
    elif kind == "sheriff_transfer":
        target = data.get("target")
        seat = int(target) if target not in (None, "", "tear", 0, "0", "skip") else None
        err = eng.sheriff_transfer(request.sid, seat)
    elif kind == "wolf_explode":
        err = eng.wolf_explode(request.sid)
    elif kind == "explode_pass":
        err = eng.explode_pass(request.sid)
    elif kind == "explode_skip_window":
        err = eng.explode_skip_window(request.sid)
    else:
        err = "未知操作"

    if err:
        emit("error", {"message": err})
        return
    if extra:
        emit("private", extra)
    _after_change(state)


@socketio.on("disconnect")
def on_disconnect():
    state = rooms.leave(request.sid, force=False)
    if state:
        _broadcast(state)


def _find_state(sid: str):
    for state in rooms.rooms.values():
        if state.player_by_sid(sid):
            return state
    return None


if __name__ == "__main__":
    print("狼人杀网页版启动：http://127.0.0.1:5000")
    socketio.run(app, host="0.0.0.0", port=5000, debug=True)
