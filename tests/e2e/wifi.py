"""A synthetic Cosa in Wi-Fi setup mode.

Home Assistant sends the network name and password only as the lengths of
broadcast packets. This listener does not decode them: like the real unit it
answers after a while, and then takes the server address over HTTP.
"""

from __future__ import annotations

from contextlib import suppress
import socket
import threading

BROADCAST = ('255.255.255.255', 7001)
ANSWER_PORT = 18266


class WifiSetup:
    """``with WifiSetup(ha, 'name', 'password') as cosa:``

    ``answers=False``: no device hears the packets. ``accepts=False``: it joins
    the network but refuses the new server address.
    """

    def __init__(self, ha, ssid: str, password: str, *, answers: bool = True, accepts: bool = True) -> None:
        self.host, self.device_ip = ha.host, ha.device_ip
        self.answers, self.accepts = answers, accepts
        self.packets = 0
        self.requests: list[str] = []
        self._answer = (
            bytes([(len(ssid.encode()) + len(password.encode()) + 9) & 255])
            + bytes([2, 0, 0, 0, 0, 1])
            + socket.inet_aton(self.device_ip)
        )
        self._stop = threading.Event()
        self._listener = self._socket(socket.SOCK_DGRAM, BROADCAST)
        self._web = self._socket(socket.SOCK_STREAM, (self.device_ip, 80))
        self._web.listen()
        self._threads = [threading.Thread(target=run, daemon=True) for run in (self._listen, self._serve)]

    @staticmethod
    def _socket(kind: int, address: tuple[str, int]) -> socket.socket:
        opened = socket.socket(socket.AF_INET, kind)
        opened.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        if kind == socket.SOCK_DGRAM:
            opened.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        opened.bind(address)
        opened.settimeout(0.3)
        return opened

    def __enter__(self) -> WifiSetup:
        for thread in self._threads:
            thread.start()
        return self

    def __exit__(self, *_exception) -> None:
        self._stop.set()
        for thread in self._threads:
            thread.join(2)
        self._listener.close()
        self._web.close()

    def _listen(self) -> None:
        while not self._stop.is_set():
            with suppress(TimeoutError):
                _data, sender = self._listener.recvfrom(2000)
                if sender[0] != self.host:  # another instance on this machine
                    continue
                self.packets += 1
                if self.answers and self.packets == 300:
                    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as reply:
                        reply.bind((self.device_ip, 0))
                        reply.sendto(self._answer, (self.host, ANSWER_PORT))

    def _serve(self) -> None:
        body = b'{"ok":true}' if self.accepts else b'{"ok":false}'
        while not self._stop.is_set():
            with suppress(TimeoutError):
                connection, _sender = self._web.accept()
                with connection:
                    self.requests.append(connection.recv(4000).decode().split('\r\n')[0])
                    connection.sendall(
                        b'HTTP/1.1 200 OK\r\nContent-Length: %d\r\nConnection: close\r\n\r\n%s' % (len(body), body)
                    )
