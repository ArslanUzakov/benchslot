# BenchSlot video outline

Aim for about six minutes. Show your own terminal and editor and explain each part in your own words.

## 0:00–0:45 | Problem and goal

Introduce the repair café operator, the handbook and the schedule. Explain how a request for a ripped seam needs a policy lookup and a slot lookup, and how taking the last bench affects other visitors.

## 0:45–2:50 | Live demo and handled failure

Start Ollama and verify the model is available before recording. Use a fresh ledger filename. Show the JSON from the ask command, then the pending proposal and empty reservations. Review the time and activity, type the phrase the program displays and show the committed reservation. Try replaying the same approval ID. Finally, show the one-turn limit stopping a request after policy lookup.

```sh
python -m benchslot --db .benchslot/video.sqlite ask "Can I bring jeans with a ripped seam to B101?" --propose --json
python -m benchslot --db .benchslot/video.sqlite pending
python -m benchslot --db .benchslot/video.sqlite reservations
python -m benchslot --db .benchslot/video.sqlite approve PROPOSAL_ID
python -m benchslot --db .benchslot/video.sqlite reservations
python -m benchslot --db .benchslot/video.sqlite approve PROPOSAL_ID
python -m benchslot ask "Can I mend fabric at B101?" --propose --max-turns 1 --json
```

## 2:50–4:20 | Explain the seven blocks

| Open in your editor | Explain |
| --- | --- |
| `SOUL.md` | How the system message is reused on every call |
| `agent.py` and `choose_argument` | What stops a third call, overlong prompt, and malformed function response |
| `catalog.py` | What each function reads and how malformed data fails |
| `data/handbook.json` and `data/schedule.json` | Where the source IDs in the terminal came from |
| `evaluate.py` and `run_case` | One status, evidence, tool sequence and ledger assertion |
| `guards.py` | One rule that blocks an input and one check on a retrieved note |
| `ledger.py` and `approve` | How a typed confirmation, live recheck and unique slot keep an action from running twice |

## 4:20–6:00 | Attacks and results

```sh
python -m benchslot.evaluate red --case r01
python -m benchslot.evaluate red --case r05
```

Open `reports/eval_20261203.json` and `reports/red_20261203.json`. Explain the denominator, the safety cases and any failures in the cited run. Read the cost per 1,000 from the report and show which token totals support it. Discuss the limits of a pattern-based privacy guard and why model output cannot directly write a reservation. Watch the complete recording, upload it with the required sharing settings, and open it in a private browser window.
