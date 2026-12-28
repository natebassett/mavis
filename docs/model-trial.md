# Language model trial

Can a small language model on an ordinary laptop understand Mavis's owner? Measured on 27 December 2026 for [#26](https://github.com/natebassett/mavis/issues/26).

**Yes, with the exact rules around it.** `qwen3.5:4b` more than doubled the messages Mavis understood, and made no wrong changes. `qwen3.5:2b` is too small: asked to turn a light off, it turned it on.

## Results

Each set-up was asked the same 40 messages from `trials/unseen.json` once. They include slang, spelling mistakes, unclear requests, and messages that should change nothing. They were kept apart from the 97 practice messages that Mavis was improved with, with one exception: the code reviewer read both sets, and warned against blocking a few ordinary words that they use. That may flatter the score slightly.

| | Phrases only | Phrases, then 4B | Phrases, then 2B |
| --- | --- | --- | --- |
| Right | 17 of 40 | **35 of 40** | 24 of 40 |
| Wrong changes | 0 | **0** | 2 |
| Usual time for an answer | instant | 1.2 to 1.5 seconds | 0.8 to 0.9 seconds |
| First answer, while the model loads | instant | about 7 seconds | about 5 seconds |
| Graphics memory | none | 2.8 GB | 2.1 GB |
| Disk space | none | 2.6 GB | 2.0 GB |

Laptop: RTX 3050 Ti with 4 GB of memory, 16 GB of main memory, Windows 11, Ollama 0.40.26. Both models were the text-only copies described below.

**What the 4B model got wrong**

- It twice said it could not do something that it can: "knock the living room lamp off" and "put the lamp in the lounge on full wack".
- It twice asked a question it did not need to.
- "Check if there's any movement" was refused, because Mavis's own rules took "if" for a condition. The rule was corrected after this score, and so was one promise that slipped past the honesty check. The score was not measured again, because these messages are no longer new to Mavis.

## Second trial: before releasing 0.3.0

Measured on 28 December 2026 with the 4B model.

**Phase 3 did not make it worse.** The same 40 messages gave 36 right, up from 35, and no wrong changes. The one that improved is the question about movement above.

**Telling it which lights are on did not help** ([#41](https://github.com/natebassett/mavis/issues/41)). The idea was to fix a light being set to 100% while it stays off. `trials/lights.json` has 18 new messages, each with some lights already on or off, and scores how bright the room is afterwards.

| | Not told | Told |
| --- | --- | --- |
| Right | **14 of 18** | 13 of 18 |
| Light was off and was needed | 2 of 6 | 1 of 6 |
| Everything else | 12 of 12 | 12 of 12 |
| Changes that left the room dark | 3 | 4 |

The model still chose a brightness for a light it had just been told was off. So this was left out, and Mavis keeps saying when a light is still off. Real lights turn on when they are given a brightness, so the better fix is an exact rule in the home itself, in Phase 4.

**Asking for a friendly tone was not worth the risk** ([#42](https://github.com/natebassett/mavis/issues/42)). One extra sentence about how to sound gave 37 of the 40 messages and the same 14 of 18 about lights. But on the practice messages it caused a new wrong change: "The coffee machine was left on last night" switched the machine off. So this was left out too.

## What it cannot do

- **40 messages is a small test.** No wrong changes here does not mean there never will be. On a practice message, it once dimmed a light to 1% instead of turning it off.
- **It does not know what is on or off.** Told "I can hardly see what I'm chopping", it set the kitchen light to 100% but left it switched off. Mavis did say so.
- **The rules that check it look for certain words,** so an unusual refusal can get past them. Unlocking the door always needs a typed "yes".

## Heat

Asking question after question overheated the laptop, and it switched itself off three times. Everyday use is far lighter: one message is a second or two of work, and a conversation of about ten stayed at or below 77 °C.

`trials/score.py` now rests between answers and stops at 80 °C. On this laptop, it can stop before the end of a set, so let the computer cool and do not raise the limit.

## Making it fit in 4 GB

The standard `qwen3.5:4b` can also read pictures, which takes memory Mavis does not need. Only half of it fitted on the graphics card, and answers took 2 to 5 seconds. A text-only copy fits completely. In PowerShell:

```powershell
ollama pull qwen3.5:4b
$model = ollama show --modelfile qwen3.5:4b | Select-String '^FROM' | Select-Object -First 1
"$model", 'TEMPLATE {{ .Prompt }}', 'RENDERER qwen3.5', 'PARSER qwen3.5', 'PARAMETER num_gpu 99' | Set-Content Modelfile
ollama create qwen3.5-text:4b -f Modelfile
```

Then set `LANGUAGE_MODEL=qwen3.5-text:4b` in `.env`. `num_gpu 99` puts the whole model on the graphics card, so leave it out if the card has less than 4 GB.

## For later phases

- **4B is the smallest size worth using.** A computer with a larger graphics card should try a larger model, which may need fewer rules.
- **Write new messages for the next trial.** Move `unseen.json` and `lights.json` into `practice.json` first, because they have now been used.
- **Change the instructions or the rules, then measure.** An attempt to make answers shorter and faster looked harmless, but caused three wrong changes on the practice messages.
