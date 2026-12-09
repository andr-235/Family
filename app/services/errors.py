class InvalidInvitationError(Exception):
    pass


class InvitationConflictError(Exception):
    pass


class InvalidPostError(Exception):
    pass


class PostNotFoundError(Exception):
    pass


class PostForbiddenError(Exception):
    pass


class OwnPostHeartError(Exception):
    pass


class PostAlreadyActiveError(Exception):
    pass


class PostRestoreExpiredError(Exception):
    pass


class AlbumAssignmentConflictError(Exception):
    pass


class AlbumCoverUnavailableError(Exception):
    pass


class AlbumNotFoundError(Exception):
    pass


class CommentNotFoundError(Exception):
    pass


class CommentForbiddenError(Exception):
    pass
