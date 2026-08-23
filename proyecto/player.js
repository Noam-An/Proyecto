let ws;
let state = null;
let myPlayerId = localStorage.getItem("silla_player_id") || null;
let selectedAvatar = "🎭";
let camPref = false;
let gotFirstState = false;

const AVATARS = ["🎭","👑","🔥","👻","🐉","🦊","🃏","💀"];

function buildAvatarGrid(){
  const grid = document.getElementById("avatarGrid");
  grid.innerHTML = "";
  AVATARS.forEach(a => {
    const div = document.createElement("div");
    div.className = "avatar-opt" + (a === selectedAvatar ? " selected" : "");
    div.textContent = a;
    div.onclick = () => { selectedAvatar = a; buildAvatarGrid(); };
    grid.appendChild(div);
  });
}
buildAvatarGrid();

function toggleCamPref(){
  camPref = !camPref;
  const btn = document.getElementById("camToggle");
  btn.classList.toggle("active", camPref);
  btn.textContent = camPref ? "📸 Cámara prendida ✓" : "📸 Voy a jugar con la cámara prendida";
  document.getElementById("avatarSection").style.opacity = camPref ? "0.35" : "1";
  document.getElementById("avatarSection").style.pointerEvents = camPref ? "none" : "auto";
}

function connect(){
  const proto = location.protocol === "https:" ? "wss" : "ws";
  ws = new WebSocket(`${proto}://${location.host}/ws`);
  ws.onmessage = (ev) => {
    const msg = JSON.parse(ev.data);
    if (msg.type === "joined"){
      myPlayerId = msg.player_id;
      localStorage.setItem("silla_player_id", myPlayerId);
    } else if (msg.type === "state"){
      state = msg.data;
      gotFirstState = true;
      render();
    }
  };
  ws.onclose = () => setTimeout(connect, 1000);
}
connect();

function send(action, data={}){
  if (ws.readyState === WebSocket.OPEN){
    ws.send(JSON.stringify({action, data}));
  }
}

function joinGame(){
  const name = document.getElementById("nameInput").value.trim();
  const warn = document.getElementById("joinWarning");
  if (!name){
    warn.textContent = "Poné un nombre para entrar.";
    warn.style.display = "block";
    return;
  }
  if (state && state.phase !== "lobby"){
    warn.textContent = "El juego ya empezó — pedile al host que te sume manualmente.";
    warn.style.display = "block";
    return;
  }
  warn.style.display = "none";
  send("join_player", {
    name,
    avatar: camPref ? "" : selectedAvatar,
    camera_on: camPref,
  });
}

function leaveSession(){
  localStorage.removeItem("silla_player_id");
  myPlayerId = null;
  render();
}

function livesDisplay(p){
  if (!p || p.lives <= 0) return "—";
  return "🔥".repeat(Math.min(p.lives, 6));
}

function render(){
  if (!gotFirstState) return;

  const me = myPlayerId ? state.players.find(p => p.id === myPlayerId) : null;

  if (!me){
    // No estoy en la partida (todavía no me uní, o la partida se reinició)
    if (myPlayerId){
      localStorage.removeItem("silla_player_id");
      myPlayerId = null;
    }
    document.getElementById("joinScreen").style.display = "block";
    document.getElementById("gameScreen").style.display = "none";
    const warn = document.getElementById("joinWarning");
    if (state.phase !== "lobby"){
      warn.textContent = "El juego ya está en curso — pedile al host que te sume manualmente.";
      warn.style.display = "block";
    }
    return;
  }

  document.getElementById("joinScreen").style.display = "none";
  document.getElementById("gameScreen").style.display = "block";

  // Mi tarjeta
  document.getElementById("myAvatar").textContent = me.camera_on ? "📸" : (me.avatar || "🎭");
  document.getElementById("myName").textContent = me.name;
  document.getElementById("myLives").textContent = livesDisplay(me);

  const card = document.getElementById("myCard");
  const statusEl = document.getElementById("myStatus");
  const actionsEl = document.getElementById("myActions");
  actionsEl.innerHTML = "";
  const isMyTurn = state.current_turn === me.id && !state.pending_pass;
  const passedToMe = state.pending_pass && state.pending_pass.to === me.id;

  card.classList.toggle("my-turn", isMyTurn || passedToMe);

  if (!me.alive){
    statusEl.textContent = me.in_repechage ? "Estás fuera de esta ronda, atento a la repesca." : "Estás eliminado. Atento, puede haber repesca.";
  } else if (state.phase === "ended"){
    statusEl.textContent = state.alive_count && state.players.find(p=>p.alive)?.id === me.id
      ? "🏆 ¡GANASTE!" : "El juego terminó.";
  } else if (passedToMe){
    statusEl.textContent = "¡Te pasaron la pregunta! Respondé.";
  } else if (isMyTurn){
    statusEl.textContent = "¡TE TOCA A VOS!";
    const alive = state.players.filter(p => p.alive && p.id !== me.id);
    if (alive.length){
      const wrap = document.createElement("div");
      wrap.className = "pass-list";
      const label = document.createElement("div");
      label.className = "eyebrow";
      label.textContent = "Pasar pregunta a:";
      wrap.appendChild(label);
      alive.forEach(p => {
        const btn = document.createElement("button");
        btn.textContent = `↪ ${p.name}`;
        btn.onclick = () => send("pass_question", {to: p.id});
        wrap.appendChild(btn);
      });
      actionsEl.appendChild(wrap);
    }
  } else {
    const cur = state.players.find(p => p.id === state.current_turn);
    statusEl.textContent = cur ? `Le toca a ${cur.name}...` : "Esperando...";
  }

  // Toggle de cámara propio
  if (me.alive){
    const camBtn = document.createElement("button");
    camBtn.style.marginTop = "10px";
    camBtn.className = "ghost";
    camBtn.style.fontSize = "12px";
    camBtn.textContent = me.camera_on ? "📸 Cámara ON" : "Activar cámara";
    camBtn.onclick = () => send("toggle_camera", {id: me.id});
    actionsEl.appendChild(camBtn);
  }

  // Pregunta en pantalla
  const qBox = document.getElementById("questionBox");
  if (state.show_questions_mode && state.current_question){
    qBox.style.display = "block";
    document.getElementById("questionText").textContent = state.current_question.text;
    const letters = ["A","B","C","D"];
    document.getElementById("questionOptions").innerHTML = (state.current_question.options || [])
      .map((o,i) => `<span class="badge" style="font-size:13px; padding:6px 12px;">${letters[i]}. ${o}</span>`)
      .join("");
  } else {
    qBox.style.display = "none";
  }

  // Estado global
  const g = document.getElementById("globalStatus");
  if (state.phase === "lobby"){
    g.textContent = `Esperando en el lobby — ${state.total_count} en la sala.`;
  } else if (state.phase === "fifty_fifty" && state.fifty_fifty){
    g.textContent = state.fifty_fifty.revealed_index !== null
      ? `Resultado del 50/50 de ${state.fifty_fifty.target_name}: ${state.fifty_fifty.options[state.fifty_fifty.revealed_index]}`
      : `🎲 Se abrió el 50/50 para ${state.fifty_fifty.target_name}...`;
  } else if (state.phase === "ended"){
    const winner = state.players.find(p => p.alive);
    g.textContent = winner ? `🏆 ${winner.name} ganó la partida.` : "Juego terminado.";
  } else {
    g.textContent = `${state.alive_count} / ${state.total_count} siguen en pie.`;
  }
  document.getElementById("potValue").textContent = state.pot;
}
