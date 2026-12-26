# The messages

What the plugin and Lapstream's race control say to each other. This file defines them; the plugin's
side is [`timer.py`](../custom_plugins/lapstream/timer.py), and Lapstream's is its RotorHazard driver
(`server/services/rotorhazard/driver.js` in the [Lapstream](https://github.com/lapstream) app).

Every message is one Socket.IO event, `lapstream`, on RotorHazard's own port (5000), carrying an
object told apart by its `type`.

- **Slots** are numbered from 0, in RotorHazard's order of its seats.
- **`us`** is microseconds on the timer's monotonic clock, which starts anywhere and is never set
  back. `clock` relates it to Lapstream's own.
- **`bootId`** changes each time RotorHazard's server starts, and crossings are then numbered from 1
  again.
- **Levels** are the receivers' own, 0 to 255.

The messages are version 1 (`messages` in `hello`). The version goes up only for a change that an
older Lapstream would misread, so a new field doesn't raise it, and a reader ignores fields it
doesn't know.

## From Lapstream

| `type` | Fields | What it asks |
| --- | --- | --- |
| `hello` | | Who is there. Answered with `hello`. |
| `clock` | `t` | The timer's clock. Answered with `clock`, which carries `t` back as it was. |
| `set` | `id`, `slots`: `[{ slot, frequencyMhz, enter, exit }]` | Sets receivers. A field left out stays as it is. Answered with a `slot` for each, then `set`. |
| `resend` | `since` | The crossings numbered after `since`. Answered with `resent`. |

The signal is sent only while Lapstream is listening, which means any of these in the last 15
seconds. Lapstream asks for the clock every 5.

## From the plugin

Answers go to whoever asked. `crossing` and `signal` go to everyone connected.

| `type` | Fields | When |
| --- | --- | --- |
| `hello` | `messages`, `plugin` and `rotorhazard` (versions), `bootId`, `latest`, `problem`, `us`, `slots` | The answer to `hello`. `slots` has every receiver's setup, as `slot` gives it. |
| `clock` | `t`, `us`, `bootId` | The answer to `clock`. |
| `crossing` | `bootId`, `number`, `slot`, `us`, `peak`, `frequencyMhz` | A receiver saw a drone cross. Numbered from 1 with none left out, so a gap is a message lost. |
| `signal` | `bootId`, `latest`, `problem`, `us`, `levels`, `silent`, `peaks` | 10 times a second, while Lapstream is listening. |
| `slot` | `slot`, `frequencyMhz`, `enter`, `exit` | A receiver's setup as it now has it, after a `set`. `frequencyMhz` is null if it didn't tune. |
| `set` | `id`, `taken` | The answer to `set`. `taken` is false, and nothing was changed, if any slot isn't one the timer has. |
| `resent` | `bootId`, `crossings` | The answer to `resend`. The latest 400 are kept. |
| `error` | `message` | A message couldn't be taken. |

- **`latest`** is the number of the last crossing, so one lost on the way is noticed without
  waiting for the next.
- **`levels`** has every slot's level, null for a receiver not tuned to a channel or not answering.
- **`silent`** lists the slots tuned to a channel that have given no reading for 2 seconds.
- **`peaks`** has the peaks and dips the receivers timed themselves since the last `signal`, each
  `[slot, us, level]`. They are finer than the 10 readings a second in `levels`.
- **`problem`** is null while crossings are coming, or why they aren't:
  - `starting`: RotorHazard hasn't finished starting.
  - `no-receivers`: it has found no receivers.
  - `no-callback`: this version of RotorHazard has no callback the plugin can take crossings from.
  - `unreadable-crossing`: a crossing came in a form the plugin can't read.
