let ws;
let lastMysteryRevealed = false;

function connect(){
  const proto = location.protocol === "https:" ? "wss" : "ws";
  ws = new WebSocket(`${proto}://${location.host}/ws`);
  ws.onmessage = (ev) => {
    const msg = JSON.parse(ev.data);
    if (msg.type === "state") render(msg.data);
  };
  ws.onclose = () => setTimeout(connect, 1000);
}
connect();

function livesDisplay(p){
  if (p.lives <= 0) return "—";
  return "🔥".repeat(Math.min(p.lives, 6));
}

function render(state){
  document.getElementById("phaseBadge").textContent = state.phase.toUpperCase();
  document.getElementById("phaseBadge").className = "badge phase-" + state.phase;

  // Turn / timer
  const cur = state.players.find(p => p.id === state.current_turn);
  const turnLine = document.getElementById("turnLine");
  if (state.phase === "lobby"){
    turnLine.textContent = "Esperando que empiece el juego...";
  } else if (state.phase === "ended"){
    const winner = state.players.find(p => p.alive);
    turnLine.innerHTML = winner ? `🏆 <strong>${winner.name}</strong> es el último en pie.` : "Juego terminado.";
  } else if (state.pending_pass){
    const from = state.players.find(p=>p.id===state.pending_pass.from);
    const to = state.players.find(p=>p.id===state.pending_pass.to);
    turnLine.innerHTML = `${from?.name} le pasó la pregunta a <strong>${to?.name}</strong>...`;
  } else if (cur){
    turnLine.innerHTML = `Le toca a <strong>${cur.name}</strong>`;
  } else {
    turnLine.textContent = "—";
  }

  const timerEl = document.getElementById("timer");
  if (state.timer_total > 0 && (state.timer_running || state.timer_remaining < state.timer_total)){
    timerEl.textContent = state.timer_remaining;
    timerEl.classList.toggle("low", state.timer_remaining <= 3);
  } else {
    timerEl.textContent = "--";
    timerEl.classList.remove("low");
  }

  // Pregunta en pantalla
  const qBox = document.getElementById("questionBox");
  if (state.show_questions_mode && state.current_question){
    qBox.style.display = "block";
    document.getElementById("questionText").textContent = state.current_question.text;
    const optsEl = document.getElementById("questionOptions");
    const letters = ["A","B","C","D"];
    optsEl.innerHTML = (state.current_question.options || [])
      .map((o,i) => `<span class="badge" style="font-size:14px; padding:8px 14px;">${letters[i]}. ${o}</span>`)
      .join("");
  } else {
    qBox.style.display = "none";
  }

  // Reveal banner
  const banner = document.getElementById("revealBanner");
  if (state.mystery_revealed){
    const mystery = state.players.find(p => p.is_mystery);
    banner.style.display = "block";
    document.getElementById("revealName").textContent = mystery ? mystery.name : "???";
  } else {
    banner.style.display = "none";
  }

  // Fifty fifty
  const fiftyBox = document.getElementById("fiftyBox");
  if (state.phase === "fifty_fifty" && state.fifty_fifty){
    fiftyBox.style.display = "block";
    document.getElementById("fiftyTargetName").textContent = state.fifty_fifty.target_name || "";
    const optA = document.getElementById("optA");
    const optB = document.getElementById("optB");
    const opts = state.fifty_fifty.options;
    const revealed = state.fifty_fifty.revealed_index;
    optA.textContent = opts ? (revealed === 0 ? opts[0] : "???") : "???";
    optB.textContent = opts ? (revealed === 1 ? opts[1] : "???") : "???";
    optA.style.borderColor = revealed === 0 ? "var(--gold)" : "var(--line)";
    optB.style.borderColor = revealed === 1 ? "var(--gold)" : "var(--line)";
  } else {
    fiftyBox.style.display = "none";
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
    seats.appendChild(div);
  });

  document.getElementById("potValue").textContent = state.pot;
}
