import os
import re
import secrets
from pathlib import Path
from urllib.parse import quote

from fastapi import Depends, HTTPException, status, APIRouter, File, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session
from core import get_current_user
from models import Post, User
from database import get_db
from schemas import PostCreate, PostReplace, PostUpdate, PostOut

router = APIRouter(
    prefix="/posts",
    tags=["posts"],
)

# helpers
"""
    retrieves the post and 
    verifies that it belongs 
    to the current user
"""
def _get_owned_post(post_id: int, db: Session, current_user: User) -> Post:
    post = db.query(Post).filter(Post.post_id == post_id).first()
    if not post:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Post not found",
        )
    if post.user_id != current_user.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not the owner of this post",
        )
    return post


UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", "uploads"))
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "").rstrip("/")

MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_FILE_BYTES = 50 * 1024 * 1024
IMAGE_TYPES = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
FILE_EXTENSIONS = {".pdf", ".epub", ".fb2", ".txt", ".doc", ".docx", ".djvu", ".mobi"}


class UploadOut(BaseModel):
    url: str


def _file_name(original: str, ext: str) -> str:
    """Имя книги: <имя>-<8 hex>.<расширение>. Приложение убирает суффикс -xxxxxxxx при показе."""
    stem = re.sub(r"[^\w.\-]+", "_", Path(original).stem, flags=re.UNICODE).strip("._")[:80] or "file"
    return f"{stem}-{secrets.token_hex(4)}{ext}"


async def _save(file: UploadFile, destination: Path, max_bytes: int) -> None:
    size = 0
    try:
        with destination.open("wb") as out:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > max_bytes:
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail=f"File is larger than {max_bytes // (1024 * 1024)} MB",
                    )
                out.write(chunk)
    except Exception:
        destination.unlink(missing_ok=True)
        raise


@router.post("/upload", response_model=UploadOut, status_code=status.HTTP_201_CREATED)
async def upload_media(
    request: Request,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
):
    ext = Path(file.filename or "").suffix.lower()

    if file.content_type in IMAGE_TYPES:
        name = f"{secrets.token_hex(8)}{IMAGE_TYPES[file.content_type]}"
        limit = MAX_IMAGE_BYTES
    elif ext in FILE_EXTENSIONS:
        name = _file_name(file.filename, ext)
        limit = MAX_FILE_BYTES
    else:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Unsupported file type",
        )

    await _save(file, UPLOAD_DIR / name, limit)

    base = PUBLIC_BASE_URL or str(request.base_url).rstrip("/")
    return UploadOut(url=f"{base}/posts/files/{quote(name)}")


@router.get("/files/{filename}", include_in_schema=False)
def get_uploaded_file(filename: str):
    path = UPLOAD_DIR / filename
    # имя без папок: защита от ../
    if Path(filename).name != filename or not path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found")
    return FileResponse(path, headers={"Cache-Control": "public, max-age=31536000, immutable"})


# CRUD
# basic method posts where user can CRUD

@router.get("", response_model=list[PostOut])
def get_all_posts(db: Session = Depends(get_db)):
    return db.query(Post).order_by(Post.created_at.desc(), Post.post_id.desc()).all()

# get one propurti post
@router.get("/{post_id}", response_model=PostOut)
def get_post_by_id(post_id: int, db: Session = Depends(get_db)):
    post = db.query(Post).filter(Post.post_id == post_id).first()
    if not post:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Post not found",
        )
    return post

@router.post("", response_model=PostOut, status_code=status.HTTP_201_CREATED)
def create_post(payload: PostCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    post = Post(**payload.model_dump(), user_id=current_user.user_id)
    db.add(post)
    db.commit()
    db.refresh(post)
    return post

@router.put("/{post_id}", response_model=PostOut)
def replace_post(post_id: int, payload: PostReplace, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    post = _get_owned_post(post_id, db, current_user)

    for field, value in payload.model_dump().items():
        setattr(post, field, value)

    db.commit()
    db.refresh(post)
    return post

@router.patch("/{post_id}", response_model=PostOut)
def update_post(post_id: int, payload: PostUpdate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    post = _get_owned_post(post_id, db, current_user)

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(post, field, value)

    db.commit()
    db.refresh(post)
    return post

@router.delete("/{post_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_post(post_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    post = _get_owned_post(post_id, db, current_user)
    db.delete(post)
    db.commit()
    return None
