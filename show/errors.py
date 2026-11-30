class BusinessError(Exception):
    """A request rejected by an application rule."""

    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message

    def payload(self) -> dict:
        return {'error': self.code, 'message': self.message}
