# Progress log

What was finished, when, and the decisions behind it. Planned work is in [GitHub issues](https://github.com/natebassett/mavis/issues).

## Phase 4: Interfaces

**Planned on 28 December 2026. Building has not started.** The [plan](phase-4-plan.md) has the order and every decision; the issues are [#45](https://github.com/natebassett/mavis/issues/45) to [#58](https://github.com/natebassett/mavis/issues/58).

Two plans were written separately, compared and merged. The result was then reviewed for safety against the code.

**What the planning found**

Two things matter today, and are part of [#47](https://github.com/natebassett/mavis/issues/47):

- **A typed "stop" waits while the language model is thinking,** because the console reads and answers in turn.
- **Closing Mavis ends an emergency stop,** although only the owner should be able to end it.

The others would matter once there is a voice. Today one person types, and Mavis finishes each message before it reads the next.

- **A stop could arrive just too late,** between the check and the step it should have prevented.
- **A private memory could be spoken aloud,** because the language model is given memories to answer questions about the home.
- **A question could be read out to the wrong person,** because it is repeated after an unrelated reply.

## Phase 3: Mind

**Released as version 0.3.0 on 28 December 2026.** The [plan](phase-3-plan.md) has the order and every decision; the issues are [#27](https://github.com/natebassett/mavis/issues/27) to [#44](https://github.com/natebassett/mavis/issues/44).

Two plans were written separately, compared and merged, and then reviewed for safety before any code was written.

**What the planning found**

- **The database was in a folder that OneDrive copies to the internet.** Moving it is the first issue.
- **A failed database upgrade would have been only half undone,** because of how SQLite is opened today. Upgrades get their own explicit transaction.
- **Deleted text stays readable in the file** unless SQLite is told to clear it on every connection, and its word search needs a separate setting.
- **A reminder could have come between "Shall I unlock the door?" and "yes".** Reminders now wait until nothing else does.
- **The language model could have started a taught routine,** because it is told about every scene. Each action will record what chose it, and code will refuse this.

**Changes to the roadmap**

- Database upgrades moved from Phase 5 to Phase 3, because there is already data to protect.
- Memories get no confidence score. Only confirmed facts are saved, so every score would be the same.
- Changing devices on a timer moved to Phase 6. Nobody may be home, and Mavis is not always running yet.
- Plans and to-do lists were dropped until something needs them.

### Finished

| Issue | Result |
| --- | --- |
| [#27](https://github.com/natebassett/mavis/issues/27) | The database and log live in the computer's own data folder. `--move-data` moves old ones safely, and only one Mavis can use a database |
| [#28](https://github.com/natebassett/mavis/issues/28) | The database has a version number. Upgrades are all or nothing, after a checked backup that is deleted after seven days |
| [#29](https://github.com/natebassett/mavis/issues/29) | One waiting place for every question, one gate for every save, and a module for each subject of conversation |
| [#30](https://github.com/natebassett/mavis/issues/30) | "Turn it off" straight after a change means that device, without the language model |
| [#31](https://github.com/natebassett/mavis/issues/31) | Every action records whether a phrase, a routine or the model chose it, and `why` says when it was the model |
| [#32](https://github.com/natebassett/mavis/issues/32) | Each memory belongs to one person, says how Mavis was told, and can end on a day such as "until Friday" |
| [#33](https://github.com/natebassett/mavis/issues/33) | "What do you know about me?", "correct 2 to ..." and "forget 2", with the old text cleared from every file |
| [#36](https://github.com/natebassett/mavis/issues/36), [#39](https://github.com/natebassett/mavis/issues/39) | Reminders, once and repeating, which appear by themselves but never between a question and its answer |
| [#40](https://github.com/natebassett/mavis/issues/40) | What to call you, and your usual dim level, for each person |
| [#34](https://github.com/natebassett/mavis/issues/34) | Scenes saved in the database, which run only while the home is as it was when they were saved |
| [#35](https://github.com/natebassett/mavis/issues/35) | "When I say film night, ..." teaches a routine, after reading it back |
| [#37](https://github.com/natebassett/mavis/issues/37) | If turned on, notices changes often made together and offers to make them a routine |
| [#38](https://github.com/natebassett/mavis/issues/38) | "Do that whenever I say that" makes words the language model understood instant |
| [#43](https://github.com/natebassett/mavis/issues/43) | Finds passages in text files that a person chose, without showing them to the language model |
| [#42](https://github.com/natebassett/mavis/issues/42) | Mavis's greetings and help are in one file, which cannot change anything it says about safety |
| [#44](https://github.com/natebassett/mavis/issues/44) | Every exit criterion has a conversation or a test that proves it |

**Left out.** Telling the language model which lights are on ([#41](https://github.com/natebassett/mavis/issues/41)) was built and [measured](model-trial.md#second-trial-before-releasing-030). It did not help. Asking the model for a friendly tone made it switch off a coffee machine that somebody only mentioned. Neither is in the release.

**Review.** Two separate reviews of the finished parts found that a "yes" meant for a question that had run out could approve someone else's request, that some questions erased things ("forget my name?"), and that a taught phrase could take the answer to a question. These and the smaller findings were fixed and given tests. Neither review found a way for the language model, a document or a routine to unlock the door.

### What proves it

Each [exit criterion](roadmap.md#exit-criteria-2) has a conversation in [scenarios.md](scenarios.md) or a test. All of them run offline and without a language model; where one is involved, a script plays its part.

| What must be true | Proof |
| --- | --- |
| An older database is upgraded without loss, and a failed upgrade changes nothing | `tests/acceptance/test_from_version_0_2_0.py`, `tests/integration/test_database_upgrades.py` |
| People can see, correct and remove what is kept about them, and forgotten text is in no file | "Correct and forget", "Teach a phrase, use it and remove it", "A habit is only ever a question", and the first test above |
| Taught routines survive a restart and always mean the same steps | "What was taught is still there after a restart", `tests/integration/test_saved_scenes.py` |
| A routine passes the same checks as any other request. Only the owner can teach one, and the language model cannot start one | "A routine follows the same rules as any other request", "What a routine may not be" |
| Emergency stop and dry run block every kind of save | "Nothing is saved while Mavis is stopped or practising" |
| Reminders are on time or marked late, also after a restart and when the clocks change | The scenarios under "Reminders", `tests/integration/test_reminders.py` |
| Everything Mavis knows comes from something a person told it or did | "Remember, and still know after a restart", "See what is waiting and what was done" |

## Phase 2: Sandbox

**Released as version 0.2.0 on 27 December 2026.**

### 27 December 2026: local language model

Finished after version 0.2.0, so it is not in that release.

| Issue | Result |
| --- | --- |
| [#26](https://github.com/natebassett/mavis/issues/26) | An optional model on this computer understands freer wording: 35 of 40 new messages, up from 17, with no wrong changes. See the [trial](model-trial.md) |

**Decisions**

- **The fixed phrases still come first.** Common commands stay instant, and work when the model does not.
- **Exact rules check everything the model says.** They stop a change after a "don't", a "later", a question or somebody else's request, and remove claims that something was done.
- **The model runs only on this computer.** Mavis refuses models that Ollama would run on its own servers.
- **The model is off until it is chosen in the settings.** Nobody needs one to use Mavis or run its tests.

**Review.** A separate review found that some ordinary refusals, such as "nah" to an offer, could still change a light, and that most false claims got through. Both were fixed and given tests. It found no way to unlock the door without a typed "yes".

### 27 December 2026: groundwork for safe actions

| Issue | Result |
| --- | --- |
| [#16](https://github.com/natebassett/mavis/issues/16) | The clock and request IDs can be replaced, so scenarios repeat exactly |
| [#15](https://github.com/natebassett/mavis/issues/15) | Every request records who is asking, how they were identified and how sure Mavis is |
| [#14](https://github.com/natebassett/mavis/issues/14) | Any request can be previewed, step by step, without changing anything |
| [#22](https://github.com/natebassett/mavis/issues/22) | A strict contract for language models, and a scripted stand-in for tests |
| [#19](https://github.com/natebassett/mavis/issues/19) | Safety rules based on risk and household role |
| [#18](https://github.com/natebassett/mavis/issues/18) | One service plans, judges, approves and runs every action |
| [#20](https://github.com/natebassett/mavis/issues/20) | A permanent record of every action, which Mavis can explain in plain English |
| [#21](https://github.com/natebassett/mavis/issues/21) | The simulated home can be reset, and its devices can be broken on purpose |
| [#23](https://github.com/natebassett/mavis/issues/23) | Memories are reached only through a gate that checks what is asking and who |
| [#17](https://github.com/natebassett/mavis/issues/17) | Typing to Mavis gives real answers, and saves and finds memories |
| [#24](https://github.com/natebassett/mavis/issues/24) | Typed requests are understood, checked, approved, run and explained. [30 conversations](scenarios.md) prove it, offline |
| [#25](https://github.com/natebassett/mavis/issues/25) | `status` checks every part, and `help`, `waiting` and `history` show the rest |

**Decisions**

- **A request never states a role.** The household decides it, so a request cannot give itself more rights.
- **Unlocking always needs approval, and a voice cannot give it.** A recording could copy a voice.
- **Reading locks and sensors is for the household only.** They can show whether anyone is home.
- **Approval lasts two minutes, works once, and covers only the steps that were shown.**
- **Fixed phrases come before a language model.** Mavis is useful now, and the safety rules are tested without a model's guesses.
- **Only one thing waits for an answer at a time,** so a "yes" cannot be meant for something else.
- **Memories are private to the owner** until each memory records whose it is, in Phase 3.
- **Anyone can stop Mavis; only the owner can start it again.**
- **A question never counts as permission.** Not "yes?" for an approval, and not "bedtime?" for a scene.
- **A question from Mavis belongs to the person it asked,** for two minutes. Nobody else can answer or see it.
- **Emergency stop and dry run cover memories as well as devices.**
- **Someone is known only at 0.8 confidence or above.** The number is a starting point, to be checked with real voices in Phase 4.

**Review.** The finished phase was reviewed separately, with about 200,000 random messages. Nothing unlocked the door without the owner's approval. The review found the problems behind the three decisions on questions and memories above, some phrases that were read too loosely, and unusual model answers that caused errors. All of them were fixed and given tests.

### 27 December 2026: project restructure

Before continuing Phase 2, the project was reviewed and reorganised.

| Issue | Result |
| --- | --- |
| [#7](https://github.com/natebassett/mavis/issues/7) | Code moved into the `src/mavis` package, with a lock file, linting and one `mavis` command |
| [#8](https://github.com/natebassett/mavis/issues/8) | The console stops cleanly when input ends, and typed text stays out of the log |
| [#9](https://github.com/natebassett/mavis/issues/9) | Intents match whole words and ignore negated instructions |
| [#10](https://github.com/natebassett/mavis/issues/10) | Memory works offline and closes every database connection |
| [#11](https://github.com/natebassett/mavis/issues/11) | Shared validation, and less repeated code in the capability and home packages |
| [#12](https://github.com/natebassett/mavis/issues/12) | One code guide, and shorter comments in the code |
| [#13](https://github.com/natebassett/mavis/issues/13) | Issues, milestones, ways of working and this log |

**Decisions**

- **One `development` branch replaces `p2/sandbox`.** Every feature passed through two long-lived branches before reaching `main`, which left them out of step.
- **Unused code was removed:** the message bus and agent message, the intent confidence score (it was only ever 0 or 1), capability settings, the database migration code, unused settings such as `WAKE_WORD`, and the manual check scripts. Git history keeps them if they are needed later.
- **Search by meaning is an optional install.** It needs PyTorch, which is very large, and nothing else in Mavis depends on it.
- **The model is downloaded only on purpose,** never while Mavis is running.
- **Recognising who is speaking moved from long-term research to Phase 4.** It personalises replies but does not prove identity, because a recording or copied voice could fool it. High-risk actions will always need a second check.
- **Mavis will have its own gender-neutral voice,** chosen in Phase 4.
- **Mavis learns by saving memories and rules, not by retraining the model.** What it learns can be read, corrected and deleted, and it is kept when the model changes. Teaching and habit suggestions are planned for Phase 3.

### 10 September to 7 October 2026: digital home

Household models, fixtures, simulator, device rules, capability adapter and scenes (2a.1 to 2a.6), tracked in [#6](https://github.com/natebassett/mavis/issues/6). The acceptance scenarios (2a.7) and final documentation (2a.8) followed on 27 December 2026.

### September 2026: foundations for the sandbox

- Capability framework ([#4](https://github.com/natebassett/mavis/issues/4)).
- Layered tests and the CI workflow ([#5](https://github.com/natebassett/mavis/issues/5)). CI first ran on GitHub on 27 December 2026.

## Phase 1: Kernel

Finished in June 2026: configuration, logging and console ([#1](https://github.com/natebassett/mavis/issues/1)), intent routing ([#2](https://github.com/natebassett/mavis/issues/2)), and memory ([#3](https://github.com/natebassett/mavis/issues/3)).
