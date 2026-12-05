from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional
import shutil
import uuid

from fastapi import FastAPI, Depends, HTTPException, status, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from jose import JWTError, jwt
from passlib.context import CryptContext
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import (
    create_engine, Column, Integer, String, Text, DateTime, ForeignKey,
    UniqueConstraint, Boolean
)
from sqlalchemy.orm import declarative_base, sessionmaker, Session, relationship

# ---------------- Configuration ----------------
BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BASE_DIR / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)
DATABASE_URL = f"sqlite:///{BASE_DIR / 'social_media.db'}"

# Change this secret before deploying the application.
SECRET_KEY = "CHANGE-THIS-TO-A-LONG-RANDOM-SECRET-KEY"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24

engine = create_engine(
    DATABASE_URL, connect_args={"check_same_thread": False}
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")

app = FastAPI(
    title="Social Media Backend API",
    description="Backend API for a Facebook-style social media application.",
    version="1.0.0",
)

# For local frontend development. Restrict origins before production deployment.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------- Database models ----------------
class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(40), unique=True, index=True, nullable=False)
    email = Column(String(120), unique=True, index=True, nullable=False)
    full_name = Column(String(100), default="")
    bio = Column(String(300), default="")
    password_hash = Column(String(255), nullable=False)
    profile_image = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

class Post(Base):
    __tablename__ = "posts"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    text = Column(Text, default="")
    media_path = Column(String(500), nullable=True)
    media_type = Column(String(20), nullable=True)  # image or video
    created_at = Column(DateTime, default=datetime.utcnow, index=True)

class Like(Base):
    __tablename__ = "likes"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    post_id = Column(Integer, ForeignKey("posts.id"), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    __table_args__ = (UniqueConstraint("user_id", "post_id", name="unique_user_post_like"),)

class Comment(Base):
    __tablename__ = "comments"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    post_id = Column(Integer, ForeignKey("posts.id"), nullable=False)
    text = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

class Share(Base):
    __tablename__ = "shares"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    post_id = Column(Integer, ForeignKey("posts.id"), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    __table_args__ = (UniqueConstraint("user_id", "post_id", name="unique_user_post_share"),)

class Follow(Base):
    __tablename__ = "follows"
    id = Column(Integer, primary_key=True)
    follower_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    followed_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    __table_args__ = (UniqueConstraint("follower_id", "followed_id", name="unique_follow"),)

class Notification(Base):
    __tablename__ = "notifications"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)  # recipient
    actor_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    post_id = Column(Integer, ForeignKey("posts.id"), nullable=True)
    kind = Column(String(30), nullable=False)
    message = Column(String(250), nullable=False)
    is_read = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

Base.metadata.create_all(bind=engine)

# ---------------- Schemas ----------------
class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=40, pattern=r"^[a-zA-Z0-9_.]+$")
    email: str = Field(max_length=120)
    password: str = Field(min_length=8, max_length=72)
    full_name: str = Field(default="", max_length=100)

class UserOut(BaseModel):
    id: int
    username: str
    email: str
    full_name: str
    bio: str
    profile_image: Optional[str] = None
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)

class ProfileUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, max_length=100)
    bio: Optional[str] = Field(default=None, max_length=300)

class CommentCreate(BaseModel):
    text: str = Field(min_length=1, max_length=2000)

# ---------------- Helpers ----------------
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def get_password_hash(password: str) -> str:
    return pwd_context.hash(password)

def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)

def create_access_token(user_id: int):
    expires = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    return jwt.encode({"sub": str(user_id), "exp": expires}, SECRET_KEY, algorithm=ALGORITHM)

def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    credentials_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired login token",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = int(payload.get("sub"))
    except (JWTError, TypeError, ValueError):
        raise credentials_error
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise credentials_error
    return user

def post_counts(db: Session, post_id: int):
    return {
        "likes_count": db.query(Like).filter(Like.post_id == post_id).count(),
        "comments_count": db.query(Comment).filter(Comment.post_id == post_id).count(),
        "shares_count": db.query(Share).filter(Share.post_id == post_id).count(),
    }

def serialize_post(db: Session, post: Post, viewer_id: Optional[int] = None):
    owner = db.query(User).filter(User.id == post.user_id).first()
    data = {
        "id": post.id,
        "user_id": post.user_id,
        "username": owner.username if owner else None,
        "full_name": owner.full_name if owner else None,
        "profile_image": owner.profile_image if owner else None,
        "text": post.text,
        "media_url": f"/uploads/{post.media_path}" if post.media_path else None,
        "media_type": post.media_type,
        "created_at": post.created_at,
        **post_counts(db, post.id),
        "liked_by_me": bool(viewer_id and db.query(Like).filter_by(post_id=post.id, user_id=viewer_id).first()),
    }
    return data

def save_upload(upload: UploadFile, category: str):
    content_type = upload.content_type or ""
    if category == "profile":
        allowed = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
    else:
        allowed = {
            "image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp",
            "video/mp4": ".mp4", "video/webm": ".webm", "video/quicktime": ".mov",
        }
    if content_type not in allowed:
        raise HTTPException(400, "Unsupported file type.")
    suffix = allowed[content_type]
    filename = f"{uuid.uuid4().hex}{suffix}"
    destination = UPLOAD_DIR / filename
    size = 0
    max_size = 5 * 1024 * 1024 if category == "profile" else 100 * 1024 * 1024
    try:
        with destination.open("wb") as buffer:
            while chunk := upload.file.read(1024 * 1024):
                size += len(chunk)
                if size > max_size:
                    raise HTTPException(413, "File is too large.")
                buffer.write(chunk)
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    media_type = "image" if content_type.startswith("image/") else "video"
    return filename, media_type

def add_notification(db, recipient_id, actor_id, post_id, kind, message):
    if recipient_id != actor_id:
        db.add(Notification(
            user_id=recipient_id, actor_id=actor_id, post_id=post_id,
            kind=kind, message=message
        ))

# ---------------- General ----------------
@app.get("/")
def root():
    return {"message": "Social Media Backend is running", "docs": "/docs"}

@app.get("/health")
def health():
    return {"status": "ok"}

# ---------------- Authentication ----------------
@app.post("/auth/register", response_model=UserOut, status_code=201)
def register(data: UserCreate, db: Session = Depends(get_db)):
    if db.query(User).filter(User.username == data.username).first():
        raise HTTPException(409, "Username already exists")
    if db.query(User).filter(User.email == data.email.lower()).first():
        raise HTTPException(409, "Email already exists")
    user = User(
        username=data.username,
        email=data.email.lower(),
        full_name=data.full_name,
        password_hash=get_password_hash(data.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user

@app.post("/auth/login")
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    # Enter username in the OAuth2 "username" field.
    user = db.query(User).filter(User.username == form.username).first()
    if not user or not verify_password(form.password, user.password_hash):
        raise HTTPException(401, "Incorrect username or password")
    return {
        "access_token": create_access_token(user.id),
        "token_type": "bearer",
        "user": {"id": user.id, "username": user.username},
    }

@app.get("/users/me", response_model=UserOut)
def my_profile(current: User = Depends(get_current_user)):
    return current

@app.patch("/users/me", response_model=UserOut)
def update_profile(data: ProfileUpdate, db: Session = Depends(get_db), current: User = Depends(get_current_user)):
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(current, key, value)
    db.commit()
    db.refresh(current)
    return current

@app.post("/users/me/profile-image")
def upload_profile_image(file: UploadFile = File(...), db: Session = Depends(get_db), current: User = Depends(get_current_user)):
    filename, _ = save_upload(file, "profile")
    current.profile_image = filename
    db.commit()
    return {"message": "Profile image updated", "profile_image": f"/uploads/{filename}"}

@app.get("/users/{user_id}", response_model=UserOut)
def get_user(user_id: int, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(404, "User not found")
    return user

@app.get("/users")
def search_users(q: str = "", db: Session = Depends(get_db)):
    query = db.query(User)
    if q:
        query = query.filter((User.username.contains(q)) | (User.full_name.contains(q)))
    users = query.order_by(User.username).limit(50).all()
    return [{"id": u.id, "username": u.username, "full_name": u.full_name, "profile_image": u.profile_image} for u in users]

# ---------------- Posts and media ----------------
@app.post("/posts", status_code=201)
def create_post(
    text: str = Form(""),
    file: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    if not text.strip() and file is None:
        raise HTTPException(400, "A post must contain text or a media file.")
    media_path, media_type = None, None
    if file:
        media_path, media_type = save_upload(file, "post")
    post = Post(user_id=current.id, text=text.strip(), media_path=media_path, media_type=media_type)
    db.add(post)
    db.commit()
    db.refresh(post)
    return serialize_post(db, post, current.id)

@app.get("/posts")
def list_posts(skip: int = 0, limit: int = 20, db: Session = Depends(get_db), current: Optional[User] = Depends(get_current_user)):
    limit = max(1, min(limit, 100))
    posts = db.query(Post).order_by(Post.created_at.desc()).offset(skip).limit(limit).all()
    return [serialize_post(db, p, current.id if current else None) for p in posts]

@app.get("/posts/{post_id}")
def get_post(post_id: int, db: Session = Depends(get_db), current: User = Depends(get_current_user)):
    post = db.query(Post).filter(Post.id == post_id).first()
    if not post:
        raise HTTPException(404, "Post not found")
    return serialize_post(db, post, current.id)

@app.delete("/posts/{post_id}")
def delete_post(post_id: int, db: Session = Depends(get_db), current: User = Depends(get_current_user)):
    post = db.query(Post).filter(Post.id == post_id).first()
    if not post:
        raise HTTPException(404, "Post not found")
    if post.user_id != current.id:
        raise HTTPException(403, "You can delete only your own posts")
    if post.media_path:
        (UPLOAD_DIR / post.media_path).unlink(missing_ok=True)
    db.query(Like).filter_by(post_id=post_id).delete()
    db.query(Comment).filter_by(post_id=post_id).delete()
    db.query(Share).filter_by(post_id=post_id).delete()
    db.query(Notification).filter_by(post_id=post_id).delete()
    db.delete(post)
    db.commit()
    return {"message": "Post deleted"}

# ---------------- Likes ----------------
@app.post("/posts/{post_id}/like")
def like_post(post_id: int, db: Session = Depends(get_db), current: User = Depends(get_current_user)):
    post = db.query(Post).filter(Post.id == post_id).first()
    if not post:
        raise HTTPException(404, "Post not found")
    existing = db.query(Like).filter_by(post_id=post_id, user_id=current.id).first()
    if existing:
        return {"message": "Already liked", **post_counts(db, post_id)}
    db.add(Like(user_id=current.id, post_id=post_id))
    add_notification(db, post.user_id, current.id, post_id, "like", f"{current.username} liked your post")
    db.commit()
    return {"message": "Post liked", **post_counts(db, post_id)}

@app.delete("/posts/{post_id}/like")
def unlike_post(post_id: int, db: Session = Depends(get_db), current: User = Depends(get_current_user)):
    like = db.query(Like).filter_by(post_id=post_id, user_id=current.id).first()
    if not like:
        raise HTTPException(404, "Like not found")
    db.delete(like)
    db.commit()
    return {"message": "Like removed", **post_counts(db, post_id)}

# ---------------- Comments ----------------
@app.post("/posts/{post_id}/comments", status_code=201)
def add_comment(post_id: int, data: CommentCreate, db: Session = Depends(get_db), current: User = Depends(get_current_user)):
    post = db.query(Post).filter(Post.id == post_id).first()
    if not post:
        raise HTTPException(404, "Post not found")
    comment = Comment(user_id=current.id, post_id=post_id, text=data.text.strip())
    db.add(comment)
    db.flush()
    add_notification(db, post.user_id, current.id, post_id, "comment", f"{current.username} commented on your post")
    db.commit()
    db.refresh(comment)
    return {"id": comment.id, "post_id": post_id, "user_id": current.id, "username": current.username, "text": comment.text, "created_at": comment.created_at}

@app.get("/posts/{post_id}/comments")
def list_comments(post_id: int, db: Session = Depends(get_db)):
    if not db.query(Post).filter(Post.id == post_id).first():
        raise HTTPException(404, "Post not found")
    comments = db.query(Comment).filter_by(post_id=post_id).order_by(Comment.created_at.asc()).all()
    return [{
        "id": c.id, "user_id": c.user_id,
        "username": db.query(User.username).filter(User.id == c.user_id).scalar(),
        "text": c.text, "created_at": c.created_at
    } for c in comments]

@app.delete("/comments/{comment_id}")
def delete_comment(comment_id: int, db: Session = Depends(get_db), current: User = Depends(get_current_user)):
    comment = db.query(Comment).filter(Comment.id == comment_id).first()
    if not comment:
        raise HTTPException(404, "Comment not found")
    post = db.query(Post).filter(Post.id == comment.post_id).first()
    if comment.user_id != current.id and (not post or post.user_id != current.id):
        raise HTTPException(403, "Not allowed to delete this comment")
    db.delete(comment)
    db.commit()
    return {"message": "Comment deleted"}

# ---------------- Shares ----------------
@app.post("/posts/{post_id}/share")
def share_post(post_id: int, db: Session = Depends(get_db), current: User = Depends(get_current_user)):
    post = db.query(Post).filter(Post.id == post_id).first()
    if not post:
        raise HTTPException(404, "Post not found")
    existing = db.query(Share).filter_by(post_id=post_id, user_id=current.id).first()
    if not existing:
        db.add(Share(user_id=current.id, post_id=post_id))
        add_notification(db, post.user_id, current.id, post_id, "share", f"{current.username} shared your post")
        db.commit()
    return {"message": "Post shared", "share_url": f"/posts/{post_id}", **post_counts(db, post_id)}

# ---------------- Follow system ----------------
@app.post("/users/{user_id}/follow")
def follow_user(user_id: int, db: Session = Depends(get_db), current: User = Depends(get_current_user)):
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(404, "User not found")
    if target.id == current.id:
        raise HTTPException(400, "You cannot follow yourself")
    existing = db.query(Follow).filter_by(follower_id=current.id, followed_id=user_id).first()
    if not existing:
        db.add(Follow(follower_id=current.id, followed_id=user_id))
        add_notification(db, target.id, current.id, None, "follow", f"{current.username} followed you")
        db.commit()
    return {"message": "Following", "followers": db.query(Follow).filter_by(followed_id=user_id).count()}

@app.delete("/users/{user_id}/follow")
def unfollow_user(user_id: int, db: Session = Depends(get_db), current: User = Depends(get_current_user)):
    relation = db.query(Follow).filter_by(follower_id=current.id, followed_id=user_id).first()
    if not relation:
        raise HTTPException(404, "Follow relationship not found")
    db.delete(relation)
    db.commit()
    return {"message": "Unfollowed"}

@app.get("/users/{user_id}/followers")
def get_followers(user_id: int, db: Session = Depends(get_db)):
    ids = [x.follower_id for x in db.query(Follow).filter_by(followed_id=user_id).all()]
    users = db.query(User).filter(User.id.in_(ids)).all() if ids else []
    return [{"id": u.id, "username": u.username, "full_name": u.full_name} for u in users]

@app.get("/users/{user_id}/following")
def get_following(user_id: int, db: Session = Depends(get_db)):
    ids = [x.followed_id for x in db.query(Follow).filter_by(follower_id=user_id).all()]
    users = db.query(User).filter(User.id.in_(ids)).all() if ids else []
    return [{"id": u.id, "username": u.username, "full_name": u.full_name} for u in users]

# ---------------- Notifications ----------------
@app.get("/notifications")
def get_notifications(db: Session = Depends(get_db), current: User = Depends(get_current_user)):
    items = db.query(Notification).filter_by(user_id=current.id).order_by(Notification.created_at.desc()).limit(100).all()
    return [{
        "id": n.id, "actor_id": n.actor_id, "kind": n.kind, "message": n.message,
        "post_id": n.post_id, "is_read": n.is_read, "created_at": n.created_at
    } for n in items]

@app.patch("/notifications/{notification_id}/read")
def mark_notification_read(notification_id: int, db: Session = Depends(get_db), current: User = Depends(get_current_user)):
    item = db.query(Notification).filter_by(id=notification_id, user_id=current.id).first()
    if not item:
        raise HTTPException(404, "Notification not found")
    item.is_read = True
    db.commit()
    return {"message": "Notification marked as read"}

# Serve uploaded images/videos
from fastapi.staticfiles import StaticFiles
app.mount("/uploads", StaticFiles(directory=str(UPLOAD_DIR)), name="uploads")
