"""Errors shared by the repositories, the service and the routes."""


class LibraryError(Exception):
    """A library rule was broken. The message is shown to the user."""


class NotFoundError(LibraryError):
    """The requested record does not exist."""


class DuplicateError(Exception):
    """A repository refused a record because a unique value is already used."""


class InUseError(Exception):
    """A repository refused a delete because loans still refer to the record."""


class StorageUnavailableError(Exception):
    """The data storage cannot be reached."""
