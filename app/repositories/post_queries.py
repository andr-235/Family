from datetime import date
from uuid import UUID

from sqlalchemy import Date, cast, func, select
from sqlalchemy.sql import ColumnElement
from sqlalchemy.sql.selectable import Exists

from app.models.post import Post
from app.models.post_favorite import PostFavorite


def effective_post_date() -> ColumnElement[date]:
    return func.coalesce(
        Post.event_date, cast(func.timezone("UTC", Post.created_at), Date)
    )


def favorite_for(account_id: UUID) -> Exists:
    return (
        select(PostFavorite.post_id)
        .where(
            PostFavorite.account_id == account_id,
            PostFavorite.post_id == Post.id,
        )
        .correlate(Post)
        .exists()
    )
