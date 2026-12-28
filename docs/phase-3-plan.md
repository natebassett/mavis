# Phase 3 plan: Mind

What Phase 3 builds, in what order, and the decisions behind it. The [roadmap](roadmap.md#phase-3--mavis-mind) has the goal and progress, and each issue has its own acceptance criteria. When a piece is finished, the [code guide](code-guide.md) explains how it works.

## The result

By the end of Phase 3, all of this works by typing, offline and without a language model:

```text
you:   next time I say film night, dim the lamp to 20 and turn off the kitchen light
mavis: When you say "film night", I will set the Living Room Lamp to 20% brightness and
       turn off the Kitchen Main Light. Shall I save that?
you:   yes
mavis: Saved. Say "film night" any time.

you:   remind me to take the bins out at 7pm
mavis: I will remind you today at 19:00: take the bins out.

you:   what do you know about me?
mavis: 1. I like spicy food (you told me on 3 January)
you:   forget 1
mavis: Forget "I like spicy food" for good?
```

## Main ideas

**A taught routine is a scene that you made.** Mavis already lists every step of a scene, checks each one, and runs all of them or none. Teaching saves a new scene and the phrase that starts it. There is no second way to reach a device, so there is no second set of safety rules to get wrong.

**Exact things stay exact.** A taught phrase must be the whole message. No model decides whether a routine runs.

```text
message -> yes, no, stop and other exact commands
        -> memories, reminders and routines you manage by typing
        -> built-in phrases
        -> phrases you taught
        -> language model, if there is one
```

**Mavis suggests, and you decide.** A routine, or anything Mavis noticed or worked out, is saved only after you say yes to its exact contents.

## Order of work

Each piece can be merged on its own, and switched off without breaking the ones before it. Undoing one that changed the database means adding another upgrade, never going backwards.

| Order | Piece | Needs | Priority |
| ---: | --- | --- | --- |
| 1 | Keep private data out of synced folders ([#27](https://github.com/natebassett/mavis/issues/27)) | - | Must |
| 2 | Upgrade the database without losing anything ([#28](https://github.com/natebassett/mavis/issues/28)) | 1 | Must |
| 3 | One place for whatever waits for a yes, and one gate for every save ([#29](https://github.com/natebassett/mavis/issues/29)) | - | Must |
| 4 | Understand "turn it off" straight after an action ([#30](https://github.com/natebassett/mavis/issues/30)) | 3 | Must |
| 5 | Record what chose each action: a phrase, a routine or the model ([#31](https://github.com/natebassett/mavis/issues/31)) | 2 | Must |
| 6 | Record whose each memory is and where it came from ([#32](https://github.com/natebassett/mavis/issues/32)) | 2 | Must |
| 7 | See, correct and forget memories by typing ([#33](https://github.com/natebassett/mavis/issues/33)) | 3, 6 | Must |
| 8 | Save scenes in the database ([#34](https://github.com/natebassett/mavis/issues/34)) | 2, 5 | Must |
| 9 | Teach a routine by typing ([#35](https://github.com/natebassett/mavis/issues/35)) | 3, 8 | Must |
| 10 | Remind me once ([#36](https://github.com/natebassett/mavis/issues/36)) | 2, 3 | Must |
| 11 | Suggest routines from habits ([#37](https://github.com/natebassett/mavis/issues/37)) | 5, 9 | Must |
| 12 | Turn what the model worked out into an instant phrase ([#38](https://github.com/natebassett/mavis/issues/38)) | 5, 9 | Should |
| 13 | Remind me again and again ([#39](https://github.com/natebassett/mavis/issues/39)) | 10 | Should |
| 14 | Preferences that change what Mavis does ([#40](https://github.com/natebassett/mavis/issues/40)) | 2, 3 | Should |
| 15 | Tell the model which lights are on ([#41](https://github.com/natebassett/mavis/issues/41)) | - | Should |
| 16 | Keep Mavis's manner in one file ([#42](https://github.com/natebassett/mavis/issues/42)) | - | Could |
| 17 | Search my own documents ([#43](https://github.com/natebassett/mavis/issues/43)) | 2, 3 | Could |
| 18 | Prove Phase 3 and release 0.3.0 ([#44](https://github.com/natebassett/mavis/issues/44)) | every Must | Must |

Piece 5 comes early because habits need a few weeks of records to learn from.

## Decisions

### Stored data

- **Private data moves to the computer's own data folder,** with every Mavis closed. The project can sit in a folder that OneDrive or Dropbox copies to the internet. Personal data must not leave the computer by accident, and syncing an open database can damage it. The move can be run again if it is interrupted, and never replaces a database or log that is already there.
- **The database has a version number** (SQLite's `user_version`). Each upgrade runs in one explicit transaction, after a checked backup. Without that, SQLite keeps the finished half of an upgrade that failed.
- **From 0.3.0, Mavis refuses a database newer than itself.** Version 0.2.0 has no such check, so close it before upgrading. Going back to it means restoring the backup, without anything saved since.
- **The backup is deleted after seven days, or as soon as a memory is corrected, forgotten or expires,** because it would still hold the old text.
- **Only one Mavis uses a database at a time, with one conversation.** An emergency stop in one window would not reach another.

### Asking and saving

- **One thing waits at a time, for two minutes, and it belongs to the person who was asked.** When a new question replaces an old one, Mavis shows it before it reads an answer, so a "yes" always belongs to the question last shown. Nobody else sees it, answers it or hears about it. The one exception is an action such as unlocking, which any member may approve, as today.
- **Every save, change and deletion that someone asks for goes through one gate.** At that moment, it checks who is asking, emergency stop and dry run, even if a question was asked earlier. Only Mavis's own upkeep is exempt: the record of actions, end dates, deleting the backup, marking a reminder as shown and keeping the document index the same as the files.
- **"Stop" is an emergency stop whenever Mavis started the subject itself,** such as offering a routine. It makes offers only when nothing else is waiting.
- **The record of actions never holds personal words.** It names a routine by number, not by its phrase, and never contains a memory or a reminder.

### Memories

- **Each memory records a person, a source and, if wanted, an end date.** Existing ones belong to the owner. The console treats whoever types as the owner, so other people's memories matter once Mavis can tell people apart, in Phase 4.
- **There is no confidence score.** Mavis only saves what someone typed and meant to save, so every score would be the same. The source says more.
- **Correcting a memory keeps only the date it changed,** not the old wording. An end date erases the memory when that day is over, rather than hiding it.
- **Correcting, forgetting and end dates all erase in the same way:** the old text, everything made from it, SQLite's temporary files and the upgrade backup. Tests check that the text is gone from every file Mavis keeps. If any of it fails, Mavis says so and tries again at every start until it works.
- **Mavis can only erase its own files.** An SSD may hold old data for a while, and OneDrive may keep versions it already copied. The README will say how to clear those.
- **Text from a document, the model or a habit never becomes a memory by itself.**
- **The model sees only memories saved by the person asking,** as in Phase 2. They are that person's own words. A memory gives no permission, so a "don't" still wins and unlocking still needs a typed yes.

### Following "it"

- **"It" means the one device you just changed,** for two minutes and for you only. Anything else you do next clears it, including a failure, a refusal, a scene or a new subject. Mavis then asks which device, without asking the model.

### Routines

- **A routine has a phrase of one to six words and up to five steps.** Each step is a complete command that changes one device, joined by "and" or "then". If the steps can be read in more than one way, or one is unclear, Mavis asks for the whole lesson again.
- **Not allowed:** unlocking, a time or condition, a question, or another routine. A short phrase should not hide a risky action.
- **Some phrases are refused:** anything Mavis already understands, any answer such as "sure" or "no", and anything but plain letters, digits, spaces and apostrophes.
- **If a later version learns your phrase, the built-in meaning wins,** and Mavis says so when you use it. Otherwise "goodnight" could quietly stop locking the door.
- **A routine remembers each device as it was when you said yes:** its name, type and risk. If one is missing, broken or different, nothing runs, and Mavis says why. Every device is checked before the first one changes.
- **Only the owner can teach or change routines.** Anyone who may make every change in one can use it.
- **The model cannot see, start or save a routine.** Every action says where it came from, and code refuses this combination.

### Habits

- **Off until you turn it on,** because it studies what you do. When you do, Mavis says that it will look at the last 28 days of the record. Turning it off stops it at once.
- **A habit is two to five changes, to lights or switches, made in the same order within five minutes.** It has to happen on at least 4 different days out of today and the 27 before it, and on at least 70% of the days when its first change happened. Research offers methods but no agreed limits, so these are a starting point.
- **It counts only changes you asked for in words Mavis understood exactly.** Guesses by the model, routines, refusals, locks, sensors and older records with no source do not count.
- **It shows how often, never when,** because times would show when people are home. Only the person whose habit it is can see it.
- **"No" means that suggestion stays away.** You can list and erase what was noticed or declined, and Mavis then learns only from that moment on.

### Reminders

- **A reminder only ever says something.** It never changes a device. Nobody may be home, and Mavis is not always running.
- **Asking for one is enough to save it.** Mavis repeats the exact day, time and words, and "cancel that" straight afterwards removes it. Later on, Mavis asks which one.
- **It appears within two seconds while Mavis is waiting for you to type.** If Mavis is busy, or waiting for a yes, it comes within two seconds of that ending. Otherwise your "yes" to an unlock could look like an answer to the reminder.
- **One missed while Mavis was closed appears at the next start,** marked as late. Several missed repeats become one line.
- **It is marked as shown after it is printed.** A crash could therefore show it twice, but never lose it.
- **Times follow the computer's clock.** "Every day at 8" stays at 8 when the clocks change. A time the clocks skip moves forward by the size of the gap, and a time that happens twice uses the first.

### Preferences

- **A short, fixed list,** such as what to call you and how dim you like the lights. None can change risk, approval, permissions, emergency stop or dry run.

### The language model

- **It stays optional.** No required piece of this phase uses it.
- **It is not told what is on or off.** Telling it about the lights was planned, but a [test](model-trial.md#second-trial-before-releasing-030) showed no better choices, so it was left out.

### Documents

- **Search uses SQLite's own word search.** It needs no model or download.
- **Mavis shows the passage and the file it came from,** with every line marked as a quotation. The text is not given to the model, so instructions hidden in a document reach nothing that can act.
- **Only the person who added a file can search it.** Removing the file removes its text from the index.

## Left for later

| What | Phase |
| --- | --- |
| Pop-up notifications, voice, and telling people apart | 4 |
| Exporting data, managed backups, clearing the record of actions | 5 |
| Changing devices on a timer, or when something happens | 6 |
| Plans and to-do lists | None yet; nothing needs them |

## Main risks

| Risk | How it is covered |
| --- | --- |
| An upgrade damages the only copy of your data | Checked backup, one transaction, and tests that fail halfway |
| Something forgotten is still stored | Tests search the database, its backup and the search index for the text |
| "Yes" answers the wrong question | One place holds the only thing waiting; reminders wait their turn; tests for every pair |
| A phrase or the model starts something unexpected | Whole-message match, steps read back, no unlocking, and code that refuses routines from the model |
| A reminder is lost, repeated or an hour out | Tests with a fixed clock, across restarts and both clock changes |

## Sources

- SQLite: [changing a table safely](https://sqlite.org/lang_altertable.html), [version number and secure delete](https://sqlite.org/pragma.html), [word search](https://sqlite.org/fts5.html)
- Python: [transactions in sqlite3](https://docs.python.org/3.12/library/sqlite3.html), [times that repeat or do not exist](https://peps.python.org/pep-0495/)
- Clock changes in calendars: [RFC 5545](https://datatracker.ietf.org/doc/html/rfc5545)
- Missed jobs: [APScheduler](https://apscheduler.readthedocs.io/en/3.x/userguide.html), [systemd timers](https://www.freedesktop.org/software/systemd/man/latest/systemd.timer.html)
- Mistakes people make with home rules: [Brackenbury and others, 2019](https://par.nsf.gov/biblio/10106413)
- Unsafe text reaching a model or its memory: [OWASP on prompt injection](https://genai.owasp.org/llmrisk/llm01-prompt-injection/) and [memory poisoning](https://genai.owasp.org/agentic-applications-2026/asi06-memory-context-poisoning/)
