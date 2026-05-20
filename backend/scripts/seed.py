"""Populate the database with sample folders and studies for development."""

import asyncio
import uuid
from datetime import UTC, datetime

from sqlalchemy import select

from app.chat import models as _chat_models  # noqa: F401  register SA relationships
from app.core.database import async_session
from app.folders.models import Folder
from app.studies.models import Study
from scripts.seed_data import FOLDER_TREE, STUDIES_BY_FOLDER


async def seed_folders(session) -> dict[str, uuid.UUID]:
    """Create folder hierarchy from FOLDER_TREE. Returns name→UUID mapping."""
    folder_map: dict[str, uuid.UUID] = {}
    created = 0

    async def _create_tree(tree: dict, parent_id: uuid.UUID | None) -> None:
        nonlocal created
        for name, children in tree.items():
            parent_filter = Folder.parent_id == parent_id if parent_id else Folder.parent_id.is_(None)
            stmt = select(Folder).where(Folder.name == name, parent_filter)
            result = await session.execute(stmt)
            folder = result.scalar_one_or_none()

            if folder is None:
                folder = Folder(name=name, parent_id=parent_id)
                session.add(folder)
                await session.flush()
                created += 1
                print(f"  + Folder: {name}")

            folder_map[name] = folder.id

            if isinstance(children, dict):
                await _create_tree(children, folder.id)
            elif isinstance(children, list):
                for child_name in children:
                    await _create_tree({child_name: {}}, folder.id)

    await _create_tree(FOLDER_TREE, None)
    print(f"  Folders: {created} created, {len(folder_map) - created} already existed")
    return folder_map


async def seed_studies(session, folder_map: dict[str, uuid.UUID]) -> None:
    """Create sample studies in leaf folders from STUDIES_BY_FOLDER."""
    created = 0
    skipped = 0

    for folder_name, studies in STUDIES_BY_FOLDER.items():
        folder_id = folder_map.get(folder_name)
        if folder_id is None:
            print(f"  ! Folder '{folder_name}' not found in folder_map, skipping")
            continue

        for study_data in studies:
            stmt = select(Study).where(
                Study.title == study_data["title"],
                Study.folder_id == folder_id,
            )
            result = await session.execute(stmt)
            existing = result.scalar_one_or_none()

            if existing is not None:
                skipped += 1
                continue

            study = Study(
                folder_id=folder_id,
                title=study_data["title"],
                summary=study_data["summary"],
                status="ready",
                language=study_data["language"],
                source_filename=study_data["source_filename"],
                source_file_url=study_data["source_file_url"],
                total_slides=study_data["total_slides"],
                blocks=study_data["blocks"],
                generated_at=datetime.now(UTC).replace(tzinfo=None),
            )
            session.add(study)
            created += 1
            print(f"  + Study: {study_data['title']}")

    await session.flush()
    print(f"  Studies: {created} created, {skipped} already existed")


async def main() -> None:
    print("Seeding database...")
    async with async_session() as session:
        folder_map = await seed_folders(session)
        await seed_studies(session, folder_map)
        await session.commit()
    print("Done!")


if __name__ == "__main__":
    asyncio.run(main())
