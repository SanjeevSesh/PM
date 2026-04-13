from fastapi import Header, HTTPException, status

MVP_USERNAME = "user"
MVP_PASSWORD = "password"


def require_mvp_user(
    x_username: str | None = Header(default=None),
    x_password: str | None = Header(default=None),
) -> str:
    if x_username != MVP_USERNAME or x_password != MVP_PASSWORD:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unauthorized",
        )
    return x_username
