# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""The unprivileged side of the broker socket."""

import json
import socket
from pathlib import Path
from typing import Any

from rescuekit.core.errors import RescueError
from rescuekit.core.paths import SOCKET_FILE

_TIMEOUT = 960  # a read-only filesystem check of a large disk is slow


def send_request(request: dict[str, Any], path: Path = SOCKET_FILE) -> str:
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            connection.settimeout(_TIMEOUT)
            connection.connect(str(path))
            connection.sendall(json.dumps(request).encode() + b"\n")
            connection.shutdown(socket.SHUT_WR)
            data = b"".join(iter(lambda: connection.recv(65536), b""))
    except OSError as error:
        raise RescueError(f"Cannot reach the rescue broker: {error}") from error
    try:
        answer = json.loads(data)
    except ValueError as error:
        raise RescueError("The broker sent an incomplete answer.") from error
    if not answer.get("ok"):
        raise RescueError(str(answer.get("error", "The broker refused the request.")))
    return str(answer["output"])
