"""CLI for the CK-NEXUS evidence-gated evolution controller."""
from __future__ import annotations

import argparse
import json
import os
import sys

from creator_app.evolution import EvolutionController, EvolutionError


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create", help="create a governed evolution run")
    create.add_argument("--title", required=True)
    create.add_argument("--objective", required=True)
    create.add_argument("--source-sha", required=True)
    create.add_argument(
        "--creator-token",
        default=os.environ.get("CKNEXUS_EVOLUTION_CREATOR_TOKEN"),
    )
    record = commands.add_parser("record", help="record JSON evidence for the current stage")
    record.add_argument("--run-id", required=True)
    record.add_argument("--stage", required=True)
    record.add_argument(
        "--evidence-json",
        help="JSON object; if omitted, read the JSON object from standard input",
    )
    advance = commands.add_parser("advance", help="advance only when current evidence is valid")
    advance.add_argument("--run-id", required=True)
    status = commands.add_parser("status", help="show a run")
    status.add_argument("--run-id", required=True)
    args = parser.parse_args()
    controller = EvolutionController()
    try:
        if args.command == "create":
            result = controller.create(
                title=args.title,
                objective=args.objective,
                source_sha=args.source_sha,
                creator_token=args.creator_token,
            )
        elif args.command == "record":
            raw = args.evidence_json if args.evidence_json is not None else sys.stdin.read()
            payload = json.loads(raw)
            result = controller.record_evidence(args.run_id, args.stage, payload)
        elif args.command == "advance":
            result = controller.advance(args.run_id)
        else:
            result = controller.status(args.run_id)
    except (EvolutionError, json.JSONDecodeError) as exc:
        parser.exit(2, f"evolution_controller: {exc}\n")
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
