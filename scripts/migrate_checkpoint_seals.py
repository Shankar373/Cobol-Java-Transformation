"""Migrate checkpoint seals from an unkeyed SHA-256 to an HMAC under ``SYSTEMAOPS_STORE_KEY``.

Production requires the store key (D4), so a store written before the key was
configured holds checkpoints the product refuses once the key is set.  This
tool upgrades them one at a time, only after the whole checkpoint has verified
against its recorded hashes; anything it cannot prove is refused and left
byte-for-byte untouched.

Run from the repository root (the key must be exported first)::

    export SYSTEMAOPS_STORE_KEY=...            # the production key
    python scripts/migrate_checkpoint_seals.py --store /app/workspaces/discovery/store
    python scripts/migrate_checkpoint_seals.py --store ... --apply

Without ``--apply`` nothing is written: every checkpoint is reported
``would-migrate`` (verified), ``already-keyed`` or ``refused``.  ``--apply``
performs the upgrade atomically, re-verifies each result under the key and
restores the original bytes if that check fails.

Exit status: 0 when nothing is refused, 1 when any checkpoint is refused (the
store must then be repaired or the application re-ingested), 2 for a usage or
configuration problem (no key, not a store).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from enterprise.discovery.checkpoint_core import KEY_ENV, store_key  # noqa: E402
from enterprise.discovery.checkpoint_migrate import (  # noqa: E402
    REFUSED,
    migrate_store_seals,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Upgrade unkeyed checkpoint seals to HMAC-SHA256 (dry run by default)."
    )
    parser.add_argument(
        "--store",
        required=True,
        metavar="PATH",
        help="The checkpoint store: the directory that contains checkpoints/ "
        "(in production <CONTROL_PLANE_WORKSPACE_DIR>/discovery/store).",
    )
    parser.add_argument(
        "--checkpoint",
        action="append",
        default=None,
        metavar="CP-id",
        help="Migrate only this checkpoint id (repeatable). Default: every checkpoint.",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Write the new seal (default: verify and report only).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if store_key() is None:
        print(f"REFUSED: {KEY_ENV} is not set; there is no key to migrate to", file=sys.stderr)
        return 2
    store = Path(args.store)
    if not (store / "checkpoints").is_dir():
        print(f"REFUSED: {store} has no checkpoints/ directory; not a checkpoint store", file=sys.stderr)
        return 2
    try:
        results = migrate_store_seals(store, apply=args.apply)
    except FileNotFoundError as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2
    if args.checkpoint:
        wanted = set(args.checkpoint)
        unknown = wanted - {r.checkpoint_id for r in results}
        if unknown:
            print(f"REFUSED: not in this store: {', '.join(sorted(unknown))}", file=sys.stderr)
            return 2
        results = [r for r in results if r.checkpoint_id in wanted]
    if not results:
        print("no checkpoints in this store")
        return 0
    width = max(len(r.status) for r in results)
    for result in results:
        print(f"{result.checkpoint_id}  {result.status:<{width}}  {result.detail}")
    refused = sum(1 for r in results if r.status == REFUSED)
    mode = "applied" if args.apply else "dry run, nothing written"
    print(
        f"{len(results)} checkpoint(s): "
        f"{sum(1 for r in results if r.status == 'migrated')} migrated, "
        f"{sum(1 for r in results if r.status == 'would-migrate')} awaiting --apply, "
        f"{sum(1 for r in results if r.status == 'already-keyed')} already keyed, "
        f"{refused} refused ({mode})"
    )
    return 1 if refused else 0


if __name__ == "__main__":
    raise SystemExit(main())
