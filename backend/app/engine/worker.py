"""Runs the engine in a disposable process.

SymPy can loop for minutes on an awkward expression, and Python threads cannot be interrupted. A separate
process can be killed, so one bad problem never takes the API down with it.
"""

import multiprocessing as mp
import sys
from multiprocessing.connection import Connection
from typing import Any, cast

from app.engine.verify import verify

TIMEOUT_SECONDS = 45.0

if sys.platform == "win32":
    _context = mp.get_context("spawn")
else:
    _context = mp.get_context("forkserver")
    _context.set_forkserver_preload(["app.engine.verify"])


class EngineUnavailable(RuntimeError):
    """The engine crashed or ran out of time. Callers must treat the working as unverified."""


def _work(connection: Connection, payload: dict[str, Any]) -> None:
    connection.send(verify(payload))
    connection.close()


def run_engine(payload: dict[str, Any], timeout: float = TIMEOUT_SECONDS) -> dict[str, Any]:
    receiver, sender = _context.Pipe(duplex=False)
    process = _context.Process(target=_work, args=(sender, payload), daemon=True)
    process.start()
    sender.close()
    try:
        if not receiver.poll(timeout):
            raise EngineUnavailable("verification timed out")
        return cast(dict[str, Any], receiver.recv())
    except EOFError as exc:
        raise EngineUnavailable("verification process ended unexpectedly") from exc
    finally:
        receiver.close()
        if process.is_alive():
            process.terminate()
        process.join(2)
        if process.is_alive():
            process.kill()
