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
  const roleModal = document.getElementById("role-modal");
  const roleTitle = document.getElementById("role-modal-title");
  const roleDesc = document.getElementById("role-modal-desc");

  let myName = localStorage.getItem("ww_name") || "";
  let roomCode = localStorage.getItem("ww_room") || "";
  let lastState = null;
  let bannerTimer = null;
  let roleRevealShown = false;
  let lastPhase = null;

  const ROLE_HELP = {
    werewolf: "普通狼人：与狼同伴互认，夜晚共同出刀；白天可自爆。警长竞选首爆暂停次日续办，再爆则双爆吞警徽。不知道机械狼是谁。",
    mechanical_wolf: "与狼队不见面，不能自爆。第一夜必须学习。夜间技能一般从第二天晚上起才可用；例外：学猎人后，当晚若非毒死亡也可开枪。",
    villager: "平民：没有夜间技能，靠发言投票。",
    medium: "通灵师：每晚查验真实身份。未学习的机械狼显示为「狼人」，已学习则显示其学习后的身份。",
    seer: "预言家：每晚查验阵营（狼人/好人）。",
    witch: "女巫：解药与毒药各一瓶，同晚只能用一瓶；首夜不能自救。若与守卫同守同救同一刀口，对方仍会死。",
    hunter: "猎人：被刀或同守同救可开枪；被毒不能开枪。每晚有猎人环节，会告知你今夜的开枪情况。",
    guard: "守卫：每晚守护一人，不能连续两晚守同一人；可挡狼刀。若与女巫解药同守同救，刀口仍死亡。",
  };

  if (myName) nameInput.value = myName;
  if (roomCode) roomInput.value = roomCode;

  const PHASE_STEPS = [
    { key: "lobby", label: "大厅" },
    { key: "night_guard", label: "守卫" },
    { key: "night_werewolf", label: "狼刀" },
    { key: "night_mech_learn", label: "学习" },
    { key: "night_medium", label: "通灵" },
    { key: "night_seer", label: "预言" },
    { key: "night_witch", label: "女巫" },
    { key: "night_hunter", label: "猎人" },
    { key: "day_announce", label: "天亮" },
    { key: "sheriff_run", label: "上警" },
    { key: "sheriff_withdraw", label: "退水" },
    { key: "sheriff_elect", label: "警下票" },
    { key: "sheriff_transfer", label: "交徽" },
    { key: "day_talk", label: "讨论" },
    { key: "day_vote", label: "投票" },
    { key: "day_double_explode", label: "双爆" },
    { key: "hunter_shot", label: "开枪" },
    { key: "ended", label: "结束" },
  ];

  function preferredSeat() {
    const el = document.getElementById("seat-pick");
    const v = el ? el.value : "";
    return v ? Number(v) : null;
  }

  document.getElementById("btn-create").onclick = () => {
    const name = nameInput.value.trim();
    if (!name) return flash("请输入昵称", true);
    myName = name;
    localStorage.setItem("ww_name", name);
    const seat = preferredSeat();
    socket.emit("create_room", seat ? { name, seat } : { name });
  };

  document.getElementById("btn-join").onclick = () => {
    const name = nameInput.value.trim();
    const code = roomInput.value.trim();
    if (!name || !code) return flash("请填写昵称和房间号", true);
    myName = name;
    localStorage.setItem("ww_name", name);
    const seat = preferredSeat();
    const payload = { name, room_code: code };
    if (seat) payload.seat = seat;
    socket.emit("join_room", payload);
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

  document.getElementById("btn-leave").onclick = () => {
    if (!confirm("确定退出房间？")) return;
    socket.emit("leave_room");
  };

  document.getElementById("btn-restart").onclick = () => {
    if (!confirm("确定重新开局？将回到大厅并保留当前玩家/机器人。")) return;
    socket.emit("restart_game");
  };

  document.getElementById("role-modal-close").onclick = () => {
    roleModal.classList.add("hidden");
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

  socket.on("left", () => {
    localStorage.removeItem("ww_room");
    roomCode = "";
    roleRevealShown = false;
    lastPhase = null;
    game.classList.add("hidden");
    gate.classList.remove("hidden");
    flash("已退出房间", false);
  });

  socket.on("game_reset", () => {
    roleRevealShown = false;
    flash("已重新开局，回到大厅", false);
  });

  socket.on("error", (data) => flash(data.message || "出错了", true));

  socket.on("private", (data) => {
    if (data.seer_result) {
      flash(`查验结果：${data.target} 号身份是【${data.seer_result}】`, false, 6000);
    }
    if (data.mech_learn) {
      const m = data.mech_learn;
      roleTitle.textContent = `学到了：${m.role_zh}`;
      roleDesc.textContent =
        `你学习了 ${m.seat} 号（${m.name}）。\n真实身份：【${m.role_zh}】\n技能：${m.skill_when}`;
      roleModal.classList.remove("hidden");
      flash(m.note || `学习成功：${m.seat} 号是【${m.role_zh}】`, false, 8000);
    }
  });

  socket.on("state", (state) => {
    lastState = state;
    maybeShowRole(state);
    lastPhase = state.phase;
    render(state);
  });

  function maybeShowRole(state) {
    const leftLobby = lastPhase === "lobby" && state.phase !== "lobby";
    if (leftLobby) roleRevealShown = false;
    if (state.phase === "lobby") {
      roleRevealShown = false;
      return;
    }
    if (!roleRevealShown && state.you?.role_zh) {
      roleRevealShown = true;
      roleTitle.textContent = state.you.role_zh;
      roleDesc.textContent =
        `你是 ${state.you.seat} 号 · ${state.you.role_zh}。` +
        (ROLE_HELP[state.you.role] || "");
      roleModal.classList.remove("hidden");
    }
  }

  function setConn(ok) {
    connDot.classList.toggle("off", !ok);
    connText.textContent = ok ? "已连接" : "已断开";
  }

  function flash(msg, isErr = false, ms = 2800) {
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
  }

  function render(state) {
    document.getElementById("meta-room").textContent = state.room_code;
    document.getElementById("meta-phase").textContent = state.phase_zh;
    document.getElementById("meta-day").textContent = state.day || "-";

    let roleText = state.you?.role_zh
      ? `${state.you.seat} 号 · ${state.you.role_zh}${state.you.alive === false ? "（出局）" : ""}`
      : "未发牌";
    if (state.you?.role === "mechanical_wolf" && state.you?.mech?.learned) {
      const m = state.you.mech;
      roleText += `｜已学 ${m.learned_seat} 号=${m.learned_role_zh}`;
      if (!m.skills_ready && m.learned_role !== "hunter" && m.learned_role !== "villager") {
        roleText += "（次夜生效）";
      }
    }
    document.getElementById("meta-role").textContent = roleText;

    const alive = (state.players || []).filter((p) => p.alive).length;
    document.getElementById("alive-count").textContent = `存活 ${alive}/${state.players.length}`;

    // 非房主隐藏重开按钮语义：仍显示，点了会报错；更好是禁用
    const restartBtn = document.getElementById("btn-restart");
    restartBtn.disabled = !state.is_host;
    restartBtn.title = state.is_host ? "回到大厅并保留座位" : "仅房主可重新开局";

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
    const bySeat = {};
    (state.players || []).forEach((p) => {
      bySeat[p.seat] = p;
    });
    const lobbyPick = !!state.can_pick_seat;
    const seatNums = lobbyPick
      ? Array.from({ length: 12 }, (_, i) => i + 1)
      : Object.keys(bySeat)
          .map(Number)
          .sort((a, b) => a - b);

    seatNums.forEach((seat) => {
      const p = bySeat[seat];

      const div = document.createElement("div");
      div.className = "seat";
      div.style.animationDelay = `${(seat - 1) * 0.02}s`;

      if (!p) {
        div.classList.add("empty");
        div.innerHTML = `
          <div class="num">${seat} 号座位</div>
          <div class="name">空位</div>
          <div class="tag">点击入座</div>
        `;
        div.title = `坐到 ${seat} 号`;
        div.onclick = () => socket.emit("claim_seat", { seat });
        seatsEl.appendChild(div);
        return;
      }

      if (!p.alive) div.classList.add("dead");
      if (p.role === "werewolf") div.classList.add("wolf");
      if (p.is_bot) div.classList.add("bot");
      if (p.is_sheriff) div.classList.add("sheriff");
      if (p.is_candidate) div.classList.add("candidate");
      if (mySeat && p.seat === mySeat) div.classList.add("me");

      const status = state.phase === "lobby"
        ? (p.is_bot ? "机器人" : "已入座")
        : !p.alive
          ? "已出局"
          : p.role_zh
            ? p.role_zh
            : "存活";
      const extra = [];
      if (p.is_sheriff) extra.push("警徽");
      if (p.is_candidate) extra.push("警上");
      const badges = [];
      if (mySeat && p.seat === mySeat) badges.push('<span class="badge">我</span>');
      if (p.is_sheriff) badges.push('<span class="badge sheriff-badge">警长</span>');
      if (p.is_candidate) badges.push('<span class="badge candidate-badge">警上</span>');

      div.innerHTML = `
        <div class="num">${p.seat} 号座位</div>
        <div class="name">${escapeHtml(p.name)}</div>
        <div class="tag">${status}${extra.length ? " · " + extra.join(" · ") : ""}</div>
        ${badges.join("")}
      `;
      seatsEl.appendChild(div);
    });
  }

  function nameOf(state, seat) {
    const p = (state.players || []).find((x) => x.seat === seat);
    return p ? p.name : "";
  }

  function appendExplodeButton(box, state, a) {
    if (!a?.can_explode) return;
    const electHint =
      !state.sheriff_seat && (state.election_explode_count || 0) >= 1
        ? "（再爆将双爆吞警徽）"
        : state.phase?.startsWith("sheriff_")
          ? "（竞选首爆会暂停，次日续办）"
          : "（可接双爆吞警徽）";
    const btn = document.createElement("button");
    btn.className = "danger";
    btn.textContent = `自爆亮身份 ${electHint}`;
    btn.onclick = () => {
      if (confirm("确认自爆？将立即亮出狼人身份并打断当前白天流程。")) {
        socket.emit("action", { kind: "wolf_explode" });
      }
    };
    box.appendChild(btn);
  }

  function renderActions(state) {
    const a = state.actions || { type: "none" };
    const box = document.createElement("div");
    box.className = "actions-box";
    const hint = document.getElementById("turn-hint");
    const setHint = (text) => {
      hint.textContent = text || "";
    };

    if (state.you?.role === "mechanical_wolf" && state.you?.mech?.learned) {
      const m = state.you.mech;
      const ban = document.createElement("div");
      ban.className = "mech-banner";
      ban.textContent =
        m.note ||
        `已学习 ${m.learned_seat} 号 → 【${m.learned_role_zh}】` +
          (m.skills_ready ? "（技能已生效，可从今晚用）" : "（须等第二天晚上才能用）");
      box.appendChild(ban);
    } else if (state.you?.role === "mechanical_wolf" && state.you?.mech && !state.you.mech.learned) {
      const ban = document.createElement("div");
      ban.className = "mech-banner";
      ban.textContent = "你尚未学习（第一夜必须学）。与狼队不见面；小狼全灭后你才有狼刀。";
      box.appendChild(ban);
    }

    if (state.phase === "lobby") {
      setHint("等待开局");
      box.appendChild(title("大厅准备中"));
      box.appendChild(desc(`当前 ${state.players.length} / 12 人，满 6 人即可开局。`));
      if (state.is_host) {
        if (state.players.length < 6) {
          const fill = document.createElement("button");
          fill.textContent = `补机器人到 6 人（还差 ${6 - state.players.length}）`;
          fill.onclick = () => socket.emit("fill_bots", { target: 6 });
          box.appendChild(fill);
        }
        if (state.players.length < 12) {
          const fill12 = document.createElement("button");
          fill12.className = state.players.length < 6 ? "ghost" : "";
          fill12.textContent = `补机器人到 12 人（还差 ${12 - state.players.length}）`;
          fill12.onclick = () => socket.emit("fill_bots", { target: 12 });
          box.appendChild(fill12);
        }
        const btn = document.createElement("button");
        btn.textContent = "开始游戏";
        btn.disabled = state.players.length < 6;
        btn.onclick = () => socket.emit("start_game");
        box.appendChild(btn);
      } else {
        box.appendChild(desc("等待房主补位/开始游戏…"));
      }
    } else if (a.type === "guard") {
      setHint("轮到你了");
      box.appendChild(title("守卫守护"));
      box.appendChild(desc("选择守护对象（不能连续两晚守同一人）。可挡狼刀；若与女巫解药同守同救，刀口仍死亡。"));
      box.appendChild(targetButtons(state, a.targets, (seat) => {
        socket.emit("action", { kind: "guard", target: seat });
      }));
      if (a.can_skip) {
        const skip = document.createElement("button");
        skip.className = "ghost";
        skip.textContent = "空守";
        skip.onclick = () => socket.emit("action", { kind: "guard_skip" });
        box.appendChild(skip);
      }
    } else if (a.type === "wolf_kill") {
      setHint("轮到你了");
      box.appendChild(title("狼刀出击"));
      box.appendChild(desc("普通狼互认；机械狼不在狼队视野中。小狼全灭后机械狼才有刀。"));
      box.appendChild(targetButtons(state, a.targets, (seat) => {
        socket.emit("action", { kind: "wolf_kill", target: seat });
      }));
    } else if (a.type === "mech_learn") {
      setHint("轮到你了");
      box.appendChild(title("机械狼 · 学习"));
      const must = !!a.must_learn;
      box.appendChild(
        desc(
          must
            ? "第一夜必须学习。夜间技能一般次夜起可用；学猎人则当晚非毒死亡也可开枪。女巫毒/通灵/守卫/破盾刀仍次夜起。"
            : "点选学习目标。夜间技能一般次夜起可用；猎人枪可在学到当晚非毒死亡时用。也可本夜不学。"
        )
      );
      box.appendChild(targetButtons(state, a.targets, (seat) => {
        socket.emit("action", { kind: "mech_learn", target: seat });
      }));
      if (!must) {
        const skip = document.createElement("button");
        skip.className = "ghost";
        skip.textContent = "本夜不学";
        skip.onclick = () => socket.emit("action", { kind: "mech_learn", target: "skip" });
        box.appendChild(skip);
      }
    } else if (a.type === "medium_check") {
      setHint("轮到你了");
      box.appendChild(title("通灵师查验"));
      box.appendChild(desc("查验真实身份。未学习机械狼显示「狼人」；已学习则显示其伪装身份。"));
      box.appendChild(targetButtons(state, a.targets, (seat) => {
        socket.emit("action", { kind: "medium_check", target: seat });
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
      box.appendChild(title(a.mech_poison_only ? "机械狼 · 毒药" : "女巫用药"));
      box.appendChild(desc(
        a.mech_poison_only
          ? "你学到了女巫：仅有一瓶毒药。"
          : "同一晚只能一瓶药。首夜不可自救。若你救的人同时被守卫守护（同守同救），对方仍会死。"
      ));
      if (a.has_save && a.victim != null) {
        const saveBtn = document.createElement("button");
        const selfSaveBan = state.day === 1 && state.you?.seat === a.victim;
        saveBtn.textContent = selfSaveBan
          ? `救 ${a.victim} 号（首夜不能自救）`
          : `救 ${a.victim} 号 ${nameOf(state, a.victim)}（解药）`;
        saveBtn.disabled = selfSaveBan;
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
      box.appendChild(title("公布昨夜情况"));
      const deaths = (state.night_deaths || []).length
        ? `死亡：${state.night_deaths.join("、")} 号`
        : "昨夜平安夜";
      box.appendChild(desc(deaths));
      const btn = document.createElement("button");
      btn.textContent = "确认昨夜结果并继续";
      btn.onclick = () => socket.emit("action", { kind: "ack_announce" });
      box.appendChild(btn);
    } else if (a.type === "sheriff_run") {
      setHint("上警报名");
      box.appendChild(title("是否上警？"));
      box.appendChild(desc(
        (state.first_night_announce_pending
          ? "首日先竞选警长；警徽落地或狼人自爆后再公布昨夜。双爆板下，昨夜被毒的狼人仍可自爆「吞毒」。"
          : "") +
        "上警＝成为候选人（之后可退水，但不能参与警下投票）。不上警＝警下，稍后给警上投票。普通狼可自爆。"
      ));
      const up = document.createElement("button");
      up.textContent = "上警（竞选）";
      up.onclick = () => socket.emit("action", { kind: "sheriff_run", run: true });
      box.appendChild(up);
      const down = document.createElement("button");
      down.className = "ghost";
      down.textContent = "不上警（警下）";
      down.onclick = () => socket.emit("action", { kind: "sheriff_run", run: false });
      box.appendChild(down);
      appendExplodeButton(box, state, a);
    } else if (a.type === "sheriff_withdraw") {
      setHint("警上决策");
      box.appendChild(title("继续竞选还是退水？"));
      box.appendChild(desc(
        `当前警上：${(a.candidates || state.sheriff_candidates || []).join("、") || "无"} 号。退水＝放弃竞选，之后可参与警下投票；继续竞选则不能投票。`
      ));
      const stay = document.createElement("button");
      stay.textContent = "继续竞选（留在警上）";
      stay.onclick = () => socket.emit("action", { kind: "sheriff_withdraw", withdraw: false });
      box.appendChild(stay);
      const wd = document.createElement("button");
      wd.className = "ghost";
      wd.textContent = "退水（放弃竞选）";
      wd.onclick = () => socket.emit("action", { kind: "sheriff_withdraw", withdraw: true });
      box.appendChild(wd);
      appendExplodeButton(box, state, a);
    } else if (a.type === "sheriff_elect") {
      setHint("警下投票");
      box.appendChild(title("警下投票选警长"));
      box.appendChild(desc(
        `你是警下，请在候选人中选择。候选人：${(a.targets || []).join("、")} 号。警上不可投票。平票/全弃权则无警长。`
      ));
      box.appendChild(targetButtons(state, a.targets, (seat) => {
        socket.emit("action", { kind: "sheriff_elect", target: seat });
      }));
      const skip = document.createElement("button");
      skip.className = "ghost";
      skip.textContent = "弃权";
      skip.onclick = () => socket.emit("action", { kind: "sheriff_elect", target: 0 });
      box.appendChild(skip);
      appendExplodeButton(box, state, a);
    } else if (a.type === "sheriff_transfer") {
      setHint("移交警徽");
      box.appendChild(title("警徽移交"));
      box.appendChild(desc("你已出局。可将警徽交给一名存活玩家，或撕毁警徽。"));
      box.appendChild(targetButtons(state, a.targets, (seat) => {
        socket.emit("action", { kind: "sheriff_transfer", target: seat });
      }));
      const tear = document.createElement("button");
      tear.className = "ghost";
      tear.textContent = "撕毁警徽";
      tear.onclick = () => socket.emit("action", { kind: "sheriff_transfer", target: "tear" });
      box.appendChild(tear);
    } else if (a.type === "day_talk") {
      setHint(state.is_host ? "房主可推进" : "讨论中");
      box.appendChild(title("白天讨论"));
      box.appendChild(desc("可当面讨论。房主确认后进入投票。普通狼可自爆打断白天。"));
      if (a.can_end_talk) {
        const btn = document.createElement("button");
        btn.textContent = "结束讨论，开始投票";
        btn.onclick = () => socket.emit("action", { kind: "end_talk" });
        box.appendChild(btn);
      }
      appendExplodeButton(box, state, a);
    } else if (a.type === "vote") {
      setHint("轮到你了");
      box.appendChild(title("投票放逐"));
      box.appendChild(desc(
        a.is_sheriff
          ? "你是警长，本票计 1.5 票。票数最高且唯一者出局。"
          : "票数最高且唯一者出局；警长票权 1.5。"
      ));
      box.appendChild(targetButtons(state, a.targets, (seat) => {
        socket.emit("action", { kind: "vote", target: seat });
      }));
      const skip = document.createElement("button");
      skip.className = "ghost";
      skip.textContent = "弃权";
      skip.onclick = () => socket.emit("action", { kind: "vote", target: 0 });
      box.appendChild(skip);
      appendExplodeButton(box, state, a);
    } else if (a.type === "day_double_explode") {
      setHint("双爆窗口");
      box.appendChild(title("双爆吞警徽窗口"));
      box.appendChild(desc(
        "一名狼人已自爆。其余普通狼可再爆一次吞掉警徽；若全部选择不双爆，则交徽（如有）后进入黑夜。"
      ));
      if (a.can_explode) {
        const boom = document.createElement("button");
        boom.className = "danger";
        boom.textContent = "双爆吞警徽";
        boom.onclick = () => {
          if (confirm("确认双爆？将吞掉警徽并进入黑夜。")) {
            socket.emit("action", { kind: "wolf_explode" });
          }
        };
        box.appendChild(boom);
      }
      if (a.can_pass) {
        const pass = document.createElement("button");
        pass.className = "ghost";
        pass.textContent = "不双爆";
        pass.onclick = () => socket.emit("action", { kind: "explode_pass" });
        box.appendChild(pass);
      }
      if (a.can_host_skip) {
        const skip = document.createElement("button");
        skip.className = "ghost";
        skip.textContent = "房主确认：无人双爆";
        skip.onclick = () => socket.emit("action", { kind: "explode_skip_window" });
        box.appendChild(skip);
      }
    } else if (a.type === "hunter_status") {
      setHint("猎人夜间环节");
      box.appendChild(title("猎人 · 开枪情况"));
      box.appendChild(desc(a.text || state.you?.hunter_night?.text || "请确认你本夜的开枪情况。"));
      if (a.can_shoot) {
        box.appendChild(desc("天亮确认后你将进入开枪操作。"));
      }
      const btn = document.createElement("button");
      btn.textContent = "知道了";
      btn.onclick = () => socket.emit("action", { kind: "hunter_status_ack" });
      box.appendChild(btn);
    } else if (a.type === "hunter_shot") {
      setHint("轮到你了");
      box.appendChild(title("猎人开枪"));
      box.appendChild(desc("你可以带走一名存活玩家，也可以不开枪。"));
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
      box.appendChild(desc("可点右上角「重新开局」再来一局。"));
      if (state.is_host) {
        const btn = document.createElement("button");
        btn.textContent = "重新开局";
        btn.onclick = () => socket.emit("restart_game");
        box.appendChild(btn);
      }
    } else if (a.type === "spectate") {
      setHint("观战");
      box.appendChild(title("你已出局"));
      box.appendChild(desc("可以继续观看战报与座位变化。"));
    } else if (a.type === "wait") {
      setHint("等待中");
      box.appendChild(title("请等待"));
      box.appendChild(desc(a.hint || "当前阶段请等待其他玩家行动。"));
      if (a.candidates && a.candidates.length) {
        box.appendChild(desc(`当前警上：${a.candidates.join("、")} 号`));
      }
      appendExplodeButton(box, state, a);
    } else {
      setHint("等待中");
      box.appendChild(title("等待其他玩家 / 机器人"));
      box.appendChild(desc("当前阶段轮到其他角色行动，请稍候。"));
      appendExplodeButton(box, state, a);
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

  void lastState;
})();
