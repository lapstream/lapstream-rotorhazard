"""What the plugin says to Lapstream and takes from it (docs/messages.md)."""

import logging

from .crossings import Crossings
from .receivers import Receivers

logger = logging.getLogger(__name__)

# The messages' version. Lapstream refuses one it doesn't know, so raise it only for a change an
# older Lapstream would misread, not for a field added.
MESSAGES_VERSION = 1
SIGNAL_EVERY_S = 0.1
# The signal goes to every page open on the timer, so it stops once no Lapstream has spoken for
# this long. Lapstream asks for the clock every 5 seconds.
LISTENING_S = 15.0


class Timer:
    EVENT = "lapstream"

    def __init__(self, rhapi, clock, version):
        self._rhapi = rhapi
        self._clock = clock
        self._version = version
        self._crossings = Crossings(lambda crossing: self._broadcast("crossing", crossing))
        self._receivers = Receivers()
        self._last_heard = None
        self._problem = "starting"

    @property
    def _seats(self):
        return self._rhapi.interface.seats

    def _us(self):
        return round(self._clock() * 1e6)

    def _broadcast(self, kind, fields):
        self._rhapi.ui.socket_broadcast(self.EVENT, {"type": kind, **fields})

    def _answer(self, kind, fields):
        self._rhapi.ui.socket_send(self.EVENT, {"type": kind, **fields})

    def _state(self):
        return {"bootId": self._crossings.boot_id, "latest": self._crossings.latest, "problem": self._problem}

    def tick(self):
        """Every SIGNAL_EVERY_S: keeps the crossings coming, and sends the signal."""
        now = self._clock()
        seats = self._seats
        self._problem = self._crossings.attach(seats)
        signal = self._receivers.signal(seats, now)
        if self._last_heard is not None and now - self._last_heard <= LISTENING_S:
            self._broadcast("signal", {**self._state(), "us": round(now * 1e6), **signal})

    def message(self, data=None):
        """A message from Lapstream. One it can't read is answered with an error, never raised."""
        try:
            handler = {"hello": self._hello, "clock": self._clock_read, "set": self._set, "resend": self._resend}[data["type"]]
            self._last_heard = self._clock()
            handler(data)
        except Exception as error:
            logger.warning("Lapstream: couldn't take the message %s", data, exc_info=True)
            self._answer("error", {"message": repr(error)})

    def _hello(self, _data):
        seats = self._seats
        info = self._rhapi.server.info or {}
        self._answer("hello", {
            "messages": MESSAGES_VERSION,
            "plugin": self._version,
            "rotorhazard": info.get("release_version"),
            **self._state(),
            "us": self._us(),
            "slots": [self._receivers.setup(seats, slot) for slot in range(len(seats))],
        })

    def _clock_read(self, data):
        self._answer("clock", {"t": data["t"], "us": self._us(), "bootId": self._crossings.boot_id})

    def _set(self, data):
        seats = self._seats
        # All or nothing: a slot the timer hasn't got refuses the rest, as Lapstream then sends each apart.
        if not all(0 <= wanted["slot"] < len(seats) for wanted in data["slots"]):
            return self._answer("set", {"id": data["id"], "taken": False})
        for wanted in data["slots"]:
            self._answer("slot", self._receivers.set(seats, wanted["slot"], wanted, self._clock()))
        return self._answer("set", {"id": data["id"], "taken": True})

    def _resend(self, data):
        self._answer("resent", {"bootId": self._crossings.boot_id, "crossings": self._crossings.since(data["since"])})
