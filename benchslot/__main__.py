"""Interactive CLI for requests and authenticated-by-local-operator approval."""
import argparse
import json
import sqlite3
import sys
from pathlib import Path

from .agent import MAX_TURNS, as_json, request
from .catalog import DATA, ToolError
from .ledger import ApprovalError, approve, pending, snapshot


def main():
    parser = argparse.ArgumentParser(description="BenchSlot repair café assistant")
    parser.add_argument("--db", type=Path, default=Path(".benchslot/ledger.sqlite"))
    commands = parser.add_subparsers(dest="command", required=True)
    ask = commands.add_parser("ask", help="Check the handbook and one slot")
    ask.add_argument("text")
    ask.add_argument("--propose", action="store_true", help="Stage a reservation for review")
    ask.add_argument("--max-turns", type=int, choices=range(MAX_TURNS + 1), default=MAX_TURNS)
    ask.add_argument("--json", action="store_true")
    commands.add_parser("pending", help="List pending proposals")
    commands.add_parser("reservations", help="List committed reservations")
    approval = commands.add_parser("approve", help="Review and confirm one exact proposal")
    approval.add_argument("id")
    args = parser.parse_args()
    try:
        args.db.parent.mkdir(parents=True, exist_ok=True)
        if args.command == "ask":
            result = request(args.text, args.db, propose=args.propose, max_turns=args.max_turns)
            if args.json:
                print(as_json(result))
            else:
                print(result.message)
                if result.proposal_id:
                    print(f"Proposal ID: {result.proposal_id}")
            return 2 if result.status in {"error", "blocked", "budget"} else 0
        if args.command == "approve":
            row = pending(args.db, args.id)
            print(f"Review {row['slot']} ({row['label']}) for {row['activity']}.")
            if not sys.stdin.isatty():
                raise ApprovalError("Open an interactive terminal to approve a proposal.")
            confirmation = input(f"Type APPROVE {args.id} to claim this slot: ")
            if approve(args.db, DATA, args.id, confirmation):
                print("Reservation committed.")
                return 0
            raise ApprovalError("Proposal is stale. No reservation was made.")
        state = snapshot(args.db)
        rows = state["reservations"] if args.command == "reservations" else [
            row for row in state["proposals"] if row["status"] == "pending"
        ]
        print(json.dumps(rows, indent=2))
        return 0
    except (ApprovalError, ToolError) as exc:
        print(str(exc), file=sys.stderr)
    except (OSError, sqlite3.Error, EOFError, KeyboardInterrupt):
        print("The local operation did not finish.", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
