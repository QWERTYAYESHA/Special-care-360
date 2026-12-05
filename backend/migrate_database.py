"""Copy every Firestore document from one database to another in this project.

Used for the move from `(default)` (nam5, United States) to the named database
`care360-doha` (me-central1, Doha). Firestore cannot change a database's
location, so the data is copied, the apps are pointed at the new database
(FIRESTORE_DATABASE / NEXT_PUBLIC_FIRESTORE_DATABASE), and the old one is kept
read-only for a week before it is deleted.

    python migrate_database.py                       # dry run: counts only
    python migrate_database.py --apply               # copy, then verify
    python migrate_database.py --verify              # compare counts only
    python migrate_database.py --source "(default)" --target care360-doha

Every document is copied at the same path, including subcollections
(`students/{id}/medicalProfile/main`) and documents that exist only as a
parent of a subcollection. Writes overwrite, so a rerun is safe. Field values
keep their types (timestamps, numbers, nested maps); document references are
rewritten to point at the target database.

Stop writes to the source first (deploy the app against the target, or do it
in a quiet window), or anything written during the copy is left behind. A
rerun with --apply picks such documents up.

Firebase Authentication is project-wide and needs no migration.
"""
import argparse
import sys
from collections import Counter

from firebase_admin import firestore
from google.cloud.firestore_v1 import DocumentReference

from firebase_admin_init import get_app, init_firebase, is_placeholder_mode

BATCH = 400


def walk(collection):
    """Yield (ref, data) for every document under a collection, depth first.

    `list_documents` also returns "missing" parents that only hold
    subcollections; their data is None.
    """
    refs = list(collection.list_documents(page_size=300))
    snaps = {}
    for i in range(0, len(refs), 100):
        for snap in collection._client.get_all(refs[i:i + 100]):
            snaps[snap.reference.path] = snap
    for ref in refs:
        snap = snaps.get(ref.path)
        yield ref, (snap.to_dict() if snap is not None and snap.exists else None)
        for sub in ref.collections():
            yield from walk(sub)


def all_documents(db):
    for collection in db.collections():
        yield from walk(collection)


def rebase(value, target):
    """Point document references at the target database; leave the rest as is."""
    if isinstance(value, DocumentReference):
        return target.document(value.path)
    if isinstance(value, dict):
        return {k: rebase(v, target) for k, v in value.items()}
    if isinstance(value, list):
        return [rebase(v, target) for v in value]
    return value


def top(path):
    """Count key: the collection path with document ids removed."""
    parts = path.split("/")
    return "/".join(parts[0::2])


def count(db):
    counts = Counter()
    for ref, data in all_documents(db):
        if data is not None:
            counts[top(ref.path)] += 1
    return counts


def report(source_counts, target_counts=None):
    width = max([len(k) for k in source_counts] + [10])
    ok = True
    for key in sorted(set(source_counts) | set(target_counts or {})):
        s = source_counts.get(key, 0)
        if target_counts is None:
            print(f"  {key:<{width}}  {s:>6}")
            continue
        t = target_counts.get(key, 0)
        mark = "ok" if s == t else "MISMATCH"
        ok &= s == t
        print(f"  {key:<{width}}  {s:>6}  {t:>6}  {mark}")
    return ok


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", default="(default)")
    parser.add_argument("--target", default="care360-doha")
    parser.add_argument("--apply", action="store_true", help="copy the documents (default: dry run)")
    parser.add_argument("--verify", action="store_true", help="only compare document counts")
    args = parser.parse_args()
    if args.source == args.target:
        sys.exit("Source and target are the same database.")

    init_firebase()
    if is_placeholder_mode():
        sys.exit("serviceAccountKey.json is required; the mock store cannot be migrated.")
    app = get_app()
    source = firestore.client(app=app, database_id=args.source)
    target = firestore.client(app=app, database_id=args.target)
    print(f"Source: {args.source}   Target: {args.target}")

    if args.verify:
        print(f"  {'collection':<10}  source  target")
        ok = report(count(source), count(target))
        sys.exit(0 if ok else 1)

    if not args.apply:
        print("Dry run: documents that would be copied")
        counts = count(source)
        report(counts)
        print(f"Total: {sum(counts.values())}. Run with --apply to copy.")
        return

    batch, pending, copied = target.batch(), 0, 0
    for ref, data in all_documents(source):
        if data is None:
            continue  # parent placeholder; its subcollection documents are copied
        batch.set(target.document(ref.path), rebase(data, target))
        pending += 1
        if pending == BATCH:
            batch.commit()
            copied += pending
            print(f"  copied {copied}")
            batch, pending = target.batch(), 0
    if pending:
        batch.commit()
        copied += pending
    print(f"Copied {copied} documents. Verifying counts:")
    ok = report(count(source), count(target))
    print("Counts match." if ok else "Counts differ: rerun with --apply after stopping writes to the source.")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
