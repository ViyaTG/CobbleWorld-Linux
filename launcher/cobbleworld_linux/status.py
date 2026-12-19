"""Minecraft Server List Ping (SLP) status checker for cobbleworld.net."""

from __future__ import annotations

import json
import socket
import struct
import time
from dataclasses import dataclass

from .constants import DEFAULT_SERVER, DEFAULT_SERVER_PORT


@dataclass(frozen=True)
class ServerStatus:
    online: bool
    host: str
    port: int
    players_online: int = 0
    players_max: int = 0
    version: str = ""
    latency_ms: int = 0
    error: str = ""


def _pack_varint(value: int) -> bytes:
    out = bytearray()
    v = value & 0xFFFFFFFF
    while True:
        byte = v & 0x7F
        v >>= 7
        if v:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            break
    return bytes(out)


def _read_varint(sock: socket.socket) -> int:
    result = 0
    shift = 0
    for _ in range(5):
        b = sock.recv(1)
        if not b:
            raise EOFError("Conexión cerrada leyendo VarInt")
        val = b[0]
        result |= (val & 0x7F) << shift
        if not (val & 0x80):
            return result
        shift += 7
    raise ValueError("VarInt demasiado largo")


def _recv_exact(sock: socket.socket, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise EOFError("Respuesta de estado truncada")
        buf.extend(chunk)
    return bytes(buf)


def ping_minecraft_server(
    host: str = DEFAULT_SERVER,
    port: int = DEFAULT_SERVER_PORT,
    timeout: float = 5.0,
) -> ServerStatus:
    """Query Minecraft server player count and latency via SLP protocol."""
    start = time.monotonic()
    try:
        with socket.create_connection((host, port), timeout=timeout) as sock:
            sock.settimeout(timeout)
            host_bytes = host.encode("utf-8")
            # Handshake packet: packet_id=0x00, protocol=767 (1.21.1), host, port, next_state=1
            handshake = (
                b"\x00"
                + _pack_varint(767)
                + _pack_varint(len(host_bytes))
                + host_bytes
                + struct.pack(">H", port)
                + _pack_varint(1)
            )
            sock.sendall(_pack_varint(len(handshake)) + handshake)
            # Status Request packet: length=1, packet_id=0x00
            sock.sendall(b"\x01\x00")

            _pkt_len = _read_varint(sock)
            pkt_id = _read_varint(sock)
            if pkt_id != 0x00:
                return ServerStatus(online=False, host=host, port=port, error=f"Packet ID inesperado: {pkt_id}")
            str_len = _read_varint(sock)
            if str_len <= 0 or str_len > 1024 * 1024:
                return ServerStatus(online=False, host=host, port=port, error="Longitud de respuesta inválida")
            payload = _recv_exact(sock, str_len).decode("utf-8", errors="replace")
            elapsed_ms = int((time.monotonic() - start) * 1000)

            data = json.loads(payload)
            players = data.get("players") or {}
            version = (data.get("version") or {}).get("name", "")
            return ServerStatus(
                online=True,
                host=host,
                port=port,
                players_online=int(players.get("online", 0)),
                players_max=int(players.get("max", 0)),
                version=str(version),
                latency_ms=elapsed_ms,
            )
    except Exception as exc:
        return ServerStatus(online=False, host=host, port=port, error=str(exc))
