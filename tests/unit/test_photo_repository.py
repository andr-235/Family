from unittest import IsolatedAsyncioTestCase
from unittest.mock import create_autospec
from uuid import UUID

from sqlalchemy.dialects import postgresql
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.post_photo import PostPhoto
from app.repositories.photos import PhotosRepository


class PhotoRepositoryTest(IsolatedAsyncioTestCase):
    async def test_hashes_are_written_in_one_sorted_conditional_batch(self) -> None:
        session = create_autospec(AsyncSession, instance=True)
        repo = PhotosRepository(session)
        first, second = UUID(int=1), UUID(int=2)

        await repo.save_photo_digests({second: "b" * 64, first: "a" * 64})

        session.execute.assert_awaited_once()
        statement, parameters = session.execute.await_args.args
        self.assertIs(statement.table, PostPhoto.__table__)
        self.assertEqual(
            parameters,
            [
                {"photo_id": first, "digest": "a" * 64},
                {"photo_id": second, "digest": "b" * 64},
            ],
        )
        compiled = statement.compile(dialect=postgresql.dialect())
        sql = str(compiled)
        self.assertIn("SET sha256=%(digest)s", sql)
        self.assertIn("post_photos.id = %(photo_id)s", sql)
        self.assertIn("post_photos.sha256 IS NULL", sql)

    async def test_empty_batch_does_not_execute(self) -> None:
        session = create_autospec(AsyncSession, instance=True)
        await PhotosRepository(session).save_photo_digests({})
        session.execute.assert_not_awaited()
