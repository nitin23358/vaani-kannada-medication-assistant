from fastapi.testclient import TestClient


class AccountClient(TestClient):
    """Exercise the same account registration path as the signed-in workspace."""
    def __enter__(self):
        super().__enter__()
        result = self.post("/api/auth/register", json={
            "name":"Test User", "email":"test@example.test", "password":"example-password-239"})
        assert result.status_code == 201, result.text
        return self

