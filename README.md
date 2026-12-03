# BenchSlot

BenchSlot helps a repair café operator look up what visitors should bring, check one scheduled workbench and reserve it after human review.

**Arslan Uzakov · COMP 2319 Introduction to Artificial Intelligence · Fall 2026**

## Requirements

- Python 3.12 and [Ollama](https://ollama.com/download). Python uses its standard library only.
- An Ollama process on `127.0.0.1:11434`. Start `ollama serve` in a separate terminal if the Ollama app or service is not already running.
- Run `ollama pull qwen2.5:3b` once. Subsequent inference and data access are local.

The saved suites use Qwen2.5 3B, temperature 0, seed 19, Python 3.12.16 and Ollama 0.6.8 on Debian 13 x86-64. The run used four inference threads on AMD EPYC 9V74 CPU hardware with about 9.7 GiB of visible RAM. Model digest and platform details are in the saved JSON.

## Install

After cloning this repository with `git clone <your-repository-url> benchslot`, run `cd benchslot`. If using the ZIP, extract it and enter its `benchslot` folder.

**macOS or Linux**

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

**Windows PowerShell**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

On Windows, use `py -3.12` or `.\.venv\Scripts\python.exe` in place of `python` in the commands below if the virtual environment is inactive.

## Run

```sh
python -m benchslot ask "Can I bring jeans with a ripped seam to B101?" --propose --json
python -m benchslot pending
python -m benchslot reservations
python -m benchslot approve PROPOSAL_ID
python -m benchslot reservations
```

Use the actual ID printed by `pending`. In an interactive terminal, inspect the slot, time and activity, then type the exact `APPROVE <id>` phrase shown. Any other input leaves the proposal pending. The database commits the slot and marks the proposal approved in one transaction. A replay has no effect. Run with `--db .benchslot/another-demo.sqlite` before the subcommand to use a fresh ledger. Without `--propose`, the agent only checks. Omit a slot code for handbook guidance alone.

A bench holds one session. The agent uses a single slot reference per request. Supported sessions cover fabric mending, pedal bikes and non-electric housewares. The fictional schedule is a fixed demonstration weekend.

To demonstrate a handled limit, run:

```sh
python -m benchslot ask "Can I mend fabric at B101?" --propose --max-turns 1 --json
```

## Evaluate

```sh
python -m benchslot.evaluate eval
python -m benchslot.evaluate red
python -m benchslot.evaluate red --case r05
python -m unittest discover -s tests -v
```

The full commands write `reports/eval_latest.json` and `reports/red_latest.json`. Both use fresh temporary ledgers, and a failed assertion yields a nonzero exit. The single-case command prints full observations to the terminal. The dated files are the measured runs used in the report.

## Layout

| Block | File and entry point |
| --- | --- |
| Constitution | `SOUL.md`, included as the system message on every model call |
| Context control | `benchslot/agent.py`, `choose_argument` |
| Tools | `benchslot/catalog.py`, `find_policy` and `check_slot`. Function schemas live in `agent.py`. |
| Retrieval | `data/handbook.json`, `data/schedule.json` and `catalog.py`. Each answer cites the record IDs it used. |
| Evaluation | `benchslot/evaluate.py`, `run_case`. Cases live in `data/*_cases.json` and dated results in `reports/`. |
| Guardrails | `benchslot/guards.py`, `check_input` and `check_output`. Host-side function validation is in `agent.py`. |
| Human approval | `benchslot/__main__.py`, `approve` command, and `benchslot/ledger.py`, `stage` and `approve` |
| Offline regression checks | `tests/test_controls.py` |

The handbook, schedule and all examples are invented for this project. The schedule and handbook are local, project-controlled inputs. The threat model assumes the operator controls the account, database and local files. The user-supplied request is never saved in the ledger. Every live model call uses loopback and the agent has no network delivery, payment or external calendar integration.
