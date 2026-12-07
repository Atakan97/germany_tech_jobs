"""Count every model attempt, including a validation retry."""


class RequestLimitReached(RuntimeError):
    def __init__(self, message, retry_at=None, limit_type=None):
        super().__init__(message)
        self.retry_at = retry_at
        self.limit_type = limit_type


class RequestBudget:
    def __init__(self, max_requests: int):
        if max_requests < 0:
            raise ValueError("max_requests cannot be negative.")
        self.max_requests = max_requests
        self.requests_used = 0

    def check_available(self) -> None:
        if self.requests_used >= self.max_requests:
            raise RequestLimitReached("The model request limit was reached. Continue the pending jobs later.")

    def reserve_request(self) -> None:
        self.check_available()
        self.requests_used += 1
