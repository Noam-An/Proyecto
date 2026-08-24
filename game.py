"""
La Última Silla — lógica del juego.
Cada partida vive en un objeto GameState, serializable a dict para persistir
en SQLite y reconstruirse tal cual al reiniciar el servidor.
"""
import asyncio
import random
import string
from typing import Optional


def new_player_id(n=6):
    return "".join(random.choices(string.ascii_uppercase + string.digits, k=n))


class Player:
    def __init__(self, pid: str, name: str):
        self.id = pid
        self.name = name
        self.lives = 1
        self.alive = True
        self.camera_on = False
        self.avatar = "mask"
        self.orbs = 0
        self.in_repechage = False
        self.is_mystery = False
        self.mystery_revealed = False

    def to_dict(self, reveal_mystery: bool):
        return {
            "id": self.id,
            "name": self.name,
            "lives": self.lives,
            "alive": self.alive,
            "camera_on": self.camera_on,
            "avatar": self.avatar,
            "orbs": self.orbs,
            "in_repechage": self.in_repechage,
            "is_mystery": self.is_mystery if (reveal_mystery or self.mystery_revealed) else False,
        }

    def to_persist_dict(self):
        return dict(self.__dict__)

    @classmethod
    def from_dict(cls, d: dict):
        p = cls(d["id"], d["name"])
        p.lives = d.get("lives", 1)
        p.alive = d.get("alive", True)
        p.camera_on = d.get("camera_on", False)
        p.avatar = d.get("avatar", "mask")
        p.orbs = d.get("orbs", 0)
        p.in_repechage = d.get("in_repechage", False)
        p.is_mystery = d.get("is_mystery", False)
        p.mystery_revealed = d.get("mystery_revealed", False)
        return p


class GameState:
    def __init__(self):
        self.players: dict[str, Player] = {}
        self.turn_order: list[str] = []
        self.turn_index: int = 0
        self.phase: str = "lobby"  # lobby | playing | fifty_fifty | repechage | ended
        self.pot: float = 0
        self.pot_label: str = "$"
        self.timer_total: int = 0
        self.timer_remaining: int = 0
        self.timer_running: bool = False
        self.timer_task: Optional[asyncio.Task] = None
        self.fifty_fifty: Optional[dict] = None
        self.log: list[str] = []
        self.mystery_revealed_globally: bool = False
        self.pending_pass: Optional[dict] = None
        # Preguntas en pantalla
        self.show_questions_mode: bool = False
        self.current_question: Optional[dict] = None  # {"text":..., "options":[...]}

    # ---- helpers -----------------------------------------------------
    def add_log(self, text: str):
        self.log.append(text)
        self.log = self.log[-40:]

    def alive_players(self):
        return [p for p in self.players.values() if p.alive]

    def current_player(self) -> Optional[Player]:
        if not self.turn_order:
            return None
        n = len(self.turn_order)
        for i in range(n):
            idx = (self.turn_index + i) % n
            p = self.players.get(self.turn_order[idx])
            if p and p.alive:
                self.turn_index = idx
                return p
        return None

    def advance_turn(self):
        if not self.turn_order:
            return
        n = len(self.turn_order)
        for i in range(1, n + 1):
            idx = (self.turn_index + i) % n
            p = self.players.get(self.turn_order[idx])
            if p and p.alive:
                self.turn_index = idx
                return

    # ---- serialización para el cliente (oculta al misterioso) --------
    def to_dict(self):
        cur = self.current_player()
        return {
            "phase": self.phase,
            "players": [p.to_dict(self.mystery_revealed_globally) for p in self.players.values()],
            "turn_order": self.turn_order,
            "current_turn": cur.id if cur else None,
            "pot": self.pot,
            "pot_label": self.pot_label,
            "timer_total": self.timer_total,
            "timer_remaining": self.timer_remaining,
            "timer_running": self.timer_running,
            "fifty_fifty": self.fifty_fifty,
            "log": self.log,
            "mystery_revealed": self.mystery_revealed_globally,
            "pending_pass": self.pending_pass,
            "alive_count": len(self.alive_players()),
            "total_count": len(self.players),
            "show_questions_mode": self.show_questions_mode,
            "current_question": self.current_question,
        }

    # ---- serialización completa para SQLite (incluye datos ocultos) --
    def to_persist_dict(self):
        return {
            "players": [p.to_persist_dict() for p in self.players.values()],
            "turn_order": self.turn_order,
            "turn_index": self.turn_index,
            "phase": self.phase,
            "pot": self.pot,
            "pot_label": self.pot_label,
            "timer_total": self.timer_total,
            "timer_remaining": self.timer_remaining,
            "fifty_fifty": self.fifty_fifty,
            "log": self.log,
            "mystery_revealed_globally": self.mystery_revealed_globally,
            "pending_pass": self.pending_pass,
            "show_questions_mode": self.show_questions_mode,
            "current_question": self.current_question,
        }

    @classmethod
    def from_dict(cls, d: dict):
        s = cls()
        s.players = {pd["id"]: Player.from_dict(pd) for pd in d.get("players", [])}
        s.turn_order = d.get("turn_order", [])
        s.turn_index = d.get("turn_index", 0)
        s.phase = d.get("phase", "lobby")
        s.pot = d.get("pot", 0)
        s.pot_label = d.get("pot_label", "$")
        s.timer_total = d.get("timer_total", 0)
        s.timer_remaining = d.get("timer_remaining", 0)
        s.timer_running = False  # ningún timer sobrevive a un reinicio
        s.timer_task = None
        s.fifty_fifty = d.get("fifty_fifty")
        s.log = d.get("log", [])
        s.mystery_revealed_globally = d.get("mystery_revealed_globally", False)
        s.pending_pass = d.get("pending_pass")
        s.show_questions_mode = d.get("show_questions_mode", False)
        s.current_question = d.get("current_question")
        return s


# ---------------------------------------------------------------------------
# Timer (por sala)
# ---------------------------------------------------------------------------

def stop_timer_task(state: GameState):
    if state.timer_task and not state.timer_task.done():
        state.timer_task.cancel()
    state.timer_task = None
    state.timer_running = False


async def run_timer(state: GameState, on_tick):
    try:
        while state.timer_remaining > 0 and state.timer_running:
            await asyncio.sleep(1)
            state.timer_remaining -= 1
            await on_tick()
        if state.timer_remaining <= 0:
            state.timer_running = False
            state.add_log("⏱️ Tiempo agotado.")
            await on_tick()
    except asyncio.CancelledError:
        pass


# ---------------------------------------------------------------------------
# Acciones — cada una recibe (state, data, ctx)
# ctx expone: ctx.on_tick() -> corrutina que hace broadcast (usada por el timer)
# ---------------------------------------------------------------------------

def action_add_player(state: GameState, data, ctx):
    if state.phase != "lobby":
        return
    name = (data.get("name") or "").strip()
    if not name:
        return
    pid = new_player_id()
    state.players[pid] = Player(pid, name)
    state.add_log(f"➕ {name} se unió.")


def action_join_player(state: GameState, data, ctx):
    """Un jugador se une desde su propio dispositivo. Devuelve su player_id
    (el dispatcher en main.py se lo manda solo a esa conexión)."""
    if state.phase != "lobby":
        return None
    name = (data.get("name") or "").strip()[:24]
    if not name:
        return None
    avatar = (data.get("avatar") or "mask").strip()
    camera_on = bool(data.get("camera_on"))
    pid = new_player_id()
    p = Player(pid, name)
    p.avatar = avatar
    p.camera_on = camera_on
    state.players[pid] = p
    state.add_log(f"➕ {name} se unió desde su celular.")
    return pid


def action_remove_player(state: GameState, data, ctx):
    pid = data.get("id")
    if pid in state.players and state.phase == "lobby":
        name = state.players[pid].name
        del state.players[pid]
        state.add_log(f"➖ {name} fue quitado.")


def action_start_game(state: GameState, data, ctx):
    if len(state.players) < 2:
        return
    ids = list(state.players.keys())
    random.shuffle(ids)
    state.turn_order = ids
    state.turn_index = 0
    mystery_id = random.choice(ids)
    for pid, p in state.players.items():
        p.alive = True
        p.in_repechage = False
        p.mystery_revealed = False
        if pid == mystery_id:
            p.lives = 3
            p.is_mystery = True
        else:
            p.lives = 1
            p.is_mystery = False
    state.mystery_revealed_globally = False
    state.phase = "playing"
    state.pot = 0
    state.fifty_fifty = None
    state.pending_pass = None
    state.current_question = None
    state.add_log("🎬 ¡Comienza el juego! 16 sillas, un ganador. El de 3 vidas ya fue elegido... en secreto.")


def action_set_timer(state: GameState, data, ctx):
    seconds = int(data.get("seconds", 10))
    stop_timer_task(state)
    state.timer_total = seconds
    state.timer_remaining = seconds
    state.add_log(f"⏱️ Tiempo asignado: {seconds}s")


async def action_start_timer(state: GameState, data, ctx):
    if state.timer_remaining <= 0:
        state.timer_remaining = state.timer_total
    stop_timer_task(state)
    state.timer_running = True
    state.timer_task = asyncio.create_task(run_timer(state, ctx.on_tick))


def action_stop_timer(state: GameState, data, ctx):
    stop_timer_task(state)


def _reveal_mystery_if_needed(state: GameState, player: Player):
    if player.is_mystery and not player.mystery_revealed:
        player.mystery_revealed = True
        state.mystery_revealed_globally = True
        state.add_log(f"🎭 ¡SORPRESA! {player.name} era quien tenía 3 vidas.")


def _eliminate(state: GameState, player: Player):
    player.alive = False
    state.add_log(f"💀 {player.name} se quedó sin vidas. ¡Eliminado!")
    state.fifty_fifty = {
        "target_player": player.id,
        "target_name": player.name,
        "options": None,
        "revealed_index": None,
    }
    state.phase = "fifty_fifty"


def action_mark_result(state: GameState, data, ctx):
    if state.phase != "playing":
        return
    correct = bool(data.get("correct"))
    stop_timer_task(state)

    if state.pending_pass:
        passer = state.players.get(state.pending_pass["from"])
        receiver = state.players.get(state.pending_pass["to"])
        state.pending_pass = None
        if not receiver or not passer:
            return
        if correct:
            receiver.lives += 1
            passer.lives -= 1
            state.add_log(f"🔁 {receiver.name} acertó la pasada (+1 vida) y {passer.name} pierde una vida.")
        else:
            receiver.lives -= 1
            passer.lives -= 1
            state.add_log(f"🔁 {receiver.name} falló la pasada y {passer.name} también pierde una vida.")
        for p in (receiver, passer):
            if p.lives <= 0 and p.alive:
                _reveal_mystery_if_needed(state, p)
                _eliminate(state, p)
        if state.phase == "playing":
            state.advance_turn()
        return

    cur = state.current_player()
    if not cur:
        return
    if correct:
        state.add_log(f"✅ {cur.name} respondió bien.")
        state.advance_turn()
    else:
        cur.lives -= 1
        state.add_log(f"❌ {cur.name} falló.")
        if cur.lives <= 0:
            _reveal_mystery_if_needed(state, cur)
            _eliminate(state, cur)
        else:
            state.advance_turn()


def action_pass_question(state: GameState, data, ctx):
    if state.phase != "playing":
        return
    to_id = data.get("to")
    cur = state.current_player()
    target = state.players.get(to_id)
    if not cur or not target or not target.alive or target.id == cur.id:
        return
    state.pending_pass = {"from": cur.id, "to": to_id}
    state.add_log(f"↪️ {cur.name} le pasa la pregunta a {target.name}.")


def action_set_fifty_fifty_options(state: GameState, data, ctx):
    if state.phase != "fifty_fifty" or not state.fifty_fifty:
        return
    opt_a = data.get("option_a", "Opción A")
    opt_b = data.get("option_b", "Opción B")
    state.fifty_fifty["options"] = [opt_a, opt_b]
    state.fifty_fifty["revealed_index"] = None
    state.add_log("🎲 Se abre el 50/50...")


def action_reveal_fifty_fifty(state: GameState, data, ctx):
    if state.phase != "fifty_fifty" or not state.fifty_fifty:
        return
    idx = int(data.get("index", 0))
    state.fifty_fifty["revealed_index"] = idx
    chosen = state.fifty_fifty["options"][idx] if state.fifty_fifty.get("options") else "?"
    state.add_log(f"🎉 Resultado del 50/50: {chosen}")


def action_close_fifty_fifty(state: GameState, data, ctx):
    if state.phase != "fifty_fifty":
        return
    state.fifty_fifty = None
    state.phase = "playing"
    if not state.current_player():
        state.phase = "ended"
        state.add_log("🏆 ¡Tenemos ganador!")


def action_pot_add(state: GameState, data, ctx):
    try:
        amount = float(data.get("amount", 0))
    except (TypeError, ValueError):
        amount = 0
    state.pot += amount
    state.add_log(f"💰 Pozo +{amount} → total {state.pot}")


def action_pot_set(state: GameState, data, ctx):
    try:
        state.pot = float(data.get("amount", state.pot))
    except (TypeError, ValueError):
        pass
    if "label" in data:
        state.pot_label = data.get("label") or state.pot_label


def action_toggle_camera(state: GameState, data, ctx):
    p = state.players.get(data.get("id"))
    if not p:
        return
    p.camera_on = not p.camera_on
    state.add_log(f"📸 {p.name}: cámara {'ON' if p.camera_on else 'OFF'}.")


def action_give_orb(state: GameState, data, ctx):
    p = state.players.get(data.get("id"))
    if not p:
        return
    p.orbs += 1
    state.add_log(f"🔮 {p.name} recibe un orbe.")


def action_send_to_repechage(state: GameState, data, ctx):
    p = state.players.get(data.get("id"))
    if not p or p.alive:
        return
    p.alive = True
    p.in_repechage = True
    p.lives = 1
    if p.id not in state.turn_order:
        state.turn_order.append(p.id)
    state.add_log(f"♻️ {p.name} vuelve por la repesca (premios reducidos).")
    if state.phase == "fifty_fifty":
        state.fifty_fifty = None
        state.phase = "playing"


def action_end_game(state: GameState, data, ctx):
    stop_timer_task(state)
    state.phase = "ended"
    state.add_log("🏁 Juego terminado.")


def action_reset(state: GameState, data, ctx):
    stop_timer_task(state)
    fresh = GameState()
    state.__dict__.update(fresh.__dict__)
    state.add_log("🔄 Juego reiniciado.")


# ---- preguntas en pantalla -------------------------------------------

def action_set_question(state: GameState, data, ctx):
    text = (data.get("text") or "").strip()
    options = [o.strip() for o in (data.get("options") or []) if o and o.strip()][:4]
    if not text:
        state.current_question = None
        return
    state.current_question = {"text": text, "options": options}
    state.add_log("📺 Pregunta mostrada en pantalla." if state.show_questions_mode
                  else "📝 Pregunta guardada (modo pantalla apagado).")


def action_clear_question(state: GameState, data, ctx):
    state.current_question = None


def action_toggle_show_questions(state: GameState, data, ctx):
    state.show_questions_mode = bool(data.get("show", not state.show_questions_mode))
    state.add_log(f"📺 Modo pantalla de preguntas: {'ON' if state.show_questions_mode else 'OFF'}.")


ACTIONS = {
    "add_player": action_add_player,
    "join_player": action_join_player,
    "remove_player": action_remove_player,
    "start_game": action_start_game,
    "set_timer": action_set_timer,
    "start_timer": action_start_timer,  # async
    "stop_timer": action_stop_timer,
    "mark_result": action_mark_result,
    "pass_question": action_pass_question,
    "set_fifty_fifty_options": action_set_fifty_fifty_options,
    "reveal_fifty_fifty": action_reveal_fifty_fifty,
    "close_fifty_fifty": action_close_fifty_fifty,
    "pot_add": action_pot_add,
    "pot_set": action_pot_set,
    "toggle_camera": action_toggle_camera,
    "give_orb": action_give_orb,
    "send_to_repechage": action_send_to_repechage,
    "end_game": action_end_game,
    "reset": action_reset,
    "set_question": action_set_question,
    "clear_question": action_clear_question,
    "toggle_show_questions": action_toggle_show_questions,
}
