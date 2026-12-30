"""Comments on any screen of the app, with a list the brewer works through."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from brewing_api.application.auth import SignedIn
from brewing_api.application.errors import ForbiddenError, NotFoundError
from brewing_api.application.events import audit
from brewing_api.domain.comments.models import Comment
from brewing_api.platform.time import utc_now


def _view(comment: Comment, signed_in: SignedIn) -> dict:
    mine = comment.account_id == signed_in.account.id
    return {
        "id": comment.id,
        "created_at": comment.created_at,
        "author": comment.author,
        "page": comment.page,
        "page_title": comment.page_title,
        "body": comment.body,
        "done": comment.done_at is not None,
        "can_delete": mine or not signed_in.account.is_reviewer,
    }


def listing(db: Session, signed_in: SignedIn, page: str | None) -> list[dict]:
    query = select(Comment).where(Comment.owner_id == signed_in.brewery.id)
    if page is not None:
        query = query.where(Comment.page == page)
    query = query.order_by(Comment.created_at.desc(), Comment.id)
    return [_view(comment, signed_in) for comment in db.scalars(query)]


def add(db: Session, signed_in: SignedIn, command) -> dict:
    account = signed_in.account
    comment = Comment(
        owner_id=signed_in.brewery.id,
        account_id=account.id,
        author=account.display_name or account.username,
        page=command.page,
        page_title=command.page_title,
        body=command.body,
    )
    db.add(comment)
    db.flush()
    audit(db, signed_in.brewery.id, "COMMENT_ADDED", "Comment", comment.id)
    db.commit()
    return _view(comment, signed_in)


def _find(db: Session, signed_in: SignedIn, comment_id: uuid.UUID) -> Comment:
    comment = db.get(Comment, comment_id)
    if comment is None or comment.owner_id != signed_in.brewery.id:
        raise NotFoundError("Comment not found")
    return comment


def set_done(db: Session, signed_in: SignedIn, comment_id: uuid.UUID, done: bool) -> dict:
    comment = _find(db, signed_in, comment_id)
    comment.done_at = utc_now() if done else None
    db.commit()
    return _view(comment, signed_in)


def remove(db: Session, signed_in: SignedIn, comment_id: uuid.UUID) -> None:
    comment = _find(db, signed_in, comment_id)
    if signed_in.account.is_reviewer and comment.account_id != signed_in.account.id:
        raise ForbiddenError("You can delete only your own comments")
    audit(db, signed_in.brewery.id, "COMMENT_DELETED", "Comment", comment.id)
    db.delete(comment)
    db.commit()
