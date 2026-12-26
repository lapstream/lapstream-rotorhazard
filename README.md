# Lapstream for RotorHazard

A plugin for [RotorHazard](https://github.com/RotorHazard/RotorHazard) that lets
[Lapstream](https://github.com/lapstream) time races with a RotorHazard timer's receivers. Lapstream
runs the race: it stages the pilots, sets their channels, starts the race and counts the laps. The
timer sees the drones cross and says when.

> **Not tried on real receivers yet.** It works with the simulated receivers in RotorHazard 4.5.2
> and in its development version. Don't rely on it at an event. If you try it on a timer, please
> [open an issue](https://github.com/lapstream/lapstream-rotorhazard/issues) and say how it went.

## What you need

- A RotorHazard timer on version 4.4.0 or later.
- Lapstream, on a computer on the same network as the timer.

## Installing it

1. Copy the folder `custom_plugins/lapstream` from this repository into the `plugins` folder of your
   RotorHazard data folder.
2. Restart the RotorHazard server.

## What it does to your timer

- **Your saved setup isn't changed.** While Lapstream is connected it sets the receivers' channels
  and levels directly, not through your saved frequency sets. Restart the RotorHazard server to go
  back to yours.
- **Don't run a race in RotorHazard while Lapstream is running one.** They would share the
  receivers, and changing a channel in either changes it for both.
- **RotorHazard still gets every crossing** as it did before.
- **Anyone on the timer's network can use it.** There is no sign-in to it, so anyone who can
  open the timer's pages could also change its channels through the plugin. Keep the timer on a
  network you trust.

## If it stops working after a RotorHazard update

The plugin takes crossings from a part of RotorHazard that isn't in its documented plugin interface,
because the documented one gives laps only while RotorHazard runs a race. An update can change it.
Lapstream then says that it can't get crossings from this version, rather than missing them silently.

## Working on it

The messages between the plugin and Lapstream are in [`docs/messages.md`](docs/messages.md). Open
work on the plugin is in the app's
[TODO.md](https://github.com/lapstream/lapstream/blob/master/TODO.md), with the rest of Lapstream's.

```
python -m unittest discover tests
```

The tests need only Python. To try it on simulated receivers, run RotorHazard with `MOCK_NODES` set
in its `config.json`.

## Licence

[AGPL-3.0-or-later](LICENSE), as Lapstream is. This is a separate project, not made or endorsed by
RotorHazard, and contains none of its code.
