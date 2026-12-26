"""The receivers: their signal, whether each still answers, and their channels and levels."""

import logging

logger = logging.getLogger(__name__)

# RotorHazard reads each receiver about 10 times a second, and a busy one now and then misses.
SILENT_AFTER_S = 2.0
# How often a receiver that has restarted is set up again until it takes it.
RESTORE_EVERY_S = 2.0
# The most signal history sent at once, so a client that has just connected isn't sent a minute.
HISTORY_S = 2.0


class Receivers:
    def __init__(self):
        self._heard = {}
        self._sent_until = {}
        self._restored = {}

    def _is_silent(self, slot, seat, now):
        """Whether a tuned receiver has given no reading for SILENT_AFTER_S.

        RotorHazard leaves the last level in place when a receiver stops answering, but works
        `lap_timestamp` out afresh with every good reading. Firmware from before 2020 can leave it
        at 0, so nothing is said of a receiver whose is.
        """
        stamp = seat.lap_timestamp
        was, since = self._heard.get(slot, (None, now))
        if stamp != was or not seat.frequency or not stamp:
            self._heard[slot] = (stamp, now)
            return False
        return now - since >= SILENT_AFTER_S

    def signal(self, seats, now):
        """Every seat's level, None for one with no reading, and which have gone silent."""
        silent = [slot for slot, seat in enumerate(seats) if self._is_silent(slot, seat, now)]
        levels = [None if slot in silent or not seat.frequency else seat.current_rssi for slot, seat in enumerate(seats)]
        for slot in silent:
            self._restore(seats, slot, now)
        return {"levels": levels, "silent": silent, "peaks": self._peaks(seats, now)}

    def _restore(self, seats, slot, now):
        """Sets a silent receiver up again if it has restarted, as it times nothing until it is.

        One that has restarted answers with a level of 0, which RotorHazard keeps but doesn't count
        as a reading. One that doesn't answer keeps its last level, and is left alone: trying to
        tune it would hold up reading the others.
        """
        seat = seats[slot]
        if seat.current_rssi != 0 or now - self._restored.get(slot, float("-inf")) < RESTORE_EVERY_S:
            return
        self._restored[slot] = now
        logger.info("Lapstream: setting up receiver %s again, as it has restarted", slot + 1)
        # It counts its passes from 0 again, which RotorHazard 4.5.2 would take for another pass.
        # -1 is RotorHazard's own mark for a count it hasn't read yet.
        seat.node_lap_id = -1
        self.set(seats, slot, self.setup(seats, slot), now)

    def _peaks(self, seats, now):
        """The peaks and dips each receiver timed itself since the last call: [slot, us, level]."""
        peaks = []
        for slot, seat in enumerate(seats):
            sent_until = max(self._sent_until.get(slot, 0), now - HISTORY_S)
            new = []
            # Newest first, as RotorHazard keeps a whole race of them.
            for time, level in zip(reversed(seat.history_times), reversed(seat.history_values)):
                if time <= sent_until:
                    break
                new.append([slot, round(time * 1e6), level])
            if new:
                self._sent_until[slot] = seat.history_times[-1]
            peaks.extend(reversed(new))
        return peaks

    def set(self, seats, slot, wanted, now):
        """Sets a receiver, and returns its setup as it then has it.

        Through its interface, not RHAPI's frequency set, so the club's own setup is untouched and
        comes back when the server restarts. Also not documented, as RHAPI 1.7 has no way to set a
        level.
        """
        seat = seats[slot]
        interface = seat.provider
        # Its number on its own interface, which differs from its seat with two kinds of receiver.
        index = next(at for at, node in enumerate(interface.nodes) if node is seat)
        tuned = True
        mhz = wanted.get("frequencyMhz")
        # Tuning interrupts the receiver, so one already on the channel is left alone, unless it is
        # silent: it may have restarted, untuned.
        if mhz is not None and (mhz != seat.frequency or self._is_silent(slot, seat, now)):
            tuned = interface.set_frequency(index, mhz, None, None) is not False
        if wanted.get("enter") is not None:
            interface.set_enter_at_level(index, wanted["enter"])
        if wanted.get("exit") is not None:
            interface.set_exit_at_level(index, wanted["exit"])
        return {**self.setup(seats, slot), **({} if tuned else {"frequencyMhz": None})}

    @staticmethod
    def setup(seats, slot):
        seat = seats[slot]
        return {"slot": slot, "frequencyMhz": seat.frequency, "enter": seat.enter_at_level, "exit": seat.exit_at_level}
