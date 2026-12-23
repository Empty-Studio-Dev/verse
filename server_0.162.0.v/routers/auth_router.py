from html import escape
from urllib.parse import quote

from fastapi import Depends, HTTPException, status, APIRouter, Query
from fastapi.responses import HTMLResponse
from fastapi.security import OAuth2PasswordRequestForm
from database.database import get_db
from sqlalchemy.orm import Session
from models import User
from core import verify, create_access_token

router = APIRouter(
    tags=["Authentication"]
)

@router.post("/login", status_code=status.HTTP_200_OK)
async def login(user_credentials: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):

    user = db.query(User).filter(User.email == user_credentials.username).first()

    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"User not found")

    verified = verify(user_credentials.password, user.password)

    if not verified:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=f"Incorrect password")

    access_token = create_access_token(data={"user_id": user.user_id})

    return {"message": "Login successful", "access_token": access_token, "token_type": "bearer"}

APP_SCHEME = "verse"

RESET_PAGE = """<!doctype html>
<html lang="ru">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="robots" content="noindex">
  <title>Сброс пароля. Verse</title>
  <style>
    :root { color-scheme: light dark; }
    body { font-family: -apple-system, system-ui, sans-serif; margin: 0; min-height: 100vh;
           display: flex; align-items: center; justify-content: center; padding: 24px; box-sizing: border-box; }
    main { max-width: 420px; text-align: center; }
    h1 { font-size: 28px; margin: 0 0 12px; }
    p { font-size: 17px; line-height: 1.4; margin: 0 0 24px; }
    .btn { display: block; padding: 16px; border-radius: 16px; background: #000; color: #fff;
           text-decoration: none; font-weight: 600; box-shadow: 0 8px 14px rgba(0,0,0,.18); }
    .hint { font-size: 14px; opacity: .7; margin-top: 24px; }
    @media (prefers-color-scheme: dark) { .btn { background: #fff; color: #000; } }
  </style>
</head>
<body>
  <main>
    <h1>Сброс пароля</h1>
    <p>Нажмите кнопку, чтобы открыть приложение Verse и задать новый пароль.</p>
    <a class="btn" href="{{APP_LINK}}">Открыть в приложении</a>
    <p class="hint">Если приложение не открылось, откройте это письмо на iPhone, где установлен Verse.</p>
  </main>
</body>
</html>
"""


@router.get("/reset-password", response_class=HTMLResponse, include_in_schema=False)
def reset_password_page(token: str = Query(..., min_length=10, max_length=256)):
    app_link = f"{APP_SCHEME}://reset-password?token={quote(token, safe='')}"
    return HTMLResponse(
        content=RESET_PAGE.replace("{{APP_LINK}}", escape(app_link, quote=True)),
        headers={
            "Cache-Control": "no-store",       # страницу с токеном не кешируем
            "Referrer-Policy": "no-referrer",  # токен не уходит на другие сайты в заголовке Referer
        },
    )
