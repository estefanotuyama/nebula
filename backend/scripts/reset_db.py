"""Drop and recreate the dev database and clear the assets directory (§4.8 M5).

Terminates other connections, drops and recreates the application database from the maintenance
'postgres' database, then empties ASSETS_DIR. The Makefile runs alembic upgrade head afterward, so
this script never touches migrations. Dev-only: it destroys all local study data by design.

Usage: uv run python scripts/reset_db.py   (make reset-db wraps this + migrate)
"""

import asyncio
import shutil
import sys
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import settings


def _split_database_url(url: str) -> tuple[str, str]:
    parts = urlsplit(url)
    database = parts.path.lstrip("/")
    maintenance = urlunsplit(parts._replace(path="/postgres"))
    return maintenance, database


async def _recreate_database() -> str:
    maintenance_url, database = _split_database_url(settings.database_url)
    engine = create_async_engine(maintenance_url, isolation_level="AUTOCOMMIT")
    try:
        async with engine.connect() as connection:
            await connection.execute(
                text(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname = :name AND pid <> pg_backend_pid()"
                ),
                {"name": database},
            )
            await connection.execute(text(f'DROP DATABASE IF EXISTS "{database}"'))
            await connection.execute(text(f'CREATE DATABASE "{database}"'))
    finally:
        await engine.dispose()
    return database


def _clear_assets() -> Path:
    assets = Path(settings.assets_dir)
    if assets.exists():
        shutil.rmtree(assets)
    assets.mkdir(parents=True, exist_ok=True)
    return assets


def main() -> None:
    database = asyncio.run(_recreate_database())
    assets = _clear_assets()
    sys.stdout.write(f"Recreated database '{database}' and cleared assets at '{assets}'.\n")


if __name__ == "__main__":
    main()
