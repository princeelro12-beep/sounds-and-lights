#!/usr/bin/env python
"""Database import script for Force Dynamic Pro.

Usage:
    python import_db.py              # Import seed data (idempotent)
    python import_db.py --reset      # Drop tables and re-import
    python import_db.py --schema     # Only create schema, no data
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from app.core.database import Base, engine, init_db, session_scope
from app.seed.seed_data import seed_database


def import_database(reset: bool = False, schema_only: bool = False) -> int:
    """Import database schema and/or seed data."""
    if reset:
        print("Dropping all tables...")
        Base.metadata.drop_all(bind=engine)
        print("Tables dropped.")

    print("Creating schema...")
    init_db()
    print("Schema ready.")

    if schema_only:
        return 0

    print("Importing seed data...")
    with session_scope() as session:
        result = seed_database(session)
    
    if "skipped" in result:
        print("Data already exists, skipping import.")
    else:
        print(f"Imported: {result['equipment']} equipment, "
              f"{result['packages']} packages, "
              f"{result['promos']} promo codes")
    
    return 0


def main():
    parser = argparse.ArgumentParser(description="Import Force Dynamic Pro database")
    parser.add_argument(
        "--reset", 
        action="store_true", 
        help="Drop all tables before importing"
    )
    parser.add_argument(
        "--schema", 
        action="store_true", 
        help="Only create schema, do not import seed data"
    )
    args = parser.parse_args()

    try:
        return import_database(reset=args.reset, schema_only=args.schema)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())