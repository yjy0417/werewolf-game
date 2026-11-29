(() => {
  const socket = io();
  const gate = document.getElementById("gate");
  const game = document.getElementById("game");
  const nameInput = document.getElementById("name");
  const roomInput = document.getElementById("room-code");
  const actionsEl = document.getElementById("actions");
  const seatsEl = document.getElementById("seats");
  const logEl = document.getElementById("log");
  const toastEl = document.getElementById("toast");

  let myName = localStorage.getItem("ww_name") || "";
  let roomCode = localStorage.getItem("ww_room") || "";
  if (myName) nameInput.value = myName;
  if (roomCode) roomInput.value = roomCode;

  document.getElementById("btn-create").onclick = () => {
    const name = nameInput.value.trim();
    if (!name) return showToast("请输入昵称", true);
    myName = name;
    localStorage.setItem("ww_name", name);
    socket.emit("create_room", { name });
  };

  document.getElementById("btn-join").onclick = () => {
    const name = nameInput.value.trim();
    const code = roomInput.value.trim();
    if (!name || !code) return showToast("请填写昵称和房间号", true);
    myName = name;
    localStorage.setItem("ww_name", name);
    socket.emit("join_room", { name, room_code: code });
  };

  // 刷新后尝试重连
  if (myName && roomCode) {
    socket.emit("reconnect_room", { name: myName, room_code: roomCode });
  }

  socket.on("joined", (data) => {
    roomCode = data.room_code;
    localStorage.setItem("ww_room", roomCode);
    gate.classList.add("hidden");
    game.classList.remove("hidden");
  });

  socket.on("error", (data) => showToast(data.message || "出错了", true));

  socket.on("private", (data) => {
    if (data.seer_result) {
      showToast(`查验结果：${data.target} 号是【${data.seer_result}】`);
    }
  });

  socket.on("state", (state) => render(state));

  function showToast(msg, isErr = false) {
    toastEl.textContent = msg;
    toastEl.className = "toast" + (isErr ? " err" : "");
  }

  function render(state) {
    document.getElementById("meta-room").textContent = state.room_code;
    document.getElementById("meta-phase").textContent = state.phase_zh;
    document.getElementById("meta-day").textContent = state.day || "-";
    const roleText = state.you?.role_zh
      ? `${state.you.seat} 号 · ${state.you.role_zh}${state.you.alive === false ? "（出局）" : ""}`
      : "未发牌";
    document.getElementById("meta-role").textContent = roleText;

    seatsEl.innerHTML = "";
    state.players.forEach((p) => {
      const div = document.createElement("div");
      div.className = "seat" + (p.alive ? "" : " dead");
      if (p.role === "werewolf") div.classList.add("wolf");
      div.innerHTML = `
        <div class="num">${p.seat} 号座位</div>
        <div class="name">${escapeHtml(p.name)}</div>
        <div class="tag">${p.alive ? (p.role_zh || "存活") : "已出局"}${p.role_zh && p.alive && p.role ? " · " + p.role_zh : ""}</div>
      `;
      seatsEl.appendChild(div);
    });

    logEl.textContent = (state.log || []).join("\n");
    logEl.scrollTop = logEl.scrollHeight;

    renderActions(state);
  }

  function renderActions(state) {
    const a = state.actions || { type: "none" };
    const box = document.createElement("div");
    box.className = "actions-box";

    if (state.phase === "lobby") {
      box.innerHTML = `<p>当前人数：${state.players.length} / 9（至少 6 人开局）</p>`;
      if (state.is_host) {
        const btn = document.createElement("button");
        btn.textContent = "开始游戏";
        btn.onclick = () => socket.emit("start_game");
        box.appendChild(btn);
      } else {
        box.innerHTML += `<p class="hint">等待房主开始…</p>`;
      }
    } else if (a.type === "wolf_kill") {
      box.appendChild(title("选择袭击目标"));
      box.appendChild(targetButtons(a.targets, (seat) => {
        socket.emit("action", { kind: "wolf_kill", target: seat });
      }));
    } else if (a.type === "seer_check") {
      box.appendChild(title("选择查验对象"));
      box.appendChild(targetButtons(a.targets, (seat) => {
        socket.emit("action", { kind: "seer_check", target: seat });
      }));
    } else if (a.type === "witch_act") {
      box.appendChild(title("女巫行动（同晚只能一瓶）"));
      if (a.has_save && a.victim != null) {
        const saveBtn = document.createElement("button");
        saveBtn.textContent = `救 ${a.victim} 号（解药）`;
        saveBtn.onclick = () => socket.emit("action", { kind: "witch_act", use_save: true });
        box.appendChild(saveBtn);
      } else if (!a.has_save) {
        box.appendChild(pText("解药已用完"));
      } else {
        box.appendChild(pText("今夜无人被刀，或无需解药"));
      }
      if (a.has_poison) {
        box.appendChild(pText("或选择毒杀："));
        box.appendChild(targetButtons(a.poison_targets, (seat) => {
          socket.emit("action", { kind: "witch_act", poison_seat: seat });
        }, true));
      }
      const skip = document.createElement("button");
      skip.className = "ghost";
      skip.textContent = "不开药";
      skip.onclick = () => socket.emit("action", { kind: "witch_act" });
      box.appendChild(skip);
    } else if (state.phase === "day_announce" && state.is_host) {
      box.appendChild(title("确认昨夜结果后进入讨论"));
      const btn = document.createElement("button");
      btn.textContent = "进入白天讨论";
      btn.onclick = () => socket.emit("action", { kind: "ack_announce" });
      box.appendChild(btn);
    } else if (a.type === "day_talk") {
      box.appendChild(pText("请自由讨论。房主可结束讨论进入投票。"));
      if (a.can_end_talk) {
        const btn = document.createElement("button");
        btn.textContent = "结束讨论，开始投票";
        btn.onclick = () => socket.emit("action", { kind: "end_talk" });
        box.appendChild(btn);
      }
    } else if (a.type === "vote") {
      box.appendChild(title("投票放逐（可弃权）"));
      box.appendChild(targetButtons(a.targets, (seat) => {
        socket.emit("action", { kind: "vote", target: seat });
      }));
      const skip = document.createElement("button");
      skip.className = "ghost";
      skip.textContent = "弃权";
      skip.onclick = () => socket.emit("action", { kind: "vote", target: 0 });
      box.appendChild(skip);
    } else if (a.type === "hunter_shot") {
      box.appendChild(title("猎人开枪"));
      box.appendChild(targetButtons(a.targets, (seat) => {
        socket.emit("action", { kind: "hunter_shot", target: seat });
      }, true));
      const skip = document.createElement("button");
      skip.className = "ghost";
      skip.textContent = "不开枪";
      skip.onclick = () => socket.emit("action", { kind: "hunter_shot", target: "skip" });
      box.appendChild(skip);
    } else if (a.type === "ended") {
      box.appendChild(title(`游戏结束：${a.winner || state.winner}`));
      box.appendChild(pText("可刷新页面重新开房。"));
    } else if (a.type === "spectate") {
      box.appendChild(pText("你已出局，观战中…"));
    } else {
      box.appendChild(pText("等待其他玩家行动…"));
    }

    // 女巫药信息提示
    if (state.you?.witch && state.phase === "night_witch") {
      const w = state.you.witch;
      box.appendChild(
        pText(`解药：${w.has_save ? "有" : "无"} ｜ 毒药：${w.has_poison ? "有" : "无"} ｜ 今夜刀口：${w.night_victim ?? "无"}`)
      );
    }

    actionsEl.innerHTML = "";
    actionsEl.appendChild(box);
  }

  function title(text) {
    const h = document.createElement("strong");
    h.textContent = text;
    return h;
  }
  function pText(text) {
    const p = document.createElement("p");
    p.textContent = text;
    p.style.margin = "0";
    p.style.color = "var(--muted)";
    return p;
  }
  function targetButtons(targets, onPick, danger = false) {
    const wrap = document.createElement("div");
    wrap.className = "target-list";
    (targets || []).forEach((seat) => {
      const btn = document.createElement("button");
      if (danger) btn.className = "danger";
      btn.textContent = `${seat} 号`;
      btn.onclick = () => onPick(seat);
      wrap.appendChild(btn);
    });
    return wrap;
  }
  function escapeHtml(s) {
    return String(s)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
  }
})();
