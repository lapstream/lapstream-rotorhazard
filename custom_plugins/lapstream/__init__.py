"""Lapstream's plugin for RotorHazard: hands each crossing the receivers see to Lapstream's race
control, and sets their channels and levels as it asks. No race is run on the timer.

The messages are in docs/messages.md, and everything but the RotorHazard events is in timer.py.
"""

import json
import logging
from pathlib import Path
from time import monotonic

import gevent
from eventmanager import Evt

from .timer import SIGNAL_EVERY_S, Timer

logger = logging.getLogger(__name__)


def initialize(rhapi):
    version = json.loads((Path(__file__).parent / "manifest.json").read_text(encoding="utf-8"))["version"]
    timer = Timer(rhapi, clock=monotonic, version=version)

    def signal_loop():
        while True:
            try:
                timer.tick()
            except Exception:
                logger.exception("Lapstream: couldn't send the signal")
            gevent.sleep(SIGNAL_EVERY_S)

    # RotorHazard gives its receivers their callback before this event, and not before initialize().
    rhapi.events.on(Evt.STARTUP, lambda _args: gevent.spawn(signal_loop), name="lapstream")
    rhapi.ui.socket_listen(Timer.EVENT, timer.message)
