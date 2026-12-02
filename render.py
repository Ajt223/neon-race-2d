"""Renderizado: lee el estado del juego y dibuja. No modifica la lógica."""

from __future__ import annotations

import pygame

from game import (
    W, H, State, EMOJIS, MULTI_TIME,
    road_geom, PLAYER_W, PLAYER_H, OBS_W, OBS_H, ITEM_R,
)

# Colores
BG = (10, 10, 20)
ROAD = (30, 30, 45)
LANE_LINE = (70, 70, 100)
NEON1 = (0, 220, 255)
NEON2 = (255, 80, 200)
WHITE = (240, 240, 245)
GRAY = (150, 150, 170)
YELLOW = (255, 220, 80)
GREEN = (80, 255, 160)
RED = (255, 90, 90)
ORANGE = (255, 160, 60)
CYAN = (80, 230, 255)


class Renderer:
    def __init__(self, screen: pygame.Surface):
        self.screen = screen
        self.font = pygame.font.SysFont("consolas,dejavusans,arial", 24)
        self.big = pygame.font.SysFont("consolas,dejavusans,arial", 48)
        self.small = pygame.font.SysFont("consolas,dejavusans,arial", 20)
        # Fuente para emojis: intentar algunas comunes
        self.emoji_font = pygame.font.SysFont(
            "Segoe UI Emoji,Noto Color Emoji,Apple Color Emoji,Symbola,DejaVu Sans", 36
        )

    def draw(self, game):
        self.screen.fill(BG)
        if game.state in (State.PLAYING, State.PAUSED, State.GAME_OVER) and game.players:
            self._draw_world(game)
        elif game.state in (State.MENU, State.LOBBY, State.WAITING, State.CONNECTING):
            self._draw_menu_bg()

        if game.state == State.MENU:
            self._draw_menu(game)
        elif game.state == State.LOBBY:
            self._draw_lobby(game)
        elif game.state == State.WAITING:
            self._draw_waiting(game)
        elif game.state == State.CONNECTING:
            self._draw_connecting(game)
        elif game.state == State.PLAYING:
            self._draw_hud(game)
            self._draw_emojis(game)
        elif game.state == State.PAUSED:
            self._draw_hud(game)
            self._overlay()
            self._draw_center_lines(["PAUSA", "P/ESC: continuar", "Q: menú"])
        elif game.state == State.GAME_OVER:
            self._draw_hud(game)
            self._draw_emojis(game)
            self._overlay()
            self._draw_game_over(game)

        pygame.display.flip()

    # --- Mundo ---
    def _draw_menu_bg(self):
        # fondo simple con líneas
        pygame.draw.rect(self.screen, (15, 15, 28), (W // 2 - 180, 0, 360, H))

    def _draw_world(self, game):
        left, lw, centers = road_geom(game.lanes)
        rw = int(lw * game.lanes)
        # carretera
        pygame.draw.rect(self.screen, ROAD, (left, 0, rw, H))
        pygame.draw.rect(self.screen, NEON1, (left - 3, 0, 3, H))
        pygame.draw.rect(self.screen, NEON2, (left + rw, 0, 3, H))
        # líneas de carril con scroll
        offset = int(game.scroll) % 80
        for i in range(1, game.lanes):
            x = int(left + i * lw)
            for y in range(-80 + offset, H, 80):
                pygame.draw.rect(self.screen, LANE_LINE, (x - 2, y, 4, 35))
        # items
        for it in game.items:
            color = YELLOW if it.kind == "turbo" else CYAN
            pygame.draw.circle(self.screen, color, (int(it.x), int(it.y)), ITEM_R)
            label = "T" if it.kind == "turbo" else "S"
            txt = self.small.render(label, True, BG)
            self.screen.blit(txt, txt.get_rect(center=(int(it.x), int(it.y))))
        # obstáculos
        for o in game.obstacles:
            r = pygame.Rect(int(o.x - OBS_W / 2), int(o.y - OBS_H / 2), OBS_W, OBS_H)
            pygame.draw.rect(self.screen, RED, r, border_radius=6)
            pygame.draw.rect(self.screen, ORANGE, r, 2, border_radius=6)
        # jugadores
        for p in game.players:
            is_local = (p.pid == game.local_pid)
            color = NEON1 if p.pid == 1 else NEON2
            r = pygame.Rect(int(p.x - PLAYER_W / 2), int(p.y - PLAYER_H / 2), PLAYER_W, PLAYER_H)
            body = GREEN if p.shield > 0 else color
            pygame.draw.rect(self.screen, body, r, border_radius=8)
            pygame.draw.rect(self.screen, WHITE, r, 2, border_radius=8)
            if p.boost > 0:
                pygame.draw.rect(self.screen, YELLOW, (r.x, r.bottom - 6, r.w, 6), border_radius=3)
            tag = f"J{p.pid}" + (" (Tú)" if is_local and game.mode == 2 else "")
            t = self.small.render(tag, True, WHITE)
            self.screen.blit(t, (r.centerx - t.get_width() // 2, r.top - 22))

    def _draw_hud(self, game):
        if game.mode == 1:
            p = game.local_player
            score = int(p.score) if p else 0
            lines = [f"Puntos: {score}   Récord: {game.best_score}   Vel: {int(game.speed)}"]
            if p and p.boost > 0:
                lines.append(f"Turbo: {p.boost:.1f}s")
            if p and p.shield > 0:
                lines.append(f"Escudo: {p.shield:.1f}s")
            txt = self.font.render("  ".join(lines), True, WHITE)
            self.screen.blit(txt, (20, 10))
        else:
            # multijugador
            tleft = max(0, int(MULTI_TIME - game.elapsed + 0.999))
            mm, ss = divmod(tleft, 60)
            p1 = game.players[0] if len(game.players) > 0 else None
            p2 = game.players[1] if len(game.players) > 1 else None
            s1 = int(p1.score) if p1 else 0
            s2 = int(p2.score) if p2 else 0
            info = f"Tiempo: {mm:02d}:{ss:02d}   J1: {s1}   J2: {s2}   Tú: J{game.local_pid}"
            self.screen.blit(self.font.render(info, True, WHITE), (20, 10))
            lp = game.local_player
            status = []
            if lp and lp.boost > 0: status.append(f"Turbo {lp.boost:.1f}s")
            if lp and lp.shield > 0: status.append(f"Escudo {lp.shield:.1f}s")
            if lp and lp.hit_cd > 0: status.append("Golpe!")
            if status:
                self.screen.blit(self.small.render("  ".join(status), True, YELLOW), (20, 40))
            hint = "←/→ mover  1-4 emoji  Q salir"
            self.screen.blit(self.small.render(hint, True, GRAY), (20, H - 28))

    def _draw_emojis(self, game):
        if game.mode != 2:
            return
        by_id = {p.pid: p for p in game.players}
        for pid, (char, _) in game.active_emojis.items():
            p = by_id.get(pid)
            if not p:
                continue
            # dibujar emoji sobre el coche
            try:
                surf = self.emoji_font.render(char, True, WHITE)
            except Exception:
                surf = self.font.render(char, True, WHITE)
            x = int(p.x - surf.get_width() / 2)
            y = int(p.y - PLAYER_H / 2 - 60)
            # burbuja simple
            bg = surf.get_rect(topleft=(x - 4, y - 4)).inflate(8, 8)
            pygame.draw.rect(self.screen, (20, 20, 35), bg, border_radius=8)
            pygame.draw.rect(self.screen, WHITE, bg, 1, border_radius=8)
            self.screen.blit(surf, (x, y))

    # --- Pantallas ---
    def _draw_menu(self, game):
        self._draw_center_lines([
            "NEON RACE 2D",
            "",
            ("-> " if game.menu_index == 0 else "   ") + "1 Jugador",
            ("-> " if game.menu_index == 1 else "   ") + "Multijugador LAN",
            "",
            "ENTER: seleccionar  ESC: salir",
            f"Récord sesión (1J): {game.best_score}",
        ], title=True)

    def _draw_lobby(self, game):
        ip_mark = "<" if game.lobby_field == 0 else " "
        pt_mark = "<" if game.lobby_field == 1 else " "
        ip_texto = game.lobby_ip or "(IP del anfitrión)"
        lines = [
            "MULTIJUGADOR LAN",
            "",
            f"IP anfitrión: {ip_texto} {ip_mark}",
            f"Puerto:       {game.lobby_port} {pt_mark}",
            "",
            "TAB/↑↓: cambiar campo  H: host  J: unirse",
            "En el host: comparte la IP que aparece al crear.",
            "ESC: volver",
            "",
            game.net_error or "Host pulsa H. Cliente escribe la IP del host y pulsa J.",
            f"Emojis en partida: teclas 1-4 ({' '.join(EMOJIS)})",
        ]
        self._draw_center_lines(lines)

    def _draw_waiting(self, game):
        ips = game.host_ips[:3] if game.host_ips else ["(no se detectó IP de LAN)"]
        lines = ["SERVIDOR LAN (Jugador 1)", ""]
        for ip in ips:
            lines.append(f"Tu IP: {ip}")
        lines.extend([
            f"Puerto: {game.lobby_port}",
            "",
            "Pásale estos datos al Jugador 2.",
            "Firewall: permite el juego en redes privadas.",
            game.net_error or "Esperando jugador 2...",
            "ESC: volver",
        ])
        self._draw_center_lines(lines)

    def _draw_connecting(self, game):
        destino = f"{game.lobby_ip}:{game.lobby_port}"
        lines = [
            "CONECTANDO...",
            destino,
            "",
            game.net_error or "Estableciendo conexión...",
            "",
            "Si falla: verifica la IP, el puerto y el Firewall del host.",
            "ESC: volver",
        ]
        self._draw_center_lines(lines)

    def _draw_game_over(self, game):
        if game.mode == 1:
            lines = [
                "FIN DE PARTIDA",
                game.game_over_reason,
                "",
                "ENTER/R: reiniciar  ESC: menú",
            ]
        else:
            p1 = int(game.players[0].score) if len(game.players) > 0 else 0
            p2 = int(game.players[1].score) if len(game.players) > 1 else 0
            lines = [
                "FIN DE PARTIDA LAN",
                f"J1: {p1}   J2: {p2}",
                game.game_over_reason,
                "",
                "ENTER/ESC: volver al menú",
            ]
        self._draw_center_lines(lines)

    # --- Utilidades ---
    def _overlay(self):
        s = pygame.Surface((W, H), pygame.SRCALPHA)
        s.fill((0, 0, 0, 150))
        self.screen.blit(s, (0, 0))

    def _draw_center_lines(self, lines, title=False):
        y = H // 2 - len(lines) * 18
        for i, line in enumerate(lines):
            f = self.big if (title and i == 0) else self.font
            color = NEON1 if (title and i == 0) else WHITE
            txt = f.render(line, True, color)
            self.screen.blit(txt, (W // 2 - txt.get_width() // 2, y))
            y += 52 if (title and i == 0) else 34
