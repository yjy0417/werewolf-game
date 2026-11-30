(() => {
  const socket = io({ transports: ["websocket", "polling"] });

  const gate = document.getElementById("gate");
  const game = document.getElementById("game");
  const nameInput = document.getElementById("name");
  const roomInput = document.getElementById("room-code");
  const actionsEl = document.getElementById("actions");
  const seatsEl = document.getElementById("seats");
  const logEl = document.getElementById("log");
  const toastEl = document.getElementById("toast");
  const gateToast = document.getElementById("gate-toast");
  const banner = document.getElementById("banner");
  const timelineEl = document.getElementById("timeline");
  const connDot = document.getElementById("conn-dot");
  const connText = document.getElementById("conn-text");

  let myName = localStorage.getItem("ww_name") || "";
  let roomCode = localStorage.getItem("ww_room") || "";
  let lastState = null;
  let bannerTimer = null;

  if (myName) nameInput.value = myName;
  if (roomCode) roomInput.value = roomCode;

  const PHASE_STEPS = [
    { key: "lobby", label: "大厅" },
    { key: "night_werewolf", label: "狼人" },
    { key: "night_seer", label: "预言家" },
    { key: "night_witch", label: "女巫" },
    { key: "day_announce", label: "天亮" },
    { key: "day_talk", label: "讨论" },
    { key: "day_vote", label: "投票" },
    { key: "hunter_shot", label: "猎人" },
    { key: "ended", label: "结束" },
  ];

  document.getElementById("btn-create").onclick = () => {
    const name = nameInput.value.trim();
    if (!name) return flash("请输入昵称", true);
    myName = name;
    localStorage.setItem("ww_name", name);
    socket.emit("create_room", { name });
  };

  document.getElementById("btn-join").onclick = () => {
    const name = nameInput.value.trim();
    const code = roomInput.value.trim();
    if (!name || !code) return flash("请填写昵称和房间号", true);
    myName = name;
    localStorage.setItem("ww_name", name);
    socket.emit("join_room", { name, room_code: code });
  };

  document.getElementById("btn-copy").onclick = async () => {
    const code = document.getElementById("meta-room").textContent.trim();
    if (!code) return;
    try {
      await navigator.clipboard.writeText(code);
      flash(`房间号 ${code} 已复制`, false);
    } catch {
      flash(`房间号：${code}`, false);
    }
  };

  document.getElementById("btn-clear-local").onclick = () => {
    logEl.textContent = "";
  };

  nameInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") document.getElementById("btn-create").click();
  });
  roomInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") document.getElementById("btn-join").click();
  });

  if (myName && roomCode) {
    socket.emit("reconnect_room", { name: myName, room_code: roomCode });
  }

  socket.on("connect", () => setConn(true));
  socket.on("disconnect", () => setConn(false));

  socket.on("joined", (data) => {
    roomCode = data.room_code;
    localStorage.setItem("ww_room", roomCode);
    gate.classList.add("hidden");
    game.classList.remove("hidden");
    flash(`已进入房间 ${roomCode}`, false);
  });

  socket.on("error", (data) => flash(data.message || "出错了", true));

  socket.on("private", (data) => {
    if (data.seer_result) {
      flash(`查验结果：${data.target} 号是【${data.seer_result}】`, false, 5000);
    }
  });

  socket.on("state", (state) => {
    lastState = state;
    render(state);
  });

  function setConn(ok) {
    connDot.classList.toggle("off", !ok);
    connText.textContent = ok ? "已连接" : "已断开";
  }

  function flash(msg, isErr = false, ms = 2800) {
    const onGate = !game.classList.contains("hidden") === false;
    if (gate && !gate.classList.contains("hidden")) {
      gateToast.textContent = msg;
      gateToast.className = "toast" + (isErr ? " err" : "");
    }
    toastEl.textContent = msg;
    toastEl.className = "toast" + (isErr ? " err" : "");

    banner.textContent = msg;
    banner.className = "banner " + (isErr ? "err" : "ok");
    clearTimeout(bannerTimer);
    bannerTimer = setTimeout(() => banner.classList.add("hidden"), ms);

    // silence unused
    void onGate;
  }

  function render(state) {
    document.getElementById("meta-room").textContent = state.room_code;
    document.getElementById("meta-phase").textContent = state.phase_zh;
    document.getElementById("meta-day").textContent = state.day || "-";

    const roleText = state.you?.role_zh
      ? `${state.you.seat} 号 · ${state.you.role_zh}${state.you.alive === false ? "（出局）" : ""}`
      : "未发牌";
    document.getElementById("meta-role").textContent = roleText;

    const alive = (state.players || []).filter((p) => p.alive).length;
    document.getElementById("alive-count").textContent = `存活 ${alive}/${state.players.length}`;

    renderTimeline(state.phase);
    renderSeats(state);
    logEl.textContent = (state.log || []).join("\n");
    logEl.scrollTop = logEl.scrollHeight;
    renderActions(state);
  }

  function renderTimeline(phase) {
    const idx = PHASE_STEPS.findIndex((s) => s.key === phase);
    timelineEl.innerHTML = "";
    PHASE_STEPS.forEach((step, i) => {
      const el = document.createElement("span");
      el.className = "step";
      if (i < idx) el.classList.add("done");
      if (i === idx) el.classList.add("active");
      el.textContent = step.label;
      timelineEl.appendChild(el);
    });
  }

  function renderSeats(state) {
    seatsEl.innerHTML = "";
    const mySeat = state.you?.seat;
    state.players.forEach((p, i) => {
      const div = document.createElement("div");
      div.className = "seat";
      div.style.animationDelay = `${i * 0.03}s`;
      if (!p.alive) div.classList.add("dead");
      if (p.role === "werewolf") div.classList.add("wolf");
      if (mySeat && p.seat === mySeat) div.classList.add("me");

      const status = !p.alive
        ? "已出局"
        : p.role_zh
          ? p.role_zh
          : "存活";

      div.innerHTML = `
        <div class="num">${p.seat} 号座位</div>
        <div class="name">${escapeHtml(p.name)}</div>
        <div class="tag">${status}</div>
        ${mySeat && p.seat === mySeat ? '<span class="badge">我</span>' : ""}
      `;
      seatsEl.appendChild(div);
    });
  }

  function nameOf(state, seat) {
    const p = (state.players || []).find((x) => x.seat === seat);
    return p ? p.name : "";
  }

  function renderActions(state) {
    const a = state.actions || { type: "none" };
    const box = document.createElement("div");
    box.className = "actions-box";
    const hint = document.getElementById("turn-hint");

    const setHint = (text) => {
      hint.textContent = text || "";
    };

    if (state.phase === "lobby") {
      setHint("等待开局");
      box.appendChild(title("大厅准备中"));
      box.appendChild(desc(`当前 ${state.players.length} / 9 人，满 6 人即可开局。`));
      if (state.is_host) {
        const btn = document.createElement("button");
        btn.textContent = "开始游戏";
        btn.disabled = state.players.length < 6;
        btn.onclick = () => socket.emit("start_game");
        box.appendChild(btn);
        if (state.players.length < 6) {
          box.appendChild(desc(`还差 ${6 - state.players.length} 人。把房间号发给队友吧。`));
        }
      } else {
        box.appendChild(desc("等待房主开始游戏…"));
      }
    } else if (a.type === "wolf_kill") {
      setHint("轮到你了");
      box.appendChild(title("狼人袭击"));
      box.appendChild(desc("选择今晚要刀的好人。狼人需全员投完才进入下一阶段。"));
      box.appendChild(targetButtons(state, a.targets, (seat) => {
        socket.emit("action", { kind: "wolf_kill", target: seat });
      }));
    } else if (a.type === "seer_check") {
      setHint("轮到你了");
      box.appendChild(title("预言家查验"));
      box.appendChild(desc("选择一名玩家，得知其阵营（狼人 / 好人）。"));
      box.appendChild(targetButtons(state, a.targets, (seat) => {
        socket.emit("action", { kind: "seer_check", target: seat });
      }));
    } else if (a.type === "witch_act") {
      setHint("轮到你了");
      box.appendChild(title("女巫用药"));
      box.appendChild(desc("同一晚只能使用一瓶药。"));
      if (a.has_save && a.victim != null) {
        const saveBtn = document.createElement("button");
        saveBtn.textContent = `救 ${a.victim} 号 ${nameOf(state, a.victim)}（解药）`;
        saveBtn.onclick = () => socket.emit("action", { kind: "witch_act", use_save: true });
        box.appendChild(saveBtn);
      } else if (!a.has_save) {
        box.appendChild(desc("解药已用完。"));
      } else {
        box.appendChild(desc("今夜无人被刀，或无需解药。"));
      }
      if (a.has_poison) {
        box.appendChild(desc("或选择毒杀："));
        box.appendChild(targetButtons(state, a.poison_targets, (seat) => {
          socket.emit("action", { kind: "witch_act", poison_seat: seat });
        }, true));
      }
      const skip = document.createElement("button");
      skip.className = "ghost";
      skip.textContent = "不开药";
      skip.onclick = () => socket.emit("action", { kind: "witch_act" });
      box.appendChild(skip);
      if (state.you?.witch) {
        const w = state.you.witch;
        box.appendChild(
          desc(`药袋：解药 ${w.has_save ? "有" : "无"} ｜ 毒药 ${w.has_poison ? "有" : "无"} ｜ 刀口 ${w.night_victim ?? "无"}`)
        );
      }
    } else if (state.phase === "day_announce" && state.is_host) {
      setHint("房主操作");
      box.appendChild(title("昨夜已结算"));
      const deaths = (state.night_deaths || []).length
        ? `死亡：${state.night_deaths.join("、")} 号`
        : "昨夜平安夜";
      box.appendChild(desc(deaths));
      const btn = document.createElement("button");
      btn.textContent = "进入白天讨论";
      btn.onclick = () => socket.emit("action", { kind: "ack_announce" });
      box.appendChild(btn);
    } else if (a.type === "day_talk") {
      setHint(state.is_host ? "房主可推进" : "讨论中");
      box.appendChild(title("白天讨论"));
      box.appendChild(desc("请当面或语音讨论。房主确认后进入投票。"));
      if (a.can_end_talk) {
        const btn = document.createElement("button");
        btn.textContent = "结束讨论，开始投票";
        btn.onclick = () => socket.emit("action", { kind: "end_talk" });
        box.appendChild(btn);
      }
    } else if (a.type === "vote") {
      setHint("轮到你了");
      box.appendChild(title("投票放逐"));
      box.appendChild(desc("票数最高且唯一者出局；平票或全弃权则无人出局。"));
      box.appendChild(targetButtons(state, a.targets, (seat) => {
        socket.emit("action", { kind: "vote", target: seat });
      }));
      const skip = document.createElement("button");
      skip.className = "ghost";
      skip.textContent = "弃权";
      skip.onclick = () => socket.emit("action", { kind: "vote", target: 0 });
      box.appendChild(skip);
    } else if (a.type === "hunter_shot") {
      setHint("轮到你了");
      box.appendChild(title("猎人开枪"));
      box.appendChild(desc("你可以带走一名存活玩家，也可以选择不开枪。"));
      box.appendChild(targetButtons(state, a.targets, (seat) => {
        socket.emit("action", { kind: "hunter_shot", target: seat });
      }, true));
      const skip = document.createElement("button");
      skip.className = "ghost";
      skip.textContent = "不开枪";
      skip.onclick = () => socket.emit("action", { kind: "hunter_shot", target: "skip" });
      box.appendChild(skip);
    } else if (a.type === "ended") {
      setHint("终局");
      box.appendChild(title(`游戏结束 · ${a.winner || state.winner}`));
      box.appendChild(desc("刷新页面可重新开房。"));
    } else if (a.type === "spectate") {
      setHint("观战");
      box.appendChild(title("你已出局"));
      box.appendChild(desc("可以继续观看战报与座位变化。"));
    } else {
      setHint("等待中");
      box.appendChild(title("等待其他玩家"));
      box.appendChild(desc("当前阶段轮到其他角色行动，请稍候。"));
    }

    actionsEl.innerHTML = "";
    actionsEl.appendChild(box);
  }

  function title(text) {
    const h = document.createElement("h3");
    h.className = "action-title";
    h.textContent = text;
    return h;
  }

  function desc(text) {
    const p = document.createElement("p");
    p.className = "action-desc";
    p.textContent = text;
    return p;
  }

  function targetButtons(state, targets, onPick, danger = false) {
    const wrap = document.createElement("div");
    wrap.className = "target-list";
    (targets || []).forEach((seat) => {
      const btn = document.createElement("button");
      if (danger) btn.className = "danger";
      const n = nameOf(state, seat);
      btn.textContent = n ? `${seat} 号 · ${n}` : `${seat} 号`;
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

  // keep lastState referenced for future extensions
  void lastState;
})();
