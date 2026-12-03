"""CLI for the CK-NEXUS evidence-gated evolution controller."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from creator_app.evolution import EvolutionController, EvolutionError

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create", help="create a governed evolution run")
    create.add_argument("--title", required=True)
    create.add_argument("--objective", required=True)
    create.add_argument("--source-sha", required=True)
    record = commands.add_parser("record", help="record evidence for the current stage")
    record.add_argument("--run-id", required=True)
    record.add_argument("--stage", required=True)
    record.add_argument("--evidence", required=True)
    advance = commands.add_parser("advance", help="advance only when current evidence is valid")
    advance.add_argument("--run-id", required=True)
    status = commands.add_parser("status", help="show a run")
    status.add_argument("--run-id", required=True)
    args = parser.parse_args()
    controller = EvolutionController(ROOT)
    try:
        if args.command == "create":
            result = controller.create(
                title=args.title, objective=args.objective, source_sha=args.source_sha
            )
        elif args.command == "record":
            result = controller.record_evidence(args.run_id, args.stage, args.evidence)
        elif args.command == "advance":
            result = controller.advance(args.run_id)
        else:
            result = controller.status(args.run_id)
    except EvolutionError as exc:
        parser.exit(2, f"evolution_controller: {exc}\n")
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
