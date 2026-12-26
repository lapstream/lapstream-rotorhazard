"""The plugin against a stand-in for RHAPI and its receivers: standard library only.

Run from the repository's root: python -m unittest discover tests
"""

import importlib
import sys
import types
import unittest
from pathlib import Path

# The package's __init__ needs RotorHazard's own modules, so its parts are loaded without it.
PACKAGE = Path(__file__).parent.parent / "custom_plugins" / "lapstream"
package = types.ModuleType("lapstream")
package.__path__ = [str(PACKAGE)]
sys.modules["lapstream"] = package
timer_module = importlib.import_module("lapstream.timer")


class Interface:
    """An interface with receivers, as RotorHazard's: levels it is sent are what its receivers have."""

    def __init__(self, count, tunes=True):
        self.passed_on = []
        self.tuned = []
        self.tunes = tunes
        self.nodes = [types.SimpleNamespace(index=at, provider=self, frequency=5658 + 37 * at, enter_at_level=96, exit_at_level=80,
                                            current_rssi=40 + at, node_lap_id=3, lap_timestamp=1.0, history_times=[], history_values=[]) for at in range(count)]
        self.rotorhazards_callback = lambda *args, **kwargs: self.passed_on.append(args)
        self.pass_record_callback = self.rotorhazards_callback

    def set_frequency(self, index, mhz, _band, _channel):
        self.tuned.append((index, mhz))
        self.nodes[index].frequency = mhz
        return self.tunes

    def set_enter_at_level(self, index, level):
        self.nodes[index].enter_at_level = level

    def set_exit_at_level(self, index, level):
        self.nodes[index].exit_at_level = level


class Rig:
    def __init__(self, *interfaces):
        self.now = 100.0
        self.sent = []
        self.seats = [node for interface in interfaces for node in interface.nodes]
        for seat, node in enumerate(self.seats):
            node.index = seat
        collect = lambda _event, message: self.sent.append(message)
        rhapi = types.SimpleNamespace(
            interface=types.SimpleNamespace(seats=self.seats),
            ui=types.SimpleNamespace(socket_broadcast=collect, socket_send=collect),
            server=types.SimpleNamespace(info={"release_version": "4.5.2"}),
        )
        self.timer = timer_module.Timer(rhapi, clock=lambda: self.now, version="0.1.0")

    def tick(self, seconds=0.1, answering=lambda _seat: True):
        self.now += seconds
        for node in self.seats:
            if answering(node.index):
                node.lap_timestamp = self.now
        self.timer.tick()

    def say(self, **message):
        self.timer.message(message)

    def of(self, kind):
        return [message for message in self.sent if message["type"] == kind]


class CrossingsTest(unittest.TestCase):
    def setUp(self):
        self.interface = Interface(4)
        self.rig = Rig(self.interface)
        self.rig.tick()

    def cross(self, seat, at, source=0):
        self.interface.pass_record_callback(self.rig.seats[seat], at, source, peak=150)

    def test_a_pass_is_numbered_and_still_reaches_rotorhazard(self):
        self.cross(2, 100.05)
        self.cross(0, 100.25)
        first, second = self.rig.of("crossing")
        self.assertEqual((first["number"], first["slot"], first["us"], first["peak"]), (1, 2, 100050000, 150))
        self.assertEqual(second["number"], 2)
        self.assertEqual(len(self.interface.passed_on), 2)

    def test_a_pass_made_on_rotorhazards_own_pages_is_not_a_crossing(self):
        self.cross(0, 100.05, source=1)
        self.assertEqual(self.rig.of("crossing"), [])
        self.assertEqual(len(self.interface.passed_on), 1)

    def test_it_attaches_again_after_rotorhazard_sets_its_own_callback_back(self):
        self.interface.pass_record_callback = self.interface.rotorhazards_callback
        self.rig.tick()
        self.cross(0, 100.05)
        self.assertEqual(len(self.rig.of("crossing")), 1)

    def test_behind_another_plugins_callback_each_pass_is_still_one_crossing(self):
        ours = self.interface.pass_record_callback
        self.interface.pass_record_callback = lambda *args, **kwargs: ours(*args, **kwargs)
        self.rig.tick()
        self.cross(0, 100.05)
        self.assertEqual(len(self.rig.of("crossing")), 1)

    def test_missed_crossings_are_sent_again(self):
        for at in range(3):
            self.cross(0, 100.05 + at)
        self.rig.say(type="resend", since=1)
        self.assertEqual([crossing["number"] for crossing in self.rig.of("resent")[0]["crossings"]], [2, 3])

    def test_it_says_when_this_rotorhazard_gives_no_crossings(self):
        del self.interface.pass_record_callback
        self.rig.tick()
        self.rig.say(type="hello")
        self.assertEqual(self.rig.of("hello")[0]["problem"], "no-callback")

    def test_a_pass_it_cannot_read_is_said_and_still_reaches_rotorhazard(self):
        self.interface.pass_record_callback("something else")
        self.rig.tick()
        self.rig.say(type="hello")
        self.assertEqual(self.rig.of("hello")[0]["problem"], "unreadable-crossing")
        self.assertEqual(self.interface.passed_on, [("something else",)])


class ReceiversTest(unittest.TestCase):
    def setUp(self):
        self.interface = Interface(4)
        self.rig = Rig(self.interface)
        self.rig.say(type="hello")

    def test_a_receiver_that_stops_answering_has_no_level_until_it_is_back(self):
        for _ in range(25):
            self.rig.tick(answering=lambda seat: seat != 1)
        self.assertEqual(self.rig.of("signal")[-1]["silent"], [1])
        self.assertEqual(self.rig.of("signal")[-1]["levels"], [40, None, 42, 43])
        self.rig.tick()
        self.assertEqual(self.rig.of("signal")[-1]["silent"], [])

    def test_one_not_tuned_is_not_silent(self):
        self.rig.seats[1].frequency = 0
        for _ in range(25):
            self.rig.tick(answering=lambda seat: seat != 1)
        self.assertEqual((self.rig.of("signal")[-1]["silent"], self.rig.of("signal")[-1]["levels"][1]), ([], None))

    def test_each_timed_peak_is_sent_once(self):
        seat = self.rig.seats[0]
        seat.history_times, seat.history_values = [90.0, 100.02, 100.04], [30, 99, 45]
        self.rig.tick()
        seat.history_times.append(100.15)
        seat.history_values.append(120)
        self.rig.tick()
        self.assertEqual([signal["peaks"] for signal in self.rig.of("signal")], [[[0, 100020000, 99], [0, 100040000, 45]], [[0, 100150000, 120]]])

    def test_the_signal_stops_once_nobody_has_spoken_for_a_while(self):
        self.rig.tick(20)
        self.assertEqual(self.rig.of("signal"), [])
        self.rig.say(type="clock", t=5)
        self.rig.tick()
        self.assertEqual(len(self.rig.of("signal")), 1)

    def test_a_change_is_confirmed_by_what_the_receiver_then_has(self):
        self.rig.say(type="set", id=7, slots=[{"slot": 1, "frequencyMhz": 5800, "enter": 110, "exit": 90}])
        self.assertEqual(self.rig.of("slot")[0], {"type": "slot", "slot": 1, "frequencyMhz": 5800, "enter": 110, "exit": 90})
        self.assertEqual(self.rig.of("set")[0], {"type": "set", "id": 7, "taken": True})

    def test_a_receiver_already_on_the_channel_is_not_interrupted(self):
        self.rig.tick()
        self.rig.say(type="set", id=1, slots=[{"slot": 0, "frequencyMhz": 5658}])
        self.assertEqual(self.interface.tuned, [])

    def test_a_silent_one_is_tuned_again_even_to_the_same_channel(self):
        for _ in range(25):
            self.rig.tick(answering=lambda seat: seat != 0)
        self.rig.say(type="set", id=1, slots=[{"slot": 0, "frequencyMhz": 5658}])
        self.assertEqual(self.interface.tuned, [(0, 5658)])

    def test_one_that_has_restarted_is_set_up_again_and_one_not_answering_is_left_alone(self):
        self.rig.seats[1].current_rssi = 0
        for _ in range(25):
            self.rig.tick(answering=lambda seat: seat not in (1, 2))
        self.assertEqual(self.interface.tuned, [(1, 5695)])
        self.assertEqual([seat.node_lap_id for seat in self.rig.seats], [3, -1, 3, 3])
        self.assertEqual(self.rig.of("signal")[-1]["silent"], [1, 2])

    def test_one_that_does_not_tune_says_so(self):
        self.interface.tunes = False
        self.rig.say(type="set", id=1, slots=[{"slot": 0, "frequencyMhz": 5800}])
        self.assertIsNone(self.rig.of("slot")[0]["frequencyMhz"])

    def test_a_slot_it_has_not_got_refuses_the_whole_change(self):
        self.rig.say(type="set", id=1, slots=[{"slot": 0, "enter": 120}, {"slot": 4, "enter": 120}])
        self.assertEqual(self.rig.of("set")[0]["taken"], False)
        self.assertEqual(self.rig.seats[0].enter_at_level, 96)

    def test_with_two_interfaces_each_receiver_is_set_by_its_own_number(self):
        first, second = Interface(2), Interface(2)
        rig = Rig(first, second)
        rig.say(type="set", id=1, slots=[{"slot": 3, "frequencyMhz": 5800}])
        self.assertEqual((first.tuned, second.tuned), ([], [(1, 5800)]))

    def test_a_message_it_cannot_read_is_answered(self):
        for message in (None, "hello", {"type": "nonsense"}, {"type": "set"}):
            self.rig.timer.message(message)
        self.assertEqual(len(self.rig.of("error")), 4)


if __name__ == "__main__":
    unittest.main()
