from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.database import get_db
from app.auth import hash_password, verify_password, create_token

router = APIRouter()


class RegisterRequest(BaseModel):
    username: str
    password: str
    email: str | None = None


class LoginRequest(BaseModel):
    username: str
    password: str


@router.post("/register")
def register(req: RegisterRequest):
    if len(req.username) < 3 or len(req.password) < 8:
        raise HTTPException(400, "Username min 3 chars, password min 8 chars")

    db = get_db()
    existing = db.execute(
        "SELECT id FROM users WHERE username = ?", (req.username,)
    ).fetchone()
    if existing:
        db.close()
        raise HTTPException(409, "Username already taken")

    hashed = hash_password(req.password)
    cursor = db.execute(
        "INSERT INTO users (username, email, password_hash) VALUES (?, ?, ?)",
        (req.username, req.email, hashed),
    )
    db.commit()
    user_id = cursor.lastrowid
    db.close()

    token = create_token(user_id, req.username)
    return {"token": token, "user_id": user_id, "username": req.username}


@router.post("/login")
def login(req: LoginRequest):
    db = get_db()
    user = db.execute(
        "SELECT id, username, password_hash, is_admin FROM users WHERE username = ?",
        (req.username,),
    ).fetchone()
    db.close()

    if not user or not verify_password(req.password, user["password_hash"]):
        raise HTTPException(401, "Invalid credentials")

    token = create_token(user["id"], user["username"], bool(user["is_admin"]))
    return {"token": token, "user_id": user["id"], "username": user["username"],
            "is_admin": bool(user["is_admin"])}
