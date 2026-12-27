# Code guide

How the Mavis code is laid out, what each part does, and why it is built that way. Comments in the code stay short because the detail is here.

- [1. Overview](#1-overview)
- [2. Starting up and talking](#2-starting-up-and-talking)
- [3. Memory](#3-memory)
- [4. Reminders and time](#4-reminders-and-time)
- [5. Shared validation](#5-shared-validation)
- [6. Capabilities](#6-capabilities)
- [7. Digital home](#7-digital-home)
- [8. Taking action safely](#8-taking-action-safely)
- [9. Understanding messages](#9-understanding-messages)
- [10. Tests](#10-tests)
- [11. Common changes](#11-common-changes)

## 1. Overview

| Path in `src/mavis/` | What it does | Depends on |
| --- | --- | --- |
| `__main__.py` | Starts Mavis | config, logs, console, app |
| `app.py` | Puts Mavis together from its parts | everything below |
| `config.py` | Reads settings and finds the private data folder | errors |
| `logs.py` | Sets up the log file | config |
| `console.py` | Typed conversation loop | |
| `conversation/` | Decides who answers each message, and holds what is waiting | intent, language, actions, memory, diagnostics |
| `diagnostics.py` | Checks that every part is working | everything it checks |
| `intent.py` | Recognises the kind of request | |
| `manner.py` | Reads Mavis's own words from `manner.toml` | errors |
| `clock.py` | Supplies the time and new IDs | |
| `when.py` | Reads times and dates in plain English, and describes them | |
| `upkeep.py` | Erases what has reached its end date, once a day | |
| `errors.py` | The error that stops Mavis from starting | |
| `validation.py` | Checks shared by the packages below | |
| `database/` | Opens the SQLite file, lets one Mavis use it, and moves old data | config, errors |
| `reminders/` | Saves reminders | database, when |
| `routines/` | Saves taught routines, turns them back into scenes, and finds habits | database, home, actions (the record), when |
| `documents/` | Reads and searches the text files that a person chose | database |
| `memory/` | Saves and searches memories and preferences | database, capabilities (who is asking), when |
| `capabilities/` | The interface for anything Mavis can operate | validation, clock |
| `home/` | The simulated house | validation, capabilities |
| `actions/` | Judges, approves and runs every action | capabilities, home, clock, database |
| `language/` | The language model contract, and what meets it | validation, home |

Each package's `__init__.py` lists its public names, so other code imports from `mavis.home` rather than from a file inside it.

Dependencies point one way, so each part can be read and tested on its own. `capabilities` knows nothing about homes or memories.

**From a message to a result.** Whatever proposes an action, including a language model, never runs it.

```text
message -> orchestrator -> language provider -> proposed action
                                                      |
  reply <- audit trail <- capability <- approval <- safety policy <- preview
```

[Conversations Mavis must get right](scenarios.md) shows this working, and every conversation there is a test.

## 2. Starting up and talking

### `__main__.py`

`main()` loads the settings, takes the database for itself, sets up logging and starts the console. `mavis` and `python -m mavis` both call it. Whoever can type at the computer is treated as the owner.

`--move-data` moves the files of version 0.2.0 instead of starting a conversation.

A `StartupError` ends Mavis with a sentence that says what to do, not a list of code lines. Raise it for anything the user can put right.

### `app.py`

`create_orchestrator(settings)` builds every part and connects them. It is the only place that knows about all of them, so swapping one, such as the language provider, means changing one line here.

### `config.py`

`load_settings()` returns a `Settings` object that is already checked, so the rest of the code never reads environment variables.

- **Order:** real environment variables, then `.env`, then the default. A blank value counts as not set.
- **Private data:** the database and log go in `private_folder()`, the computer's own data folder. A project can sit in a folder that OneDrive copies to the internet, so the default is never inside it.
- **Paths:** a relative `DATABASE_PATH` starts from the folder containing `.env`, so Mavis uses the same database whichever folder it is started from. Without a `.env`, it starts from the current folder.
- **Mistakes stop startup:** an unknown `LOG_LEVEL`, or a `LANGUAGE_MODEL` that would run on someone else's servers, raises an error instead of being ignored.

### `logs.py`

`configure_logging()` is called once. Each module then uses `logging.getLogger(__name__)`.

- **One file, `logs/mavis.log`.** At 1 MB it is rolled over, and three old files are kept.
- **Nothing is logged to the screen,** so log lines do not interrupt the conversation.
- **Never log what the user typed.** Messages may be private, and logs are often shared when asking for help.

### `console.py`

`run_console(respond, announcer)` reads a line, passes it to `respond` and prints the reply. Taking a function rather than an orchestrator means a test can pass its own.

`Announcer` prints what becomes due, such as a reminder. `input()` blocks until someone presses Enter, so a second thread calls `Announcer.step()` every second.

- **Nothing can appear between a message and its reply.** One lock is held from the moment a message arrives until the next prompt is printed. If a reply is on its way, the announcer tries again a second later.
- **A line is confirmed only after it was printed.** Mavis retries a failed confirmation without reprinting the line during the same run. A crash can still show it twice.
- **What was half typed is kept,** because the terminal holds it until Enter is pressed.

- **It stops on** `exit`, `quit`, `shutdown`, Ctrl+C, or the end of the input (Ctrl+Z, or a piped file finishing).
- **An error does not end the session.** The user sees a short apology. The log gets the error type and where it happened, but not the error message, which could repeat what the user typed.

### `conversation/`

| File | What it does |
| --- | --- |
| `orchestrator.py` | Decides which part of Mavis answers each message |
| `waiting.py` | `WaitingPlace` holds the one question that is waiting for an answer |
| `saving.py` | `SaveGate` checks every save, change and deletion that someone asks for |
| `topic.py` | What every subject has in common: its own exact commands, and messages that it recognises |
| `just_now.py` | `JustNow` holds what each person just did, for exactly one more message of theirs |
| `memories.py`, `reminders.py`, `preferences.py`, `routines.py`, `habits.py`, `documents.py`, `records.py` | One subject each |
| `lessons.py` | Reads what someone teaches as one phrase and its steps |
| `home.py` | Asks the language provider what a message means, and passes on what it proposes |

`Orchestrator.process(text, requester)` turns one message from one person into one reply. It tries these in order:

1. **Exact commands:** yes, no, stop, emergency stop, resume, dry run, and those of each topic, such as `why`. These are matched word for word, so a language model never decides what counts as a "yes" or a "stop". A question such as "yes?" never approves anything or ends a limit, and "forget my name?" erases nothing.
2. **Topics,** such as memories. "Remember when we met?" is a question, so it is looked up instead of saved.
3. **An answer in words** to the question that is waiting, such as "the kitchen one".
4. **The home,** through the language provider, which returns a reply, a question or a proposed action. Proposals go to `ActionService`, the only thing that can make them happen.
5. **Built-in replies** for greetings, goodbyes, help and status, if nobody else has an answer.

To add a subject, write a `Topic` and pass it to the orchestrator in `app.py`. Give it `about`, the words that show a message is about it, so that nobody can teach a routine whose phrase it would take. Exact commands that erase something belong in `erasers`, where a question mark stops them. A topic can also add a line before any reply with `notice`, or a question after it with `offer`.

**Only one thing waits for an answer at a time,** for two minutes. A `Question` says who was asked, what "yes" and "no" do, and what happens if the conversation moves on instead. Asking a new one drops the old one and says so, and the new one is always shown. Otherwise a "yes" could unlock the door by accident. After any other message, Mavis asks again, so a "yes" always answers the last thing asked. A "yes" from someone who has not been shown the question yet only shows it to them. Only the person who was asked can see or answer it, except that anyone who lives here may approve an action.

**Every save goes through one gate.** `SaveGate.save()` checks who is asking, emergency stop and dry run at that moment, even if the question was asked earlier. A topic that asks before it saves calls `refusal()` first, so it never asks in vain.

**A question keeps its context.** The messages that led to it are passed back to the provider as `Prompt.earlier`, so "the kitchen one" completes "turn on the light".

**"It" means the one device you just changed.** It lasts for your very next message, within two minutes. A failure, a refusal, a scene or any other message clears it, and Mavis then asks which device you mean. This is an exact rule, so the language model never guesses what "it" is.

### `diagnostics.py`

`Diagnostics.report()` answers `status`. It checks the database, the log file and each capability, warns if private files are in a synced folder or an old backup is still there, names the language provider, and says whether changes are allowed and how many actions are waiting. Someone Mavis cannot identify only hears that it is running.

A new part that can fail should add a `Check` here.

### `intent.py`

`route(text)` returns an `IntentType`.

- **Keywords match whole words,** so "which" does not match "hi".
- **Order matters.** "Do you remember" is a question, so recall is checked before remember. Greetings come last, so "hi, what can you do" is a request for help.
- **Negated instructions do not match.** "Don't remember this" gives `UNKNOWN`.
- **Limits:** this is keyword matching, not understanding. Varied phrasing is left to the language model.

## 3. Memory

```python
from mavis.database import Database
from mavis.memory import MemoryStore, PreferenceStore

database = Database(settings.database_path)
memories = MemoryStore(database)
memories.add("mavis-owner", "Likes spicy food", memory_type="preference", importance=3)
memories.all("mavis-owner")
```

### `database/`

This sits outside `memory/` because the record of actions uses the same file.

| File | What it does |
| --- | --- |
| `connection.py` | `Database` opens the file, creating or upgrading it first. `connect()` saves every change in the block together, or none of them if it fails, and always closes the connection |
| `schema.py` | The tables, as a list of upgrades from one version to the next |
| `upgrades.py` | Runs the upgrades a database still needs |
| `backup.py` | The copy made before an upgrade |
| `lock.py` | `only_user_of(path)` holds the database for one Mavis. It locks an empty file beside it, and the operating system releases the lock even after a crash |
| `moving.py` | `move_private_data()` is behind `--move-data` |
| `synced.py` | `syncing_service(path)` names the service that probably copies a folder to the internet |

**Upgrades are all or nothing.** SQLite keeps a version number in the file (`PRAGMA user_version`). If it is behind, Mavis makes a backup, checks it, then runs every missing upgrade and changes the number in one transaction. A failure at any point leaves the old version working. The number is part of that transaction, so it is always true.

- Python's `sqlite3` normally starts transactions by itself, but only before some statements, so half of a failed upgrade would be kept. `autocommit=True` turns that off, and the code says `BEGIN` and `COMMIT` itself.
- A database made by a newer Mavis is refused before anything is written.
- The backup holds old private data, so it is deleted after seven days. `status` says if that fails.

**Erased text leaves every file.** Deleting a row normally leaves its text in the unused parts of the file, and in the backup. Whatever someone forgets, corrects, resets, cancels or removes, and whatever reaches its end date, therefore goes through `erasing()` in place of `connect()`:

1. The change and a note that traces are left are saved in one transaction.
2. The backup is deleted, and `VACUUM` writes the file again without its unused parts. Its working copy stays in memory, not on the disk.
3. The note is removed. If anything failed, the note stays and `status` says so. At every start Mavis retries and warns if traces remain.

**Moving is safe to interrupt.** The copy gets a temporary name, is compared with the original, and only then gets its real name. The original is deleted last. If both files exist and are the same, only the last step is left to do. If they differ, Mavis changes nothing and asks you to choose.

**Mavis will not start without your data by mistake.** While an old database is still in the project, starting stops and says how to move it.

### `memories.py`

| Method | What it does |
| --- | --- |
| `add` | Saves a memory and returns its ID |
| `all` | Lists one person's memories |
| `search_meaning` | Returns one person's closest memories in meaning, with scores |
| `replace` | Writes new text over a memory, and erases the old text |
| `erase` | Erases a memory |
| `erase_ended` | Erases every memory whose last day is over |

Lists are ordered by importance, then newest first.

**Each memory says whose it is,** how Mavis was told and, if wanted, its last day. Every read names a person and leaves out what has ended, in one place (`THEIRS`), so a new method cannot forget to.

**`replace` and `erase` need the memory as it was read,** and do nothing if it has changed since. A "yes" therefore only ever changes what the person was looking at. Older versions could save the same thing twice, so any copies go too.

**An end date** is found in words such as "until Friday" or "just for a week" at the end of what was typed. The memory lasts to the end of that day, then `DailyUpkeep` in `upkeep.py` erases it, at the next start or the first message of a new day.

**How search by meaning works.** A model turns each text into a list of numbers, called an embedding, so that similar meanings give similar numbers. `cosine_similarity` compares two of them.

- **Embeddings are made when first needed.** `add` and `update` never use the model, so they are quick and always work offline. `search_meaning` fills in any that are missing.
- **The database is not locked while the model runs.** If a memory is edited in the meantime, its outdated embedding is not saved.
- **Every memory is compared on each search.** That is simple, and takes about a second for 5,000 memories. Far more would need a vector index.
- **Changing the model** means clearing the `embedding` column, because numbers from different models cannot be compared.

### `access.py`

`MemoryGate` is how everything else reaches memories. It checks two things each time:

- **What is asking.** A `MemoryGrant` lists the types of memory that part of Mavis may read and change. The default is none, so personal data reaches an action only on purpose. A capability that needs memories is given a gate, never the store.
- **Who is asking.** People who live here each have their own memories, and reach only those. Guests and strangers have none.

**A question never changes anything by itself.** `MemoryTalk` numbers the memories it shows, and keeps that list for each person, so "forget 2" means the one they were looking at. It asks first, checks emergency stop, dry run and the person again when the "yes" arrives, and then `correct` or `forget` compares the memory with what was shown.

`recall(topic, requester)` returns the memories sharing most words with the topic. If there are none, it tries search by meaning, when the model is installed. The first such search takes several seconds while the model loads. `remember` skips something it already knows, unless its last day is new.

### `preferences.py`

`PreferenceStore` keeps each person's choices. `Preference` is the whole list: the name Mavis uses for them, and how far "dim the lamp" goes when they do not say. An unknown one is refused in code, so no setting can ever change what is allowed or needs a yes.

- **Values are checked when they are saved and again when they are read,** and one that is no longer valid counts as not set.
- **The dim level reaches the exact rules as `Prompt.dim_to`,** and a level in the message wins. The language model is not told about it.

To add one, add it to `Preference` with its check, then say in `conversation/preferences.py` how people set it.

### `embeddings/`

`LocalEmbedder` loads `all-MiniLM-L6-v2` from this computer the first time it is used. If the package or model is missing, `EmbeddingUnavailableError` says what to install. Only `python -m mavis.memory.embeddings` downloads anything. Any object with an `embed` method can replace it, which is how the tests avoid needing the model.

### Searching documents

`documents/` finds passages in the text files that a person chose. `reading.py` reads files, `index.py` keeps their words, and `results.py` makes them safe to show.

- **Only what someone chose is read:** `.txt` and `.md` files of up to 2 MB, in a place they typed as a whole path and confirmed. Hidden files and links are left out, so nothing outside the place can be reached.
- **A place that is too big is refused, never cut short.** Otherwise "I found nothing" could be wrong. The limits are at the top of `reading.py`.
- **Every search first compares the size and time of each file,** and reads only what is new or changed. Files are read before the database is opened for writing, so a slow drive never delays a reminder. This is upkeep, so it also happens during a dry run or an emergency stop.
- **The words of a deleted file stay until the next search,** because nothing watches the folder. If the whole place is deleted, its words go too, but Mavis still looks for it. The words from an unplugged drive are kept.
- **When a file or place goes, the word index is built again,** because SQLite's word search only marks words as deleted. That takes under a second for 2,000 files.
- **The text of a document reaches nobody but the reader.** Each row is quoted with `>`, gaps are closed up and control characters are removed, so a document cannot pass for Mavis, and the language model never sees it.
- **The search table is made when it is first needed.** A few copies of SQLite have no word search (FTS5). There, Mavis says so and everything else works.

## 4. Reminders and time

```python
from datetime import datetime

from mavis.when import find_when

find_when("call Rosa tomorrow at 9am", datetime(2026, 1, 2, 12, 0))
# When(at=datetime(2026, 1, 3, 9, 0), rest="call Rosa")
```

`when.py` finds the time in a sentence by fixed rules, and returns the rest of the words. It never guesses: "at 7" gets the question "Do you mean 7am or 7pm?", as an `UnclearTimeError` whose text is ready to show.

`ReminderStore` in `reminders/` saves each person's reminders. `ReminderTalk` in `conversation/reminders.py` makes, lists and cancels them, and says which lines are due.

- **A reminder only ever says something.** It has no way to reach a device, so "remind me to unlock the door" shows those words.
- **Due times are kept in UTC,** which has no clock changes. A repeating reminder also keeps the time on the wall clock, and each next one is worked out from that, so "every day at 8" stays at 8.
- **A time the clocks skip** moves forward by the size of the gap. One that happens twice uses the first.
- **It waits while any question is open,** even someone else's. Otherwise a "yes" could look like an answer to the reminder.
- **Showing one is upkeep, not a change someone asks for,** so it still works during an emergency stop. Making and cancelling go through `SaveGate`.
- **A reminder that has been shown is overwritten in the file,** but the backup from before an upgrade is left alone. Otherwise the first reminder would throw the safety copy away.

## 5. Shared validation

`validation.py` holds the checks used by both `capabilities` and `home`. Each function takes the error class to raise, so each package still raises its own errors.

| Function | What it does |
| --- | --- |
| `normalise_identifier` | Trims and lower-cases an ID, then checks it: a letter first, then letters, digits, `_` or `-` |
| `normalise_name` | Trims a display name and refuses a blank one |
| `as_tuple` | Turns a collection into a tuple |
| `freeze_mapping` | Copies a mapping so nothing inside it can be changed |
| `copy_result_data` | Copies result data, making only the outer mapping read-only |
| `set_fields` | Sets checked values while a frozen dataclass is being created |

**Requests are frozen all the way down.** An action that has been approved must not be able to change before it runs.

**Result data is copied, not frozen inside.** Python can turn plain dictionaries into JSON, but not read-only ones, and results will be saved in the audit trail.

## 6. Capabilities

A capability is anything Mavis can operate: the simulated house now, real devices later. The rest of Mavis only uses this interface, so one can be swapped for another.

```text
CapabilityRequest  ->  CapabilityRegistry  ->  Capability  ->  CapabilityPreview or CapabilityResult
```

| File | Contents |
| --- | --- |
| `base.py` | `Capability`: a `name`, `preview(request)` and `execute(request)` |
| `contracts.py` | `CapabilityRequest`, `CapabilityPreview`, `PlannedStep`, `CapabilityResult`, `CapabilityStatus`, `CapabilityConfiguration` |
| `requester.py` | `Requester`: who is asking, and how sure Mavis is |
| `registry.py` | `CapabilityRegistry`: finds the right capability, runs it and checks the result |
| `errors.py` | Error types |

- **Requests and results share an ID.** The registry refuses a result that belongs to a different request.
- **Times are in UTC,** and a time without a timezone is refused.
- **A disabled capability is never called.** The registry returns a rejected result instead.
- **Registering the same name twice is refused** unless `replace=True`, so one capability cannot silently take another's place.
- **`context` is extra information only.** It never supplies parameters or grants permission.

**Preview before doing.** `preview` returns every step a request would take, or the refusal it would get, and never changes anything. Each `PlannedStep` has a readable `summary`, whether it only reads, and the values that would really change. A scene lists every device command inside it, so nothing can hide behind a friendly name. Every capability must provide a preview, because the safety rules judge the steps, not the request.

**Who is asking.** A `Requester` names a household member, how they were identified (`typed`, `voice` or `phone`) and a confidence from 0 to 1.

- **The default is a stranger.** Forgetting to say who is asking can never give extra rights.
- **Below 0.8 counts as unknown,** and unknown people are guests.
- **A requester holds no role.** `Home.role_of()` looks it up, so a request cannot promote itself.

**Replaceable time and IDs.** Requests and the registry get the time and new IDs from `clock.py`. The registry stamps every result, so one `ManualClock` and `numbered_ids()` make a whole scenario repeat exactly.

**Results or errors?** Something that can go wrong in normal use, such as an unknown device, gives a result with a status and an `error_code`. A mistake in the code, such as passing the wrong type, raises an error.

| Status | Meaning |
| --- | --- |
| `succeeded` | Done, including when nothing needed to change |
| `rejected` | Refused before anything happened |
| `unsupported` | That device or capability cannot do this |
| `failed` | Tried, but did not finish |

**Capabilities do not decide what is allowed.** A registry will do whatever it is asked, including unlocking the simulated door. Only `ActionService` may call `execute`, because it applies the safety rules first. See [Taking action safely](#8-taking-action-safely).

## 7. Digital home

A made-up house held in memory. It lets the assistant and its safety rules be built and tested with nothing real at risk.

| File | Contents |
| --- | --- |
| `models.py` | `Home`, `Room`, `Device`, `HouseholdMember`, `DeviceState` |
| `rules.py` | `DeviceCommand`, and `DeviceActionRules`: what each device type can do |
| `scenes.py` | `Scene`: a named list of commands |
| `fixtures.py` | `create_default_fixture()`: the standard test house |
| `simulator.py` | `HomeSimulator`: holds the current state and changes it |
| `capability.py` | `HomeCapability`: connects the simulator to the capability interface |
| `wording.py` | Describes commands and states in plain English |
| `errors.py` | Error types |

### Models

Every model checks itself when created and cannot be changed afterwards. A `Home` refuses duplicate IDs and devices in rooms that do not exist.

What a device *is* (`Device`) is kept apart from what it is *doing* (`DeviceState`), so changing state never touches the description of the house. `Home.role_of()` turns a requester into an owner, member or guest.

### Actions

| Action | Devices | Parameter |
| --- | --- | --- |
| `read-state` | All | None |
| `set-power` | Light, switch | `power`: true or false |
| `set-brightness` | Light | `brightness`: whole number from 0 to 100 |
| `set-lock-state` | Lock | `locked`: true or false |

Extra or missing parameters are refused. Power and brightness are separate: setting the brightness of a light that is off does not turn it on, and turning a light off keeps its brightness.

### The standard house

| Device | ID | Starts as |
| --- | --- | --- |
| Kitchen Main Light | `kitchen-main-light` | Off, brightness 0 |
| Kitchen Coffee Switch | `kitchen-coffee-switch` | Off |
| Living Room Lamp | `living-room-lamp` | Off, brightness 0 |
| Living Room Sensor | `living-room-sensor` | 20 °C, no motion |
| Bedroom Light | `bedroom-light` | Off, brightness 0 |
| Entrance Door Lock | `entrance-door-lock` | Locked |

Its members are one owner and one guest.

| Scene | What it does |
| --- | --- |
| `movie-time` | Living room lamp on at 35, kitchen light off |
| `bedtime` | All lights and the coffee switch off, door locked |

### Simulator

`perform_action` checks the command, works out the new state, checks that, and only then saves it. The result includes the state before and after. Each simulator has its own state, so tests cannot affect each other.

`preview_action` and `preview_scene` return the same outcome without saving it. The `perform` methods call them first and then save, so a preview cannot disagree with what happens.

`perform_scene` works out every command on a copy of the state and saves the results only if all of them succeed. **A scene therefore applies completely or not at all.** Real devices cannot promise this, because a light that has turned on cannot be un-turned on, so a real adapter will need its own way to handle a scene that fails half-way.

A scene cannot contain `read-state`, or the same action twice for one device.

### Saved scenes

`routines/store.py` keeps the scenes that are taught while Mavis runs. `HomeCapability` finds one through the `saved_scene` function it is given, so the home itself knows nothing about the database.

- **Each step keeps its device's name, type and risk.** `scene_for` compares them all with the home as it is now, before the first change. If anything differs, nothing runs and the reply asks for the routine to be taught again. Otherwise "film night" could one day switch on a heater that took over the lamp's ID.
- **Unlocking is refused when saving,** and so is anything else a built-in scene could not do.
- **Only a request with the source `ROUTINE` finds one.** Only Mavis's own code can set that source, so a language model that guesses `routine-1` gets "unknown scene".
- **Teaching a phrase again gives it a new ID.** An approval that was waiting for the old one then finds nothing, rather than running steps that nobody saw.
- **A damaged row has no commands.** It is still listed, so that it can be removed, and it never stops Mavis from starting.

### Teaching a routine

`conversation/lessons.py` reads "film night, dim the lamp to 20 and turn off the kitchen light", and `conversation/routines.py` asks, saves and starts it.

- **Only the fixed phrases read a lesson, never the language model.** The same lesson then always means the same thing, and works with the model switched off.
- **A lesson has exactly one reading, or it is refused with the reason.** Without quotes, the phrase may end after any of the first six words, so every split is tried. If two of them work, Mavis asks for quotes instead of guessing.
- **A phrase that already means something is refused.** `_is_taken` checks exact commands, the `about` words of every topic, greetings and the like, home commands, and words that could answer a question, such as "the kitchen one" or "7pm". The same check runs whenever a routine is started. If a newer version of Mavis has learned the phrase, the built-in meaning wins and the reply says so.
- **A taught phrase is looked up before the language model is asked,** so it is instant. "Do that whenever I say that", straight after the model understood something, teaches those words. Until the "yes", they are only held in memory by `JustNow`.
- **A question that takes any words gets them first.** After "What should I remind you about?", "film night" is the reminder and does not start the routine. Such a `Question` has `takes_anything`.
- **Using one allows nothing new.** It goes through `HomeTalk.propose` like every other proposal, so the safety policy judges each step for whoever is asking.

### Learning from habits

`routines/finding.py` is plain arithmetic on a list of changes. `routines/habits.py` decides which changes it may look at and what may be suggested, and `conversation/habits.py` asks. It is off until the owner says "learn my habits".

- **It reads the record of actions, and copies nothing.** `AuditTrail.done_by` returns only what succeeded for that person with the source `PHRASE`. The language model's guesses, routines, scenes, locks and questions are left out.
- **A habit is two to five changes in the same order within five minutes,** on at least 4 of the last 28 local days, and on at least 70% of the days when the first one was made. The limits are constants at the top of `finding.py`.
- **It is offered when its last change has just completed it,** at most once a day. Erasing habits, or turning them off, takes an open offer back. The offer says how often, never when.
- **"No" is for good,** also for anything that is more than half the same. Without an answer, it may come back after a week.
- **"Forget my habits" sets `learn_from`,** so nothing from before that moment is ever read again.

### Using it through the capability

```python
from mavis.capabilities import CapabilityRegistry, CapabilityRequest
from mavis.home import HomeCapability, HomeSimulator

registry = CapabilityRegistry([HomeCapability(HomeSimulator.with_default_fixture())])

light = CapabilityRequest("home", "set-power", {"device_id": "kitchen-main-light", "power": True})
scene = CapabilityRequest("home", "apply-scene", {"scene_id": "movie-time"})

assert registry.execute(light).data["state"]["power"] is True
assert registry.execute(scene).was_successful
```

A successful device action returns `simulated`, `device_id`, `state`, `changed`, `changed_fields` and `previous_state`. A scene returns `simulated`, `scene_id`, `changed`, `changed_device_ids`, and `results` with one entry per command, in order. Each entry shows the state after that step, which may not be the final state.

| Problem | Status | `error_code` |
| --- | --- | --- |
| Not an action Mavis knows | `unsupported` | `action_unsupported` |
| The device cannot do it | `unsupported` | `unsupported_device_action` |
| Missing, extra or wrong parameters | `rejected` | `invalid_action_parameters` |
| No such device | `rejected` | `unknown_device` |
| No such scene | `rejected` | `unknown_scene` |
| Broken scene | `rejected` | `invalid_scene` |
| Capability turned off | `rejected` | `capability_disabled` |
| Any other simulator error | `failed` | `home_simulation_failed` |

Unexpected errors are not turned into results, so real bugs stay visible.

**Practising failures.** `break_device(id)` makes a device stop responding until `repair_device(id)` or `reset()`, which returns the whole house to its starting state. A request to a broken device fails with `device_unavailable`. A preview still works, as it would in a real house, where Mavis finds out only by trying.

**A friendly scene name cannot hide a door being unlocked.** The safety rules judge every command inside a scene before any of them runs.

## 8. Taking action safely

`actions/` is the one path from a request to something happening.

```python
from mavis.actions import ActionService, AuditTrail, SafetyPolicy
from mavis.capabilities import CapabilityRegistry, Requester
from mavis.database import Database
from mavis.home import HomeCapability, HomeSimulator

house = HomeSimulator.with_default_fixture()
registry = CapabilityRegistry([HomeCapability(house)])
audit = AuditTrail(Database(settings.database_path))
actions = ActionService(registry, SafetyPolicy(house.home), audit)
owner = Requester("mavis-owner", "typed", 1.0)

door = {"device_id": "entrance-door-lock", "locked": False}
action = actions.submit("home", "set-lock-state", door, owner)
print(action.stage, action.message)  # waiting This would unlock the Entrance Door Lock. ...
print(actions.approve(action.request.request_id, owner).message)
print(audit.explain(action.request.request_id))
```

| File | Contents |
| --- | --- |
| `policy.py` | `SafetyPolicy`: who may do what, and what needs approval |
| `contracts.py` | `Action`, and the `Stage` it has reached |
| `service.py` | `ActionService`: plans, judges, runs and records each action |
| `audit.py` | `AuditTrail`: the permanent record |

### Risk

Each capability gives every planned step a risk. The home's are in `DeviceActionRules.risk_of`.

| Risk | Home actions | Owner and members | Guests and unknown people |
| --- | --- | --- | --- |
| Low | Anything with lights | Allowed | Allowed |
| Medium | Switches, locking, and reading a lock or sensor | Allowed | Refused |
| High | Unlocking | Must be approved | Refused |

- **The riskiest step decides for the whole request,** so a scene is judged by its most dangerous command.
- **Reading a lock or sensor is medium,** because it can show whether anyone is home.
- **A voice can ask but cannot approve.** Anyone could play a recording, so approval has to be typed or given on a phone.

### Stages

```text
planned -> waiting -> approved -> running -> succeeded or failed
```

Low and medium risk go straight from planned to running. An action can also end as `refused`, `cancelled` or `dry-run`.

- **Approval lasts two minutes and works once.** A late "yes" could be meant for something else.
- **What was approved is exactly what runs.** The steps are worked out again after approval, and the action is refused if they have changed.
- **Unexpected errors are recorded as failed and then raised,** so a bug is never reported as a success.

### The record

Every stage of every action is added to the `action_events` table: when, who and how they were identified, the steps and their risk, and the reason. `explain(request_id)` turns that into a few plain sentences, and `recent()` lists how the latest requests ended.

- **`running` is saved before the action runs.** If it cannot be saved, the action does not happen. If only the result cannot be saved, the action has happened, so Mavis reports it and says it was not recorded.
- **Each action says what chose it:** an exact phrase, a routine you taught or the language model. Mavis's own code sets this `Source`, and an answer from a model that tries to is refused. A proposal counts as the model's unless an exact rule says otherwise, because that gives it the fewest rights. Records from before 0.3.0 say `unknown`.
- **Nothing in the code changes or deletes an event.**
- **What the user typed is never saved,** only the action it led to. An impossible request is saved as "something I cannot do" with the kind of problem, because its details could be anything a model wrote.

### Emergency stop and dry run

| | Emergency stop | Dry run |
| --- | --- | --- |
| Effect | Refuses every change, saves and erases nothing, and cancels anything waiting | Says what would happen, without doing or saving it |
| Reading | Still works | Still works |
| Who can start it | Anyone | Anyone |
| Who can end it | The owner, not by voice | The owner, not by voice |

Anyone may make Mavis do less. Only the owner may let it do more again.

## 9. Understanding messages

`language/` is the only place a language model touches Mavis. A model suggests; it never acts.

| File | Contents |
| --- | --- |
| `contracts.py` | `Prompt`, the three kinds of answer, `ModelProvider`, `parse_output` and `consult` |
| `phrases.py` | `PhraseProvider`: understands typed home commands by fixed rules |
| `ollama.py` | `OllamaProvider`: asks a language model running on this computer |
| `layered.py` | `LayeredProvider`: tries the phrases first, then the model, and checks what it says |
| `honesty.py` | `make_honest`: removes claims that a model cannot have done or cannot know |
| `scripted.py` | `ScriptedProvider`: follows a script, for tests |

A provider's `respond(prompt)` returns one of these, or `None` to leave the message to Mavis's built-in replies:

| Answer | Meaning |
| --- | --- |
| `Reply` | Something to say. It never means that an action happened |
| `Clarification` | A question, because the request was unclear |
| `ActionProposal` | A suggested action, checked like any other request |

- **A model's answer is untrusted input.** `parse_output` accepts only JSON with exactly the expected fields. "Sure, I have unlocked the door!" is an error, not an action.
- **Always call a provider through `consult`.** It gives up after a time limit, and a late answer is thrown away.
- **Every failure of the model is a `ModelError`,** which means there is no answer and nothing may be done. A bug in the provider's own code is raised as it is, so that it is noticed.

**Fixed phrases first.** `PhraseProvider` understands commands such as "turn on the kitchen light", "dim the lamp to 30", "is the door locked?" and "movie time". The names come from the home it is given, so a new device works without changing the rules.

- **The whole message must be a command.** Every word has to be a verb it knows, a courtesy, or a word describing a device. "She said unlock the door" and "unlock the garage door" do nothing.
- **It never does part of a request.** "Don't", "at nine", "when I get home", "all the lights" and "do this and that" each get an explanation instead of an action.
- **A change is never made from a question.** "Bedtime?" gets a reply. "Can you turn on the lamp?" is a polite request, so it works.
- **If several devices fit, it asks.** The answer may only name a device or give a number, so it cannot change the command.

**Then a language model, if you have set one up.** `LANGUAGE_MODEL` names a model in [Ollama](https://ollama.com), a free program that runs models on your own computer. Without it, Mavis uses only the phrases.

```text
message -> phrases ------------------------> answer        (at once)
              | not recognised
              v
            model -> exact rules ----------> answer        (a second or two)
```

- **Common commands stay instant and exact.** They also keep working when the model is missing, slow or wrong.
- **The model can only name what is in the home.** `OllamaProvider` builds its instructions and a list of allowed answers from the `Home` it is given, and Ollama makes the model choose from that list. It cannot invent a device.
- **It is told which lights are on, and how bright they are.** `HomeSimulator.describe_lights` is called only when the model is asked, so an exact phrase never needs it. The state of locks, sensors, switches and broken lights is never told. The model may use it to choose an action, but still has to answer a question with `read-state`.
- **Exact rules have the last word on changes.** `reason_not_to_act` stops a change that the model suggests after a "don't", a "later", a question, a "no" to an offer, or something another person said. The rules look for certain words, so an unusual refusal can still get past them. A light can be switched back; the door cannot be unlocked without your typed "yes".
- **Exact rules have the last word on claims too.** "I've turned that off for you" is only words. `make_honest` replaces a claim like that, and adds a note to anything else the model says about the home.
- **An unlock still needs your "yes".** Everything the model suggests goes through the same safety rules as any other request.
- **Nothing leaves the computer.** Mavis talks to Ollama at `127.0.0.1`, ignores any proxy, and refuses the names of models that Ollama runs on its own servers.

To use another kind of model, write one class with a `name`, `respond` and `problem`, and choose it in `app.py`.

**Is the model good enough?** `uv run python trials/score.py qwen3.5:4b` asks for the meaning of two sets of messages, and reports how many were right, the speed, the memory used and every wrong action. `practice.json` was used to improve Mavis, so only `unseen.json` is a fair score. It is a measurement, so it is not one of the automatic checks. The results are in the [language model trial](model-trial.md).

## 10. Tests

| Folder | Covers |
| --- | --- |
| `tests/unit/` | One module on its own, including every error case |
| `tests/integration/` | The registry, home capability and simulator together |
| `tests/acceptance/` | Complete scenarios, including every conversation in [scenarios.md](scenarios.md) |
| `tests/support/` | Simple fake capabilities |

Tests never use the internet, a real model, or your private data folder. Memory tests use a temporary database and a fake model.

## 11. Common changes

**Change how Mavis talks**

Edit `src/mavis/manner.toml`: the greeting, the goodbye, how it introduces itself, the help text, and the tone that the language model is asked for. A mistake there stops Mavis at the start and says what to fix. Approvals, refusals, results and the emergency stop are in the code, next to what they describe, and `tests/integration/test_manner.py` checks that the file cannot change them.

**Add a device action**

1. Add it to `DeviceAction` in `home/models.py`.
2. In `home/rules.py`, add its field to `_FIELDS_BY_ACTION` and allow it in `_ACTIONS_BY_DEVICE_TYPE`. If the value is not true or false, also update `_valid_field` and the error message in `state_changes_for`.
3. Give a device in `home/fixtures.py` the action, and a starting value.
4. Add tests, and update the action table above.

**Add a scene**

Add a `Scene` to `create_default_fixture()`. The fixture checks that every device and value is valid.

**Add a capability**

Create a class that inherits from `Capability`, with a `name`, `preview` and `execute`, and register it where Mavis is put together. A capability never registers itself.

**Change a table**

Add an upgrade to the end of `UPGRADES` in `database/schema.py`. Never edit one that has been released, because it will not run again on a database that already has it. `tests/support/version_0_2_0.sql` is a real database from version 0.2.0 with invented data, for checking that nothing is lost.

**Add a setting**

Add a field to `Settings`, read it in `load_settings()`, then add it to `.env.example` and the README table.
