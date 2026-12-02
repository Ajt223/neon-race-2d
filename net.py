"""Capa de red TCP independiente de pygame y de la lógica del juego.

Protocolo: mensajes JSON UTF-8, uno por línea (delimitados por '\n').
Los hilos de lectura son daemon y depositan eventos en una cola segura.
"""

from __future__ import annotations

import json
import queue
import socket
import threading
from typing import Any

Message = dict[str, Any]


def local_ipv4_addresses() -> list[str]:
    """Devuelve las IPv4 locales no loopback, con la principal primero.

    Se usa para mostrarle al anfitrión qué IP debe compartir con el otro PC.
    """
    encontradas: list[str] = []

    def agregar(ip: str) -> None:
        if ip and not ip.startswith("127.") and ip != "0.0.0.0" and ip not in encontradas:
            encontradas.append(ip)

    # La ruta por defecto suele dar la IP de la interfaz activa (WiFi/Ethernet).
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("8.8.8.8", 80))
            agregar(s.getsockname()[0])
        finally:
            s.close()
    except OSError:
        pass

    # Respaldo: todas las IPv4 asociadas al nombre del equipo.
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            agregar(info[4][0])
    except OSError:
        pass

    return encontradas


def _encode(msg: Message) -> bytes:
    return (json.dumps(msg, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")


def _decode(line: bytes) -> Message | None:
    try:
        data = json.loads(line.decode("utf-8"))
        return data if isinstance(data, dict) else None
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None


class Peer:
    """Socket conectado con lectura en hilo daemon y cola de mensajes."""

    def __init__(self, sock: socket.socket, inbox: queue.SimpleQueue[Message]):
        self.sock = sock
        self.inbox = inbox
        self._lock = threading.Lock()
        self._closed = threading.Event()
        try:
            self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError:
            pass
        self.sock.settimeout(0.5)
        threading.Thread(target=self._read_loop, daemon=True).start()

    @property
    def alive(self) -> bool:
        return not self._closed.is_set()

    def send(self, msg: Message) -> bool:
        if self._closed.is_set():
            return False
        try:
            data = _encode(msg)
            with self._lock:
                self.sock.sendall(data)
            return True
        except OSError:
            self.close(notify=True)
            return False

    def _read_loop(self) -> None:
        buf = b""
        while not self._closed.is_set():
            try:
                chunk = self.sock.recv(4096)
            except socket.timeout:
                continue
            except OSError:
                break
            if not chunk:
                break
            buf += chunk
            if len(buf) > 256 * 1024:
                break
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                if not line.strip():
                    continue
                msg = _decode(line)
                if msg is not None:
                    self.inbox.put(msg)
        self.close(notify=True)

    def close(self, notify: bool = False) -> None:
        if self._closed.is_set():
            return
        self._closed.set()
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            self.sock.close()
        except OSError:
            pass
        if notify:
            self.inbox.put({"type": "_disconnected"})


class Server:
    """Servidor TCP para una partida (1 cliente)."""

    def __init__(self):
        self.inbox: queue.SimpleQueue[Message] = queue.SimpleQueue()
        self._listener: socket.socket | None = None
        self.peer: Peer | None = None
        self._closed = threading.Event()
        self.port = 0

    def start(self, port: int = 0) -> None:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("0.0.0.0", port))
        s.listen(1)
        s.settimeout(0.5)
        self.port = int(s.getsockname()[1])
        self._listener = s
        threading.Thread(target=self._accept_loop, daemon=True).start()

    def _accept_loop(self) -> None:
        while not self._closed.is_set():
            try:
                conn, _ = self._listener.accept()  # type: ignore[union-attr]
            except socket.timeout:
                continue
            except OSError:
                break
            try:
                self._listener.close()  # type: ignore[union-attr]
            except OSError:
                pass
            self._listener = None
            if self._closed.is_set():
                conn.close()
                return
            self.peer = Peer(conn, self.inbox)
            self.inbox.put({"type": "_connected"})
            return

    def poll(self) -> list[Message]:
        msgs: list[Message] = []
        while True:
            try:
                msgs.append(self.inbox.get_nowait())
            except queue.Empty:
                return msgs

    def send(self, msg: Message) -> bool:
        return self.peer is not None and self.peer.send(msg)

    @property
    def connected(self) -> bool:
        return self.peer is not None and self.peer.alive

    def close(self) -> None:
        self._closed.set()
        if self._listener:
            try:
                self._listener.close()
            except OSError:
                pass
            self._listener = None
        if self.peer:
            self.peer.close()
            self.peer = None


class Client:
    """Cliente TCP que se conecta al anfitrión."""

    def __init__(self):
        self.inbox: queue.SimpleQueue[Message] = queue.SimpleQueue()
        self.peer: Peer | None = None
        self._closed = threading.Event()

    def connect(self, host: str, port: int, timeout: float = 6.0) -> None:
        def _run():
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                s.settimeout(timeout)
                s.connect((host, port))
            except OSError as e:
                s.close()
                if self._closed.is_set():
                    return
                codigo = getattr(e, "winerror", None) or getattr(e, "errno", None)
                if isinstance(e, socket.gaierror) or codigo in (11001, -2):
                    mensaje = (
                        f"Dirección inválida: {host}. "
                        "Escribe la IP local del anfitrión (ej. 192.168.1.10)."
                    )
                elif isinstance(e, (socket.timeout, TimeoutError)) or codigo in (10060, 110):
                    mensaje = (
                        f"Tiempo de espera agotado al conectar a {host}:{port}. "
                        "Verifica que el host siga esperando, que ambos estén en la misma "
                        "red y que el Firewall permita el juego."
                    )
                elif isinstance(e, ConnectionRefusedError) or codigo in (10061, 111):
                    mensaje = (
                        f"Conexión rechazada en {host}:{port}. "
                        "El host no está escuchando en esa IP/puerto, la IP es incorrecta "
                        "o el Firewall de Windows está bloqueando la conexión."
                    )
                else:
                    mensaje = f"No se pudo conectar a {host}:{port}: {e}"
                self.inbox.put({"type": "_error", "message": mensaje})
                return
            if self._closed.is_set():
                s.close()
                return
            self.peer = Peer(s, self.inbox)
            self.inbox.put({"type": "_connected"})

        threading.Thread(target=_run, daemon=True).start()

    def poll(self) -> list[Message]:
        msgs: list[Message] = []
        while True:
            try:
                msgs.append(self.inbox.get_nowait())
            except queue.Empty:
                return msgs

    def send(self, msg: Message) -> bool:
        return self.peer is not None and self.peer.send(msg)

    @property
    def connected(self) -> bool:
        return self.peer is not None and self.peer.alive

    def close(self) -> None:
        self._closed.set()
        if self.peer:
            self.peer.close()
            self.peer = None
