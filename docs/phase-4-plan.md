# Phase 4 plan: Interfaces

What Phase 4 builds, in what order, and the decisions behind it. The [roadmap](roadmap.md#phase-4--mavis-interfaces) has the goal and progress, and each issue has its own acceptance criteria. When a piece is finished, the [code guide](code-guide.md) explains how it works.

## The result

By the end of Phase 4, Mavis can be spoken to as well as typed to, and both are the same conversation:

```text
(hold the talk key)
you:   turn on the kitchen light
mavis: The Kitchen Main Light is on.
you:   remind me to take the bins out at 7pm
mavis: I will remind you today at 19:00. The words are on your screen.
you:   what do you know about me?
mavis: That is private, so please type it.
you:   unlock the front door
mavis: I do not do that for a voice. Please type it.
```

Every required piece is proved with a scripted voice and a simulated home, so no microphone, speaker or smart device is needed. A real microphone and a real voice are optional pieces, installed separately.

## Main ideas

**One conversation, several ways in and out.** Today the console holds the lock that keeps one message at a time. That lock moves into the conversation itself. The keyboard, a voice and the reminder clock all go through it, so there is one set of rules, one open question and one record.

```text
keyboard ─┐                                     ┌─ console
voice    ─┼─> conversation (one at a time) ─────┼─ speech
clock    ─┘        │                            └─ pop-up
                   └─> safety rules -> home

emergency stop ────────> safety rules   (never waits its turn)
```

**A voice is a convenience, not a key.** Anyone can overhear, record or copy one. A voice can ask for everyday things. Anything private, risky or permanent is typed.

**Mavis says only what it knows.** A real home can be slow, or changed by someone at the wall switch. "I asked, but the lamp has not answered" is a good reply. "Done", when it is not, is a bad one.

## Order of work

Each piece can be merged on its own, and switched off without breaking the ones before it. The first seven work without new packages.

| Order | Piece | Needs | Priority |
| ---: | --- | --- | --- |
| 1 | One conversation that every interface shares ([#45](https://github.com/natebassett/mavis/issues/45)) | - | Must |
| 2 | Know which interface is speaking, and keep private replies private ([#46](https://github.com/natebassett/mavis/issues/46)) | 1 | Must |
| 3 | Mute, deafen, and a stop that never waits ([#47](https://github.com/natebassett/mavis/issues/47)) | 1, 2 | Must |
| 4 | Leave a device alone ([#48](https://github.com/natebassett/mavis/issues/48)) | 3 | Must |
| 5 | Talk to Mavis, with a scripted voice ([#49](https://github.com/natebassett/mavis/issues/49)) | 2, 3 | Must |
| 6 | A home that can be slow, missing or changed by someone else ([#50](https://github.com/natebassett/mavis/issues/50)) | 3, 4 | Must |
| 7 | Recognise who is speaking, with their permission ([#51](https://github.com/natebassett/mavis/issues/51)) | 2, 5 | Must |
| 8 | Pop-up reminders that give nothing away ([#52](https://github.com/natebassett/mavis/issues/52)) | 2 | Should |
| 9 | Trial speech software on an ordinary laptop ([#53](https://github.com/natebassett/mavis/issues/53)) | 5, 7 | Should |
| 10 | A real microphone and speech, as an optional install ([#54](https://github.com/natebassett/mavis/issues/54)) | 9 | Should |
| 11 | Give Mavis its own voice ([#55](https://github.com/natebassett/mavis/issues/55)) | 10 | Should |
| 12 | Speak Home Assistant's language ([#56](https://github.com/natebassett/mavis/issues/56)) | 6 | Should |
| 13 | "The light" means the one in this room ([#57](https://github.com/natebassett/mavis/issues/57)) | 2, 5 | Could |
| 14 | Prove Phase 4 and release 0.4.0 ([#58](https://github.com/natebassett/mavis/issues/58)) | every Must | Must |

The first five give the first demonstration: a recorded script talks to Mavis while someone types, and nothing gets mixed up.

## Decisions

### One conversation

- **A lock, not a queue.** Each interface waits its turn and gets its own reply. A queue would need another thread and more rules, for the same result.
- **An answer counts only if its question really reached that person.** Mavis notes that a question was shown after it appears, not before. A "yes", a "no" or any other answer names the question that was open when the person began. If that question has changed, nothing happens, and Mavis shows the new one if this person may see it.
- **A line typed at the keyboard can only answer the question shown just before it.** Mavis cannot know when someone began to type, so any other question is shown again first.
- **Emergency stop does not wait its turn.** It works while the language model is still thinking, so the keyboard has to be read even then. Typed at that moment, a plain "stop" is always an emergency stop. No further step or save begins after it, and work that began before a stop never carries on once the stop is lifted. A step that was already sent may still finish, and Mavis says so. A stop also stays after a restart. Today, closing Mavis ends it, although only the owner should be able to.
- **Each interface has a name, a room and a list of what it can do.** It also says whether only one person can see it. This is set on the computer, not in a message, so a request cannot give itself more rights. Whoever types still counts as the owner, until there are logins in Phase 5.

### What is private

- **Memories, reminders, documents, habits and the record of actions go only to a private screen.** Never to a speaker, even if Mavis recognises the owner, because it cannot know who else is in the room.
- **A reply is as private as its most private part,** including a question that is repeated at the end of it.
- **For a request by voice, the language model is given no memories.** Otherwise it could say one aloud.
- **Aloud, a due reminder is only "You have a reminder".** Its words appear on the private screen, and it counts as shown only then. Pop-ups say no more, because they can appear on a locked screen. As today, reminders wait while a question is open.
- **Recordings are never saved.** Sound stays in memory until it has been turned into words. The words are not logged, as with typing.

### Muted, deafened and left alone

| | What it means | Who can start it | Who can end it |
| --- | --- | --- | --- |
| Muted | Mavis does not speak. Replies appear on screen | Anyone | Someone who lives here, by typing |
| Deafened | Mavis does not listen. The microphone is closed, and anything half heard is thrown away | Anyone | The owner, by typing |
| Left alone | Mavis does not change one device, whoever asks. The wall switch still works | Someone who lives here, by typing | Someone who lives here, by typing |

- **The first start is muted and deafened.** Nobody should discover that a microphone was on. After that, both stay as they were left, also after a restart.
- **The window's title shows it at all times,** together with emergency stop and dry run.
- **Typed "stop" works in every state.** A deafened Mavis cannot hear a spoken one, which is what deafened means.
- **A scene or routine that includes a device left alone does not start,** and Mavis names the device. Half a scene is worse than none.

### What a voice may do

- **Only low-risk changes at home, like a guest,** even when Mavis recognises the speaker. The current rules would allow a recognised person more. They stay strict at least until recognition has been measured with real voices, in Phase 6. High-risk actions will always need more than a voice.
- **A recognised voice may add a reminder, once and not repeating,** with the same checks as typing. Listing, changing and removing them is typed. Only the person whose private screen this is can do it, because nobody else has one until logins arrive in Phase 5.
- **Never by voice:** approving, teaching, erasing, saving a memory, adding a voice, or ending a stop, a dry run or deafened. A question that needs an answer moves to the keyboard. The owner can answer it there, but the request keeps the limits of a voice.
- **Hold a key to talk.** Mavis listens only while it is held, for 15 seconds at most. It also stops when the window is left or the computer locks. After any of these it throws the words away, and the key has to be pressed again. It does not listen while it is speaking, so it never answers itself. Listening for its own name needs a microphone that is always on, so that waits for the home server.
- **Words heard wrongly are expected.** Mavis repeats what it is changing. An unclear sentence, or one that could be a question, changes nothing and saves nothing.

### Recognising a person

- **It makes replies personal. It proves nothing.** One good published model was wrong 1.48% of the time with two seconds of speech, and 0.61% with whole recordings. Commands are short, so the trial measures Mavis's own.
- **An unclear match is a guest.** So is a voice that is close to two people. Each version of the software has its own two limits: how good a match must be, and how far ahead of the next person.
- **It needs that person's own typed yes.** The owner starts it, then the person reads what will be kept and agrees. Until they answer, only a yes, a no or a stop counts. The yes is for that alone, and does not let them type as the owner.
- **Only a list of numbers is kept, never a recording.** It belongs to the software that made it, so changing the software erases it and means starting again.
- **The record of actions says who was recognised, or nobody.** It never keeps how close a match was, or who it nearly was.
- **"Forget my voice" erases it in the same way as a memory,** from the database, its temporary files and the upgrade backup. If that fails, Mavis says so and tries again at every start. Mavis asks whose voice it is, because whoever types counts as the owner, and the owner can erase anyone's.

### The home

- **Every change ends in one of four ways:** done, never sent because it was refused or out of reach, failed, or sent but not confirmed. The last one is new, and the record of actions keeps it.
- **"Accepted" is not "done".** When Home Assistant reports success, that does not say the device changed. Mavis waits a short time for the device itself to change, and otherwise says it does not know.
- **Giving a light a brightness also turns it on, and 0 turns it off,** as [real lights do](https://www.home-assistant.io/actions/light.turn_on/). Today it stays off, and a [trial](model-trial.md#second-trial-before-releasing-030) showed that a language model does not learn to turn it on first. A routine taught before this keeps its promise to always do the same: it shows the new steps and asks for a yes before it runs again.
- **Nothing is tried again by itself.** The second try could undo what a person has just done.
- **If something changed since Mavis planned an action, it plans again,** and asks again if it needed a yes. A scene stops at the first failure and lists what was done and what was not.
- **The same tests run against both homes:** the simulator, and one that is slow, loses contact and gets changed by others.
- **The Home Assistant piece is tested with written messages only.** Connecting to a real one is Phase 6, when there is one to connect to.

### Speech software

- **It runs on the processor, not the graphics card,** which the language model needs.
- **A trial decides, as with the language model.** It measures speed, memory, heat and mistakes, with rests and a temperature limit. [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) goes first: one package under the Apache licence that turns speech into words, tells voices apart and speaks. Its files for this are about 25 to 130 MB each.
- **It is an optional install, downloaded only on purpose.** Mavis starts and works without it.
- **Mavis's voice is a mixture of ready-made voices,** not a copy of a person. The recipe is one small file in the project, so the voice stays the same on another computer. At least five people listen, and it is changed if most hear clearly a man or clearly a woman.
- **What it says should sound like Mavis too.** Asking the language model for a friendly tone once [caused a wrong change](model-trial.md#second-trial-before-releasing-030), so it is tried again here, and kept only if it causes none.

## Left for later

| What | Phase |
| --- | --- |
| Searching the internet. It needs a key or a server, which belong with the other secrets | 5 |
| Logins, so that everyone has a private screen and their own reminders | 5 |
| A dashboard in the browser | 5 |
| Connecting to a real Home Assistant, and to Matter devices through it | 6 |
| Listening for its name all the time | 6 |
| Deciding whether a recognised voice may do more, once it has been measured | 6 |

## Main risks

| Risk | How it is covered |
| --- | --- |
| An answer reaches the wrong question | Tests replace the question while the answer is on its way, for every kind of answer |
| Emergency stop loses a race | Tests hold one step half finished, stop, then check that no other step or save begins |
| A copied or recorded voice gets something private or risky | Tests play the owner's voice at a shared speaker and try every private, permanent and high-risk request |
| A deleted voice is still stored | Tests search the database, its temporary files and the backup, also after an interrupted erase |
| Mavis says "done" when it is not | The slow home accepts a command and never confirms it. The reply and the record must both say so |

## Sources

- Home Assistant: [commands and results](https://developers.home-assistant.io/docs/api/websocket/), [states and what "unavailable" means](https://www.home-assistant.io/docs/configuration/state_object/)
- Speech: [sherpa-onnx](https://k2-fsa.github.io/sherpa/onnx/), [Kokoro voices and their licence](https://huggingface.co/hexgrad/Kokoro-82M)
- Recognising a voice from a short recording: [ERes2NetV2, 2024](https://arxiv.org/abs/2406.02167)
