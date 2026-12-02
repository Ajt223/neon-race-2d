"""Bucle principal: ventana, reloj, eventos, lectura de red, update y draw."""

from __future__ import annotations

import sys

import pygame

from game import Game, State, MAX_DT
from render import Renderer, W, H


def main() -> int:
    pygame.init()
    try:
        screen = pygame.display.set_mode((W, H))
        pygame.display.set_caption("Neon Race 2D (Resumido)")
        clock = pygame.time.Clock()
        game = Game()
        renderer = Renderer(screen)
        running = True

        while running:
            # dt acotado para evitar saltos bruscos si se pausa/arrastra la ventana
            dt = min(clock.tick(60) / 1000.0, MAX_DT)

            # 1) Eventos de entrada (pygame)
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                    break
                if event.type == pygame.KEYDOWN:
                    if handle_key(game, event) == "quit":
                        running = False
                        break

            if not running:
                break

            # 2) Lectura de eventos de red (cola segura) y entrega a lógica
            net_msgs = game.poll_network()
            if net_msgs:
                game.handle_network(net_msgs)

            # 3) Actualización de lógica/simulación
            game.update(dt)

            # 4) Renderizado
            renderer.draw(game)

    finally:
        try:
            game.close_net()
        except Exception:
            pass
        pygame.quit()
    return 0


def handle_key(game: Game, event: pygame.event.Event):
    k = event.key
    st = game.state

    # Menú principal
    if st == State.MENU:
        if k == pygame.K_UP:
            game.action_up()
        elif k == pygame.K_DOWN:
            game.action_down()
        elif k in (pygame.K_RETURN, pygame.K_SPACE):
            game.action_confirm()
        elif k == pygame.K_ESCAPE:
            return "quit"

    # Lobby LAN
    elif st == State.LOBBY:
        if k == pygame.K_ESCAPE:
            game.action_back()
        elif k in (pygame.K_TAB, pygame.K_UP, pygame.K_DOWN):
            game.action_up() if k == pygame.K_UP else game.action_down() if k == pygame.K_DOWN else game.lobby_toggle_field()
        elif k == pygame.K_BACKSPACE:
            game.lobby_backspace()
        elif k == pygame.K_h:
            game.lobby_host()
        elif k == pygame.K_j:
            game.lobby_join()
        elif k in (pygame.K_RETURN, pygame.K_KP_ENTER):
            # enter no dispara host/join para evitar ambigüedad; usar H/J
            pass
        else:
            ch = event.unicode
            if ch and ch.isprintable():
                game.lobby_char(ch)

    # Esperando / conectando
    elif st in (State.WAITING, State.CONNECTING):
        if k == pygame.K_ESCAPE:
            game.action_back()

    # Jugando
    elif st == State.PLAYING:
        if game.mode == 1:
            if k == pygame.K_LEFT:
                game.action_left()
            elif k == pygame.K_RIGHT:
                game.action_right()
            elif k in (pygame.K_p, pygame.K_ESCAPE):
                game.action_pause_toggle()
        else:
            if k == pygame.K_LEFT:
                game.action_left()
            elif k == pygame.K_RIGHT:
                game.action_right()
            elif k in (pygame.K_1, pygame.K_KP1):
                game.action_emoji(0)
            elif k in (pygame.K_2, pygame.K_KP2):
                game.action_emoji(1)
            elif k in (pygame.K_3, pygame.K_KP3):
                game.action_emoji(2)
            elif k in (pygame.K_4, pygame.K_KP4):
                game.action_emoji(3)
            elif k in (pygame.K_q, pygame.K_ESCAPE):
                game.action_quit_match()

    # Pausa (solo 1 jugador)
    elif st == State.PAUSED:
        if k in (pygame.K_p, pygame.K_ESCAPE):
            game.action_pause_toggle()
        elif k in (pygame.K_m, pygame.K_q):
            game.return_menu()

    # Fin de partida
    elif st == State.GAME_OVER:
        if game.mode == 1:
            if k in (pygame.K_RETURN, pygame.K_r, pygame.K_SPACE):
                game.start_single()
            elif k == pygame.K_ESCAPE:
                game.return_menu()
        else:
            if k in (pygame.K_RETURN, pygame.K_ESCAPE, pygame.K_SPACE):
                game.return_menu()

    return None


if __name__ == "__main__":
    sys.exit(main())
