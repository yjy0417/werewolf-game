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
        socketio.emit("state", eng.view_for(p.sid), to=p.sid)


@socketio.on("create_room")
def on_create(data):
    name = (data or {}).get("name", "").strip()
    if not name:
        emit("error", {"message": "请输入昵称"})
        return
    state = rooms.create_room(request.sid, name)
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
    state, err = rooms.join_room(code, request.sid, name)
    if err:
        emit("error", {"message": err})
        return
    join_room(state.room_code)
    emit("joined", {"room_code": state.room_code, "name": name})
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
    _broadcast(state)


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
        emit("error", {"message": "至少需要 6 名玩家才能开始"})
        return
    if n > 9:
        emit("error", {"message": "最多 9 名玩家"})
        return
    try:
        rooms.engine(state).start()
    except ValueError as e:
        emit("error", {"message": str(e)})
        return
    _broadcast(state)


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
    elif kind == "hunter_shot":
        target = data.get("target")
        target_seat = int(target) if target not in (None, "", "skip") else None
        err = eng.hunter_shoot(request.sid, target_seat)
    elif kind == "ack_announce":
        # 房主确认昨夜信息后进入讨论
        if state.phase == "day_announce" and request.sid == state.host_sid:
            state.phase = "day_talk"
            state.add_log("进入白天讨论。")
        else:
            err = "无法确认公告"
    else:
        err = "未知操作"

    if err:
        emit("error", {"message": err})
        return
    if extra:
        emit("private", extra)
    _broadcast(state)


@socketio.on("disconnect")
def on_disconnect():
    state = rooms.leave(request.sid)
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
