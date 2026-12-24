"""Minimal competition directory shared by the dashboard and a dedicated Java lobby."""

import ipaddress
import os
import re
import time
from functools import lru_cache

from fastapi import HTTPException

SUBNET = ipaddress.ip_network("10.81.0.0/24")
NETWORK = "deepmine-arenas"
PORT = 25566


def arena_ip(value):
    ip = ipaddress.IPv4Address(value)
    if ip not in SUBNET or int(ip) & 255 not in range(2, 254):
        raise ValueError("Arena must be in the dedicated worker subnet")
    return str(ip)


def host():
    address = os.getenv("DM_LOBBY_IP")
    if not address:
        return None
    return str(ipaddress.IPv4Address(address))


def names():
    raw = os.getenv("DM_LOBBY_NAMES", "")
    if raw == "*":
        return []
    players = raw.split(",")
    if any(
        not re.fullmatch("[A-Za-z0-9_]{1,16}", p) or p.lower() in ("red", "blue") for p in players
    ):
        raise ValueError(
            "Set DM_LOBBY_NAMES to Java names or explicitly allow public access with *"
        )
    return players


def validate_viewers(viewers):
    if not host():
        raise ValueError("Lobby is not configured")
    allowed = {p.lower() for p in names()}
    if not viewers or (allowed and not set(viewers.lower().split(",")) <= allowed):
        raise ValueError("Enter spectator names from the lobby allowlist")


def directory(cups):
    """Never send agent details, operator commands, secrets or account names to the lobby."""
    items = []
    now = time.time()
    live = None
    for c in cups.values():
        if not c.get("listed") or c["phase"] not in ("Open", "Queued", "Training", "Finals"):
            continue
        title = " ".join(c["name"].split())[:48]
        item = dict(title=title, phase=c["phase"])
        items.append(item)
        route = c.get("relay")
        index = c.get("live")
        if (
            route
            and c["phase"] == "Finals"
            and (c.get("cloud") or {}).get("lobby")
            and index is not None
            and route["round"] == index
            and 0 <= now - route["seen"] < 20
            and "winner" not in c["fixtures"][index]
        ):
            live = dict(title=title, round=index + 1, address=arena_ip(route["ip"]))
    return dict(events=items[-10:], live=live)


def audience():
    project = os.getenv("DM_FIRESTORE_PROJECT")
    return f"https://{project}.web.app/deepmine-lobby"


@lru_cache(maxsize=2)
def verified(token, aud):
    from google.auth.transport.requests import Request
    from google.oauth2.id_token import verify_oauth2_token

    return verify_oauth2_token(token, Request(), audience=aud)


def authorize(header):
    expected = os.getenv("DM_LOBBY_SUB")
    if not (expected and host() and header.startswith("Bearer ")):
        raise HTTPException(403)
    try:
        claims = verified(header[7:], audience())
        if claims["sub"] == expected and claims["exp"] > time.time():
            return
    except Exception:
        pass
    raise HTTPException(403)
