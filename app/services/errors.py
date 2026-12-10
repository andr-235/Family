class InvalidCredentialsError(Exception):
    pass


class LoginRateLimitError(Exception):
    def __init__(self, retry_after: int) -> None:
        super().__init__()
        self.retry_after = retry_after


class InvalidSessionError(Exception):
    pass


class WrongCurrentPasswordError(Exception):
    pass


class InvalidInvitationError(Exception):
    pass


class InvitationConflictError(Exception):
    pass


class InvitationSlotTakenError(InvitationConflictError):
    pass


class InvalidPostError(Exception):
    pass


class PostNotFoundError(Exception):
    pass


class PostForbiddenError(Exception):
    pass


class OwnPostLikeError(Exception):
    pass


class AlbumCoverUnavailableError(Exception):
    pass


class AlbumNotFoundError(Exception):
    pass


class CommentNotFoundError(Exception):
    pass


class CommentForbiddenError(Exception):
    pass


class ArchiveLimitError(Exception):
    pass


class EmptyAlbumError(Exception):
    pass


class InvalidChatMessageError(Exception):
    pass


class ChatMessageNotFoundError(Exception):
    pass


class ChatMessageForbiddenError(Exception):
    pass


class ChatMessageConflictError(Exception):
    pass
