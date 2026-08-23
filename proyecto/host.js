let ws;
let state = null;

function connect(){
  const proto = location.protocol === "https:" ? "wss" : "ws";
  ws = new WebSocket(`${proto}://${location.host}/ws`);
  ws.onmessage = (ev) => {
    const msg = JSON.parse(ev.data);
    if (msg.type === "state"){
      state = msg.data;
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

function addPlayer(){
  const input = document.getElementById("nameInput");
  const name = input.value.trim();
  if (!name) return;
  send("add_player", {name});
  input.value = "";
}

function setTimer(seconds){ send("set_timer", {seconds}); }

function markResult(correct){ send("mark_result", {correct}); }

function showQuestion(){
  const text = document.getElementById("qText").value.trim();
  if (!text) return;
  const options = ["qOptA","qOptB","qOptC","qOptD"]
    .map(id => document.getElementById(id).value.trim())
    .filter(Boolean);
  send("set_question", {text, options});
}

function passQuestion(){
  const sel = document.getElementById("passTarget");
  if (!sel.value) return;
  send("pass_question", {to: sel.value});
}

function setFifty(){
  const a = document.getElementById("optA").value || "Opción A";
  const b = document.getElementById("optB").value || "Opción B";
  send("set_fifty_fifty_options", {option_a: a, option_b: b});
}
function revealFifty(index){ send("reveal_fifty_fifty", {index}); }
function fiftyTargetId(){ return state?.fifty_fifty?.target_player; }

function potAdd(){
  const val = parseFloat(document.getElementById("potAmount").value);
  if (isNaN(val)) return;
  send("pot_add", {amount: val});
  document.getElementById("potAmount").value = "";
}

function livesDisplay(p){
  if (p.lives <= 0) return "—";
  return "🔥".repeat(Math.min(p.lives, 6));
}

function render(){
  if (!state) return;

  document.getElementById("phaseBadge").textContent = state.phase.toUpperCase();
  document.getElementById("phaseBadge").className = "badge phase-" + state.phase;

  const showQMode = document.getElementById("showQMode");
  if (document.activeElement !== showQMode) showQMode.checked = state.show_questions_mode;

  // Lobby
  document.getElementById("lobbyPanel").style.display = state.phase === "lobby" ? "block" : "none";
  const chips = document.getElementById("playerChips");
  chips.innerHTML = "";
  state.players.forEach(p => {
    const chip = document.createElement("div");
    chip.className = "player-chip";
    chip.innerHTML = `${p.name} ${state.phase === "lobby" ? `<button onclick="send('remove_player',{id:'${p.id}'})">×</button>` : ""}`;
    chips.appendChild(chip);
  });

  // Turno actual
  const cur = state.players.find(p => p.id === state.current_turn);
  const box = document.getElementById("currentTurnBox");
  if (state.pending_pass){
    const from = state.players.find(p=>p.id===state.pending_pass.from);
    const to = state.players.find(p=>p.id===state.pending_pass.to);
    box.innerHTML = `<strong>Pregunta pasada:</strong> ${from?.name} → ${to?.name}. Marcá si <strong>${to?.name}</strong> acertó o falló.`;
  } else if (cur){
    box.innerHTML = `Le toca a <strong>${cur.name}</strong> (${cur.lives} vida${cur.lives===1?"":"s"}) — ${state.timer_remaining}s / ${state.timer_total}s`;
  } else {
    box.textContent = "—";
  }

  // Pass target select
  const sel = document.getElementById("passTarget");
  const curSel = sel.value;
  sel.innerHTML = "<option value=''>Elegir rival...</option>";
  state.players.filter(p => p.alive && p.id !== state.current_turn).forEach(p => {
    const opt = document.createElement("option");
    opt.value = p.id; opt.textContent = p.name;
    sel.appendChild(opt);
  });
  if (curSel) sel.value = curSel;

  // Fifty fifty panel
  const fp = document.getElementById("fiftyPanel");
  fp.style.display = state.phase === "fifty_fifty" ? "block" : "none";
  if (state.fifty_fifty){
    document.getElementById("fiftyTarget").innerHTML = `Eliminado: <strong>${state.fifty_fifty.target_name}</strong>`;
    if (state.fifty_fifty.revealed_index !== null && state.fifty_fifty.options){
      document.getElementById("fiftyTarget").innerHTML += `<br>Resultado: <span style="color:var(--gold)">${state.fifty_fifty.options[state.fifty_fifty.revealed_index]}</span>`;
    }
  }

  // Seats
  const seats = document.getElementById("seats");
  seats.innerHTML = "";
  document.getElementById("aliveCount").textContent = `${state.alive_count} / ${state.total_count} en pie`;
  state.players.forEach(p => {
    const div = document.createElement("div");
    div.className = "seat" + (p.id === state.current_turn ? " turn" : "") + (!p.alive ? " dead" : "") + (p.in_repechage ? " repechage" : "");
    div.innerHTML = `
      ${p.is_mystery ? `<div class="mystery-badge">★3</div>` : ""}
      ${p.camera_on ? `<div class="cam">📸</div>` : ""}
      <div style="font-size:20px;">${p.camera_on ? "" : (p.avatar || "🎭")}</div>
      <div class="name">${p.name}</div>
      <div class="lives">${livesDisplay(p)}</div>
      ${p.orbs ? `<div class="orb">🔮×${p.orbs}</div>` : ""}
    `;
    if (!p.alive && state.phase !== "ended"){
      const btn = document.createElement("button");
      btn.textContent = "♻️ repesca";
      btn.style.marginTop = "6px"; btn.style.fontSize="10px"; btn.style.padding="4px 6px";
      btn.onclick = () => send("send_to_repechage", {id: p.id});
      div.appendChild(btn);
    }
    seats.appendChild(div);
  });

  // Camera / orbs list
  const camList = document.getElementById("cameraList");
  camList.innerHTML = "";
  state.players.forEach(p => {
    const row = document.createElement("div");
    row.className = "row";
    row.innerHTML = `
      <span style="width:120px; overflow:hidden; text-overflow:ellipsis;">${p.name}</span>
      <button onclick="send('toggle_camera',{id:'${p.id}'})">${p.camera_on ? "📸 ON" : "cámara OFF"}</button>
      <button class="gold" onclick="send('give_orb',{id:'${p.id}'})">+ orbe (${p.orbs})</button>
    `;
    camList.appendChild(row);
  });

  // Log
  document.getElementById("log").innerHTML = state.log.slice().reverse().map(l => `<div>${l}</div>`).join("");
}
