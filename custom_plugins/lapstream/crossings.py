"""The crossings the receivers see, taken from RotorHazard's own callback and numbered."""

import logging
import uuid
from collections import deque

logger = logging.getLogger(__name__)

# How many of the latest crossings are kept to send again: about eight minutes of eight pilots
# on ten-second laps.
KEPT = 400
# RotorHazard's number for a pass a receiver saw. The others are made on its pages or by plugins.
SEEN_BY_RECEIVER = 0


class Crossings:
    """Every crossing since the server started, numbered from 1, each handed to `on_crossing`."""

    def __init__(self, on_crossing):
        self.boot_id = uuid.uuid4().hex
        self.latest = 0
        self._on_crossing = on_crossing
        self._kept = deque(maxlen=KEPT)
        self._last_stamps = {}
        self._broken = False

    def since(self, number):
        return [crossing for crossing in self._kept if crossing["number"] > number]

    def attach(self, seats):
        """Puts this in front of each interface's pass callback, and returns None, or why it can't.

        `pass_record_callback` isn't a documented part of RHAPI. The documented lap event comes
        only while RotorHazard runs a race, after it has dropped some passes. Called again and
        again, as RotorHazard sets its own callback back when a USB receiver comes or goes.
        """
        if self._broken:
            return "unreadable-crossing"
        interfaces = {id(seat.provider): seat.provider for seat in seats if getattr(seat, "provider", None)}
        if not interfaces:
            return "no-receivers"
        for interface in interfaces.values():
            callback = getattr(interface, "pass_record_callback", None)
            if not callable(callback):
                return "no-callback"
            if getattr(callback, "lapstream", None) is not self:
                interface.pass_record_callback = self._in_front_of(callback)
        return None

    def _in_front_of(self, callback):
        def on_pass(*args, **kwargs):
            try:
                self._take(*args, **kwargs)
            except Exception:
                self._broken = True
                logger.exception("Lapstream: couldn't read a crossing from RotorHazard")
            return callback(*args, **kwargs)

        on_pass.lapstream = self
        return on_pass

    def _take(self, node, timestamp, source, **kwargs):
        if source != SEEN_BY_RECEIVER:
            return
        # Another plugin in front of this one has it called twice for one pass.
        if self._last_stamps.get(node.index) == timestamp:
            return
        self._last_stamps[node.index] = timestamp
        crossing = {
            "bootId": self.boot_id,
            "number": self.latest + 1,
            "slot": node.index,
            "us": round(timestamp * 1e6),
            "peak": kwargs.get("peak"),
            "frequencyMhz": node.frequency,
        }
        self.latest += 1
        self._kept.append(crossing)
        self._on_crossing(crossing)
