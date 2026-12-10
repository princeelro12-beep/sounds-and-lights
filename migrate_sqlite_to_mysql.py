#!/usr/bin/env python
"""Migrate SQLite database to MySQL.

Usage:
    # Set MySQL connection in .env or export DATABASE_URL
    # DATABASE_URL=mysql+pymysql://user:pass@localhost/fdpro
    
    python migrate_sqlite_to_mysql.py           # Migrate all data
    python migrate_sqlite_to_mysql.py --dry-run # Preview what would be migrated
"""

import os
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

from sqlalchemy import create_engine, inspect, MetaData, Table
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.sql import text

# Load .env
from dotenv import load_dotenv
load_dotenv()

# Import models to register them
from app import models  # noqa: F401
from app.core.database import Base

SQLITE_URL = "sqlite:///./force_dynamic.db"
MYSQL_URL = os.getenv("DATABASE_URL", "").replace("sqlite://", "mysql+pymysql://")

if not MYSQL_URL or MYSQL_URL.startswith("sqlite"):
    print("ERROR: Set DATABASE_URL environment variable to MySQL connection string")
    print("Example: export DATABASE_URL=mysql+pymysql://user:pass@localhost/fdpro")
    print("Or update .env file with: DATABASE_URL=mysql+pymysql://user:pass@localhost/fdpro")
    sys.exit(1)


def get_table_order(engine) -> list[str]:
    """Get tables in dependency order (parents before children)."""
    inspector = inspect(engine)
    tables = inspector.get_table_names()
    
    # Build dependency graph
    deps = {}
    for table in tables:
        fks = inspector.get_foreign_keys(table)
        deps[table] = [fk['referred_table'] for fk in fks]
    
    # Topological sort
    result = []
    visited = set()
    
    def visit(table):
        if table in visited:
            return
        visited.add(table)
        for dep in deps.get(table, []):
            if dep in tables:
                visit(dep)
        result.append(table)
    
    for table in tables:
        visit(table)
    
    return result


def migrate_table(sqlite_session: Session, mysql_session: Session, table: Table, dry_run: bool = False) -> int:
    """Migrate a single table from SQLite to MySQL."""
    # Get all rows from SQLite
    rows = sqlite_session.execute(text(f"SELECT * FROM {table.name}")).fetchall()
    
    if not rows:
        return 0
    
    # Get column names
    columns = [c.name for c in table.columns]
    
    if dry_run:
        print(f"  [DRY RUN] {table.name}: {len(rows)} rows")
        return len(rows)
    
    # Build insert statement
    placeholders = ", ".join([f":{c}" for c in columns])
    cols_str = ", ".join(columns)
    insert_sql = f"INSERT INTO {table.name} ({cols_str}) VALUES ({placeholders})"
    
    # Insert into MySQL
    for row in rows:
        data = dict(zip(columns, row))
        try:
            mysql_session.execute(text(insert_sql), data)
        except Exception as e:
            print(f"    Error inserting into {table.name}: {e}")
            print(f"    Data: {data}")
            raise
    
    return len(rows)


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Migrate SQLite to MySQL")
    parser.add_argument("--dry-run", action="store_true", help="Preview migration without writing")
    parser.add_argument("--sqlite-url", default=SQLITE_URL, help="SQLite connection URL")
    args = parser.parse_args()
    
    print(f"Source: {args.sqlite_url}")
    print(f"Target: {MYSQL_URL}")
    print()
    
    # Create engines
    sqlite_engine = create_engine(args.sqlite_url)
    mysql_engine = create_engine(MYSQL_URL, echo=False)
    
    # Create MySQL schema
    print("Creating MySQL schema...")
    Base.metadata.create_all(bind=mysql_engine)
    print("Schema created.")
    print()
    
    # Get table order
    table_names = get_table_order(sqlite_engine)
    print(f"Tables to migrate (in order): {', '.join(table_names)}")
    print()
    
    # Reflect tables
    sqlite_metadata = MetaData()
    sqlite_metadata.reflect(bind=sqlite_engine)
    
    mysql_metadata = MetaData()
    mysql_metadata.reflect(bind=mysql_engine)
    
    total_rows = 0
    
    with sessionmaker(bind=sqlite_engine)() as sqlite_session, \
         sessionmaker(bind=mysql_engine)() as mysql_session:
        
        for table_name in table_names:
            if table_name not in sqlite_metadata.tables:
                continue
            
            table = sqlite_metadata.tables[table_name]
            print(f"Migrating {table_name}...")
            
            try:
                count = migrate_table(sqlite_session, mysql_session, table, args.dry_run)
                total_rows += count
                if count > 0 and not args.dry_run:
                    mysql_session.commit()
                    print(f"  Migrated {count} rows")
                elif count > 0:
                    print(f"  Would migrate {count} rows")
            except Exception as e:
                print(f"  ERROR: {e}")
                if not args.dry_run:
                    mysql_session.rollback()
                raise
    
    print()
    if args.dry_run:
        print(f"DRY RUN COMPLETE - would migrate {total_rows} total rows")
    else:
        print(f"MIGRATION COMPLETE - migrated {total_rows} total rows")


if __name__ == "__main__":
    main()