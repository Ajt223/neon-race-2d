"""Lógica y simulación del juego (independiente de pygame y del renderizado).

Contiene estados, reglas, entidades, puntuación, colisiones, temporizadores
y la autoridad del modo multijugador LAN.
"""

from __future__ import annotations

import random
import time
from dataclasses import dataclass, field
from enum import Enum, auto

import net

# --- Configuración general ---
W, H = 900, 720
MAX_DT = 0.05
LANE_COUNTS = {1: 2, 2: 4}  # modo 1 jugador / multijugador
ROAD_W = {2: 460, 4: 700}
PLAYER_W, PLAYER_H = 60, 96
OBS_W, OBS_H = 56, 90
ITEM_R = 18
BASE_SPEED = 280.0
MAX_SPEED = 620.0
RAMP_TIME = 75.0
SPAWN_BASE = 0.95
SPAWN_MIN = 0.38
ITEM_INTERVAL = (4.0, 7.5)
BOOST_TIME = 4.0
SHIELD_TIME = 4.0
BOOST_SPEED_MULT = 1.35
SCORE_PER_SEC = 1000.0 / 60.0  # 1000 puntos por minuto (modo continuo)
ITEM_TURBO_POINTS = 800
ITEM_SHIELD_POINTS = 500
MULTI_TIME = 120.0
MULTI_HIT_PENALTY = 600
MULTI_HIT_COOLDOWN = 1.0
SNAPSHOT_INTERVAL = 1 / 20  # 20 Hz, suficiente y simple
EMOJI_TIME = 2.0
EMOJI_COOLDOWN = 1.5
EMOJIS = ["😄", "🔥", "😎", "💀"]


class State(Enum):
    MENU = auto()
    LOBBY = auto()
    WAITING = auto()
    CONNECTING = auto()
    PLAYING = auto()
    PAUSED = auto()
    GAME_OVER = auto()


def road_geom(lanes: int) -> tuple[int, float, list[float]]:
    rw = ROAD_W[lanes]
    left = (W - rw) // 2
    lw = rw / lanes
    centers = [left + lw * (i + 0.5) for i in range(lanes)]
    return left, lw, centers


def rects_hit(ax: float, ay: float, aw: float, ah: float, bx: float, by: float, bw: float, bh: float) -> bool:
    return ax < bx + bw and ax + aw > bx and ay < by + bh and ay + ah > by


@dataclass
class Player:
    pid: int
    lane: int
    lanes: int
    x: float = 0.0
    y: float = 0.0
    target_lane: int = 0
    score: float = 0.0
    boost: float = 0.0
    shield: float = 0.0
    hit_cd: float = 0.0

    def __post_init__(self):
        _, _, centers = road_geom(self.lanes)
        self.x = centers[self.lane]
        self.y = H - 120
        self.target_lane = self.lane

    @property
    def rect(self) -> tuple[float, float, float, float]:
        return (self.x - PLAYER_W / 2 + 6, self.y - PLAYER_H / 2 + 6, PLAYER_W - 12, PLAYER_H - 12)

    def move(self, d: int):
        self.target_lane = max(0, min(self.lanes - 1, self.target_lane + d))

    def update(self, dt: float):
        _, _, centers = road_geom(self.lanes)
        tx = centers[self.target_lane]
        self.x += (tx - self.x) * min(1.0, dt * 14)
        if abs(tx - self.x) < 1:
            self.x = tx
        self.lane = self.target_lane
        self.boost = max(0.0, self.boost - dt)
        self.shield = max(0.0, self.shield - dt)
        self.hit_cd = max(0.0, self.hit_cd - dt)


@dataclass
class Obstacle:
    lane: int
    x: float
    y: float

    @property
    def rect(self):
        return (self.x - OBS_W / 2 + 4, self.y - OBS_H / 2 + 4, OBS_W - 8, OBS_H - 8)


@dataclass
class Item:
    lane: int
    kind: str  # "turbo" | "shield"
    x: float
    y: float
    age: float = 0.0

    @property
    def rect(self):
        r = ITEM_R - 3
        return (self.x - r, self.y - r, r * 2, r * 2)


class Game:
    def __init__(self):
        self.rng = random.Random()
        self.state = State.MENU
        self.mode = 1  # 1 single, 2 multi
        self.menu_index = 0
        # single player
        self.best_score = 0
        # world
        self.lanes = 2
        self.players: list[Player] = []
        self.obstacles: list[Obstacle] = []
        self.items: list[Item] = []
        self.elapsed = 0.0
        self.speed = BASE_SPEED
        self.spawn_timer = 0.0
        self.item_timer = 0.0
        self.scroll = 0.0
        self.game_over_reason = ""
        # multiplayer / net
        self.local_pid = 1
        self.is_host = True
        self.conn: net.Server | net.Client | None = None
        self.net_error = ""
        self.lobby_ip = ""
        self.lobby_port = "5000"
        self.lobby_field = 0  # 0 ip, 1 port
        self.host_ips: list[str] = []
        self.snap_timer = 0.0
        self.last_net = 0.0
        self.multi_result = ""  # winner text
        # emojis: pid -> (char, remaining)
        self.active_emojis: dict[int, tuple[str, float]] = {}
        self.emoji_cooldowns: dict[int, float] = {}
        self.pending_notices: list[str] = []

    # ---------- Helpers ----------
    @property
    def local_player(self) -> Player | None:
        for p in self.players:
            if p.pid == self.local_pid:
                return p
        return self.players[0] if self.players else None

    @property
    def remote_player(self) -> Player | None:
        for p in self.players:
            if p.pid != self.local_pid:
                return p
        return None

    def _reset_world(self, lanes: int):
        self.lanes = lanes
        self.obstacles.clear()
        self.items.clear()
        self.elapsed = 0.0
        self.speed = BASE_SPEED
        self.spawn_timer = 0.6
        self.item_timer = self.rng.uniform(*ITEM_INTERVAL)
        self.scroll = 0.0
        self.active_emojis.clear()
        self.emoji_cooldowns.clear()
        self.pending_notices.clear()

    # ---------- Acciones de alto nivel (llamadas desde main loop/input) ----------
    def action_up(self):
        if self.state == State.MENU:
            self.menu_index = (self.menu_index - 1) % 2
        elif self.state == State.LOBBY:
            self.lobby_field = (self.lobby_field - 1) % 2

    def action_down(self):
        if self.state == State.MENU:
            self.menu_index = (self.menu_index + 1) % 2
        elif self.state == State.LOBBY:
            self.lobby_field = (self.lobby_field + 1) % 2

    def action_confirm(self):
        if self.state == State.MENU:
            if self.menu_index == 0:
                self.start_single()
            else:
                self.state = State.LOBBY
                self.net_error = ""
        elif self.state == State.GAME_OVER:
            if self.mode == 1:
                self.start_single()
            else:
                self.return_menu()

    def action_back(self):
        if self.state == State.MENU:
            return "quit"
        if self.state in (State.LOBBY, State.WAITING, State.CONNECTING):
            self.close_net()
            self.state = State.MENU
        elif self.state == State.PLAYING:
            if self.mode == 1:
                self.state = State.PAUSED
            # en multi no se pausa localmente; ESC se ignora o podría usarse para salir
        elif self.state == State.PAUSED:
            self.state = State.PLAYING
        elif self.state == State.GAME_OVER:
            self.return_menu()
        return None

    def action_quit_match(self):
        """Salida explícita al menú desde partida multijugador."""
        if self.state == State.PLAYING and self.mode == 2:
            if self.conn:
                self.conn.send({"type": "leave"})
            self.close_net()
            self.return_menu()

    def action_pause_toggle(self):
        if self.state == State.PLAYING and self.mode == 1:
            self.state = State.PAUSED
        elif self.state == State.PAUSED and self.mode == 1:
            self.state = State.PLAYING

    def action_left(self):
        if self.state == State.PLAYING:
            p = self.local_player
            if p:
                p.move(-1)
                if self.mode == 2 and not self.is_host and self.conn:
                    self.conn.send({"type": "input", "dir": -1})

    def action_right(self):
        if self.state == State.PLAYING:
            p = self.local_player
            if p:
                p.move(1)
                if self.mode == 2 and not self.is_host and self.conn:
                    self.conn.send({"type": "input", "dir": 1})

    def action_emoji(self, idx: int):
        if self.state != State.PLAYING or self.mode != 2:
            return
        if idx < 0 or idx >= len(EMOJIS):
            return
        now_cd = self.emoji_cooldowns.get(self.local_pid, 0.0)
        if now_cd > 0:
            return
        char = EMOJIS[idx]
        self.emoji_cooldowns[self.local_pid] = EMOJI_COOLDOWN
        self.active_emojis[self.local_pid] = (char, EMOJI_TIME)
        msg = {"type": "emoji", "pid": self.local_pid, "emoji": char}
        if self.is_host:
            # host ya lo aplicó; snapshot lo llevará
            pass
        elif self.conn:
            self.conn.send(msg)

    def lobby_char(self, ch: str):
        if self.state != State.LOBBY:
            return
        if self.lobby_field == 0:
            if len(self.lobby_ip) < 30 and (ch.isdigit() or ch in ".:"):
                self.lobby_ip += ch
        else:
            if len(self.lobby_port) < 5 and ch.isdigit():
                self.lobby_port += ch

    def lobby_backspace(self):
        if self.state != State.LOBBY:
            return
        if self.lobby_field == 0:
            self.lobby_ip = self.lobby_ip[:-1]
        else:
            self.lobby_port = self.lobby_port[:-1]

    def lobby_toggle_field(self):
        if self.state == State.LOBBY:
            self.lobby_field = 1 - self.lobby_field

    def lobby_host(self):
        if self.state != State.LOBBY:
            return
        try:
            port = int(self.lobby_port or "0")
        except ValueError:
            self.net_error = "Puerto inválido"
            return
        self.close_net()
        srv = net.Server()
        try:
            srv.start(port)
        except OSError as e:
            self.net_error = f"No se pudo abrir servidor: {e}"
            return
        self.conn = srv
        self.is_host = True
        self.local_pid = 1
        self.mode = 2
        self.lobby_port = str(srv.port)
        self.host_ips = net.local_ipv4_addresses()
        self.net_error = "Esperando jugador 2..."
        self.state = State.WAITING
        self.last_net = time.time()

    def lobby_join(self):
        if self.state != State.LOBBY:
            return
        try:
            port = int(self.lobby_port or "0")
        except ValueError:
            self.net_error = "Puerto inválido"
            return
        host = self.lobby_ip.strip()
        if not host:
            self.net_error = (
                "Escribe la IP local del anfitrión (ej. 192.168.1.10). "
                "No uses 127.0.0.1: esa es tu propia PC."
            )
            return
        self.close_net()
        cli = net.Client()
        cli.connect(host, port)
        self.conn = cli
        self.is_host = False
        self.local_pid = 2
        self.mode = 2
        self.net_error = f"Conectando a {host}:{port}..."
        self.state = State.CONNECTING
        self.last_net = time.time()

    # ---------- Ciclo de partida ----------
    def start_single(self):
        self.close_net()
        self.mode = 1
        self.is_host = True
        self.local_pid = 1
        self._reset_world(2)
        self.players = [Player(pid=1, lane=0, lanes=2)]
        self.state = State.PLAYING

    def start_multi_host(self):
        self.mode = 2
        self.is_host = True
        self.local_pid = 1
        self._reset_world(4)
        self.players = [Player(pid=1, lane=0, lanes=4), Player(pid=2, lane=3, lanes=4)]
        self.state = State.PLAYING
        self.snap_timer = 0.0
        self.send_snapshot()

    def start_multi_client(self):
        self.mode = 2
        self.is_host = False
        self.local_pid = 2
        self._reset_world(4)
        self.players = [Player(pid=1, lane=0, lanes=4), Player(pid=2, lane=3, lanes=4)]
        self.state = State.PLAYING

    def end_single(self):
        p = self.local_player
        score = int(p.score) if p else 0
        if score > self.best_score:
            self.best_score = score
        self.game_over_reason = f"Puntaje: {score}  Récord sesión: {self.best_score}"
        self.state = State.GAME_OVER

    def end_multi(self, reason: str = ""):
        s1 = int(self.players[0].score) if len(self.players) > 0 else 0
        s2 = int(self.players[1].score) if len(self.players) > 1 else 0
        if reason:
            self.multi_result = reason
        elif s1 > s2:
            self.multi_result = f"Gana J1 ({s1} - {s2})"
        elif s2 > s1:
            self.multi_result = f"Gana J2 ({s1} - {s2})"
        else:
            self.multi_result = f"Empate ({s1} - {s2})"
        self.game_over_reason = self.multi_result
        self.state = State.GAME_OVER

    def return_menu(self):
        self.close_net()
        self.host_ips = []
        self.mode = 1
        self.state = State.MENU

    def close_net(self):
        if self.conn:
            self.conn.close()
            self.conn = None

    # ---------- Red: lectura (llamada desde main loop) y manejo ----------
    def poll_network(self) -> list[dict]:
        if not self.conn:
            return []
        return self.conn.poll()

    def handle_network(self, messages: list[dict]):
        for msg in messages:
            self._handle_net_msg(msg)

    def _handle_net_msg(self, msg: dict):
        t = msg.get("type")
        if t == "_connected":
            self.last_net = time.time()
            if self.is_host and self.state == State.WAITING:
                self.net_error = "Jugador conectado, iniciando..."
                self.conn and self.conn.send({"type": "start"})
                self.start_multi_host()
            elif not self.is_host and self.state == State.CONNECTING:
                self.net_error = "Conectado, esperando inicio..."
        elif t == "_error":
            self.net_error = str(msg.get("message", "Error de red"))
            self.close_net()
            if self.state in (State.WAITING, State.CONNECTING):
                self.state = State.LOBBY
            elif self.state == State.PLAYING and self.mode == 2:
                self.end_multi("Desconectado")
        elif t == "_disconnected":
            self.close_net()
            if self.state in (State.WAITING, State.CONNECTING):
                self.net_error = "Conexión cerrada"
                self.state = State.LOBBY
            elif self.state == State.PLAYING and self.mode == 2:
                self.end_multi("Rival desconectado")
        elif t == "start" and not self.is_host and self.state == State.CONNECTING:
            self.start_multi_client()
        elif t == "input" and self.is_host and self.state == State.PLAYING:
            # input del cliente (pid 2)
            d = msg.get("dir", 0)
            p2 = self.remote_player if self.local_pid == 1 else self.local_player
            # en host, remote es pid 2
            for p in self.players:
                if p.pid == 2:
                    try:
                        p.move(int(d))
                    except Exception:
                        pass
                    break
        elif t == "emoji" and self.state == State.PLAYING and self.mode == 2:
            try:
                pid = int(msg.get("pid", 0))
                char = str(msg.get("emoji", ""))
            except Exception:
                return
            if char and pid in (1, 2):
                self.active_emojis[pid] = (char, EMOJI_TIME)
                # si soy host, se propagará en snapshot; si soy cliente también lo muestro
        elif t == "state" and not self.is_host and self.state in (State.PLAYING, State.GAME_OVER):
            self._apply_snapshot(msg)
        elif t == "leave":
            self.close_net()
            if self.state == State.PLAYING and self.mode == 2:
                self.end_multi("El rival salió")

    # ---------- Simulación ----------
    def update(self, dt: float):
        # temporizadores de emojis y cooldowns siempre que aplique
        if self.mode == 2:
            for pid in list(self.active_emojis.keys()):
                ch, rem = self.active_emojis[pid]
                rem -= dt
                if rem <= 0:
                    del self.active_emojis[pid]
                else:
                    self.active_emojis[pid] = (ch, rem)
            for pid in list(self.emoji_cooldowns.keys()):
                self.emoji_cooldowns[pid] = max(0.0, self.emoji_cooldowns[pid] - dt)

        if self.state != State.PLAYING:
            return

        if self.mode == 1:
            self._update_single(dt)
        elif self.is_host:
            self._update_multi_host(dt)
        else:
            # cliente: anima suavemente hacia el estado recibido del servidor
            self.scroll = (self.scroll + self.speed * dt) % 10000
            for p in self.players:
                p.update(dt)

    def _difficulty(self) -> float:
        return min(1.0, self.elapsed / RAMP_TIME)

    def _spawn_logic(self, dt: float):
        self.spawn_timer -= dt
        if self.spawn_timer <= 0:
            diff = self._difficulty()
            interval = SPAWN_BASE + (SPAWN_MIN - SPAWN_BASE) * diff
            self.spawn_timer = max(SPAWN_MIN, interval) * self.rng.uniform(0.85, 1.15)
            lane = self.rng.randrange(self.lanes)
            _, _, centers = road_geom(self.lanes)
            # evitar apilar muy cerca
            if not any(o.lane == lane and o.y < 120 for o in self.obstacles):
                self.obstacles.append(Obstacle(lane, centers[lane], -OBS_H))

        self.item_timer -= dt
        if self.item_timer <= 0:
            self.item_timer = self.rng.uniform(*ITEM_INTERVAL)
            lane = self.rng.randrange(self.lanes)
            kind = self.rng.choice(["turbo", "shield"])
            _, _, centers = road_geom(self.lanes)
            if not any(o.lane == lane and o.y < 140 for o in self.obstacles):
                self.items.append(Item(lane, kind, centers[lane], -ITEM_R * 2))

    def _update_single(self, dt: float):
        self.elapsed += dt
        diff = self._difficulty()
        p = self.players[0]
        target_speed = BASE_SPEED + (MAX_SPEED - BASE_SPEED) * diff
        if p.boost > 0:
            target_speed *= BOOST_SPEED_MULT
        self.speed = target_speed
        self.scroll = (self.scroll + self.speed * dt) % 10000
        p.update(dt)
        # 1000 puntos por minuto, repartidos de forma continua
        p.score += SCORE_PER_SEC * dt
        self._spawn_logic(dt)
        self._move_entities(dt)
        self._collect_items_single(p)
        self._collide_single(p)

    def _update_multi_host(self, dt: float):
        self.elapsed += dt
        if self.elapsed >= MULTI_TIME:
            self.elapsed = MULTI_TIME
            self.end_multi()
            self.send_snapshot()
            return
        diff = self._difficulty()
        self.speed = BASE_SPEED + (MAX_SPEED - BASE_SPEED) * diff
        self.scroll = (self.scroll + self.speed * dt) % 10000
        for p in self.players:
            p.update(dt)
            mult = BOOST_SPEED_MULT if p.boost > 0 else 1.0
            p.score += SCORE_PER_SEC * mult * dt
        self._spawn_logic(dt)
        self._move_entities(dt)
        self._collect_items_multi()
        self._collide_multi()
        self.snap_timer += dt
        if self.snap_timer >= SNAPSHOT_INTERVAL:
            self.snap_timer = 0.0
            self.send_snapshot()

    def _move_entities(self, dt: float):
        for o in self.obstacles:
            o.y += self.speed * dt
        self.obstacles = [o for o in self.obstacles if o.y < H + 120]
        for it in self.items:
            it.y += self.speed * dt * 0.95
            it.age += dt
        self.items = [it for it in self.items if it.y < H + 60]

    def _collect_items_single(self, p: Player):
        kept = []
        for it in self.items:
            if rects_hit(*p.rect, *it.rect):
                if it.kind == "turbo":
                    p.boost = BOOST_TIME
                    p.score += ITEM_TURBO_POINTS
                elif it.kind == "shield":
                    p.shield = SHIELD_TIME
                    p.score += ITEM_SHIELD_POINTS
            else:
                kept.append(it)
        self.items = kept

    def _collect_items_multi(self):
        kept = []
        for it in self.items:
            taken = False
            for p in self.players:
                if rects_hit(*p.rect, *it.rect):
                    if it.kind == "turbo":
                        p.boost = BOOST_TIME
                        p.score += ITEM_TURBO_POINTS
                    elif it.kind == "shield":
                        p.shield = SHIELD_TIME
                        p.score += ITEM_SHIELD_POINTS
                    taken = True
                    break
            if not taken:
                kept.append(it)
        self.items = kept

    def _collide_single(self, p: Player):
        if p.shield > 0:
            return
        for o in self.obstacles:
            if rects_hit(*p.rect, *o.rect):
                self.end_single()
                return

    def _collide_multi(self):
        for p in self.players:
            if p.shield > 0 or p.hit_cd > 0:
                continue
            hit_idx = None
            for i, o in enumerate(self.obstacles):
                if rects_hit(*p.rect, *o.rect):
                    p.score = max(0.0, p.score - MULTI_HIT_PENALTY)
                    p.hit_cd = MULTI_HIT_COOLDOWN
                    hit_idx = i
                    break
            if hit_idx is not None:
                # quitar obstáculo para feedback claro
                self.obstacles.pop(hit_idx)

    # ---------- Snapshots (autoridad host -> cliente) ----------
    def send_snapshot(self):
        if not self.conn or not self.is_host:
            return
        emojis = {str(pid): [ch, round(rem, 2)] for pid, (ch, rem) in self.active_emojis.items()}
        state_msg = {
            "type": "state",
            "elapsed": round(self.elapsed, 3),
            "speed": round(self.speed, 2),
            "scroll": round(self.scroll, 2),
            "players": [
                {
                    "pid": p.pid,
                    "lane": p.target_lane,
                    "x": round(p.x, 2),
                    "score": int(p.score),
                    "boost": round(p.boost, 2),
                    "shield": round(p.shield, 2),
                    "hit": round(p.hit_cd, 2),
                }
                for p in self.players
            ],
            "obstacles": [{"lane": o.lane, "y": round(o.y, 1)} for o in self.obstacles],
            "items": [{"lane": it.lane, "kind": it.kind, "y": round(it.y, 1)} for it in self.items],
            "emojis": emojis,
            "over": self.state == State.GAME_OVER,
            "result": self.multi_result,
        }
        self.conn.send(state_msg)

    def _apply_snapshot(self, msg: dict):
        try:
            self.elapsed = float(msg.get("elapsed", self.elapsed))
            self.speed = float(msg.get("speed", self.speed))
            self.scroll = float(msg.get("scroll", self.scroll))
        except Exception:
            pass
        # players
        by_id = {p.pid: p for p in self.players}
        for pd in msg.get("players", []):
            p = by_id.get(pd.get("pid"))
            if not p:
                continue
            p.target_lane = int(pd.get("lane", p.target_lane))
            p.lane = p.target_lane
            p.x = float(pd.get("x", p.x))
            p.score = float(pd.get("score", p.score))
            p.boost = float(pd.get("boost", p.boost))
            p.shield = float(pd.get("shield", p.shield))
            p.hit_cd = float(pd.get("hit", p.hit_cd))
        # obstacles/items
        _, _, centers = road_geom(self.lanes)
        self.obstacles = []
        for od in msg.get("obstacles", []):
            lane = int(od.get("lane", 0))
            lane = max(0, min(self.lanes - 1, lane))
            self.obstacles.append(Obstacle(lane, centers[lane], float(od.get("y", 0))))
        self.items = []
        for it in msg.get("items", []):
            lane = int(it.get("lane", 0))
            lane = max(0, min(self.lanes - 1, lane))
            kind = it.get("kind", "turbo")
            self.items.append(Item(lane, kind, centers[lane], float(it.get("y", 0))))
        # emojis
        emos = {}
        raw_emojis = msg.get("emojis", {})
        if isinstance(raw_emojis, dict):
            for k, v in raw_emojis.items():
                try:
                    pid = int(k)
                    if isinstance(v, list) and len(v) == 2:
                        emos[pid] = (str(v[0]), float(v[1]))
                except Exception:
                    pass
        self.active_emojis = emos
        if msg.get("over"):
            self.multi_result = str(msg.get("result", ""))
            self.game_over_reason = self.multi_result
            self.state = State.GAME_OVER
