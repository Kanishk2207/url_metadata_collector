class AppError(Exception):
    """Base exception for the application."""

    def __init__(self, message: str = "An unexpected error occurred") -> None:
        self.message = message
        super().__init__(self.message)


class URLValidationError(AppError):
    """Raised when a URL fails validation or normalization."""

    def __init__(self, message: str = "Invalid URL provided") -> None:
        super().__init__(message)


class URLFetchError(AppError):
    """Raised when fetching a URL's content fails."""

    def __init__(self, url: str, reason: str = "Failed to fetch URL") -> None:
        self.url = url
        super().__init__(f"{reason}: {url}")


class DatabaseError(AppError):
    """Raised when a database operation fails."""

    def __init__(self, message: str = "Database operation failed") -> None:
        super().__init__(message)


class DatabaseConnectionError(DatabaseError):
    """Raised when the database connection cannot be established."""

    def __init__(self, message: str = "Could not connect to the database") -> None:
        super().__init__(message)
