# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""The root service agents talk to. One JSON request per connection, one JSON answer."""

import json
import os
import pwd
import socket
import struct
import sys
import threading
from collections.abc import Mapping
from typing import Any

from rescuekit.broker.readers import READ_OPERATIONS, run_reader
from rescuekit.core.errors import RefusedError, RescueError
from rescuekit.core.paths import AGENT_USER
from rescuekit.diagnostics.report import current_redactor
from rescuekit.disks.devices import lockdown_error
from rescuekit.repair.proposals import ProposalStore

MAX_REQUEST = 256 * 1024
_TIMEOUT = 10
_MAX_PARALLEL = 4
_FIRST_SYSTEMD_FD = 3


def _operations() -> str:
    lines = []
    for name, operation in READ_OPERATIONS.items():
        args = [f"<{item}>" for item in operation.required]
        args += [f"[{item}]" for item in operation.optional]
        lines.append(f"{' '.join([name, *args]):<24}{operation.help}")
    return "\n".join(lines)


def _proposal_status(store: ProposalStore, proposal_id: str) -> str:
    record = store.load(proposal_id)
    output = f"\n{record.result}" if record.result else ""
    return f"{record.status}{output}"


def handle_request(request: Any, store: ProposalStore) -> str:
    """Dispatch one request. Every unknown shape is refused."""
    if not isinstance(request, dict):
        raise RefusedError("The request must be an object.")
    action = request.get("action")
    if problem := lockdown_error():
        raise RefusedError(f"Disk protection is not active: {problem}")
    if action == "read":
        args = request.get("args", {})
        if not isinstance(args, dict) or not all(
            isinstance(key, str) and isinstance(value, str) for key, value in args.items()
        ):
            raise RefusedError("Arguments must be text.")
        text = run_reader(str(request.get("operation", "")), args)
    elif action == "operations":
        return _operations()
    elif action == "propose":
        proposal = request.get("proposal")
        if not isinstance(proposal, dict):
            raise RefusedError("The proposal must be an object.")
        created = store.submit(proposal)
        return f"Proposal {created.id} is waiting for the operator to approve it."
    elif action == "status":
        text = _proposal_status(store, str(request.get("id", "")))
    else:
        raise RefusedError("Unknown action.")
    return current_redactor().text(text)


def _peer_user(connection: socket.socket) -> int:
    raw = connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
    return int(struct.unpack("3i", raw)[1])


def allowed_users() -> set[int]:
    return {0, pwd.getpwnam(AGENT_USER).pw_uid}


def _receive(connection: socket.socket) -> Any:
    data = bytearray()
    while not data.endswith(b"\n"):
        chunk = connection.recv(65536)
        if not chunk:
            break
        data += chunk
        if len(data) > MAX_REQUEST:
            raise RefusedError("The request is too large.")
    try:
        return json.loads(data)
    except (ValueError, RecursionError) as error:
        raise RefusedError("The request is not valid JSON.") from error


def answer(connection: socket.socket, store: ProposalStore, users: set[int]) -> None:
    response: Mapping[str, Any]
    with connection:
        connection.settimeout(_TIMEOUT)
        try:
            if _peer_user(connection) not in users:
                raise RefusedError("This user may not use the broker.")
            response = {"ok": True, "output": handle_request(_receive(connection), store)}
        except RescueError as error:
            response = {"ok": False, "error": str(error)}
        except Exception as error:  # one bad request must not stop the service
            print(f"broker: {type(error).__name__}: {error}", file=sys.stderr)
            response = {"ok": False, "error": "The broker could not handle this request."}
        try:
            connection.settimeout(_TIMEOUT)
            connection.sendall(json.dumps(response).encode() + b"\n")
        except OSError as error:
            print(f"broker: client left: {error}", file=sys.stderr)


def serve() -> None:
    """Accept connections on the socket that systemd created."""
    if os.environ.get("LISTEN_FDS") != "1":
        raise RescueError("The broker is started by rescue-broker.socket.")
    store = ProposalStore()
    users = allowed_users()
    slots = threading.BoundedSemaphore(_MAX_PARALLEL)

    def work(connection: socket.socket) -> None:
        try:
            answer(connection, store, users)
        finally:
            slots.release()

    with socket.socket(fileno=_FIRST_SYSTEMD_FD) as listener:
        while True:
            slots.acquire()
            try:
                connection, _ = listener.accept()
            except OSError:
                slots.release()
                raise
            threading.Thread(target=work, args=(connection,), daemon=True).start()
