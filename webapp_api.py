import hashlib
import hmac
import json
import time
import urllib.parse

import aiohttp
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import db
from config import (
    ADMIN_IDS,
    ANNOUNCE_CHAT_ID,
    BOT_TOKEN,
    BOT_USERNAME,
    INIT_DATA_MAX_AGE,
    REQUIRED_CHAT_ID,
    REQUIRED_CHAT_TITLE,
)

app = FastAPI()


@app.middleware("http")
async def no_cache_headers(request, call_next):
    response = await call_next(request)
    if request.method == "GET":
        response.headers["Cache-Control"] = "no-store"
    return response


class JoinRequest(BaseModel):
    initData: str
    giveawayId: int | None = None


class AdminBase(BaseModel):
    initData: str


class AdminCreateRequest(AdminBase):
    title: str
    description: str
    ends_at: str | None = None
    photo_url: str | None = None
    announce: bool = False


class AdminIdRequest(AdminBase):
    giveaway_id: int


class AdminDrawRequest(AdminBase):
    giveaway_id: int | None = None


class AdminAnnounceRequest(AdminBase):
    giveaway_id: int
    photo_url: str | None = None


@app.on_event("startup")
async def on_startup() -> None:
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN is required for WebApp validation")
    await db.init_db()


@app.get("/")
async def index():
    return FileResponse("webapp/index.html")


app.mount("/static", StaticFiles(directory="webapp"), name="static")


def _parse_init_data(init_data: str) -> dict:
    return dict(urllib.parse.parse_qsl(init_data, strict_parsing=True))


def _validate_init_data(init_data: str) -> dict:
    data = _parse_init_data(init_data)
    data_hash = data.get("hash")
    if not data_hash:
        raise HTTPException(status_code=400, detail="Missing hash in initData")

    check_string = "\n".join(
        f"{k}={v}" for k, v in sorted(data.items()) if k != "hash"
    )
    secret = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256).digest()
    computed = hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(computed, data_hash):
        raise HTTPException(status_code=401, detail="Invalid initData signature")

    auth_date = int(data.get("auth_date", "0"))
    if INIT_DATA_MAX_AGE > 0:
        age = int(time.time()) - auth_date
        if age > INIT_DATA_MAX_AGE:
            raise HTTPException(status_code=401, detail="initData expired")

    user_json = data.get("user", "{}")
    try:
        user = json.loads(user_json)
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="Invalid user JSON")

    return user


def _require_admin(init_data: str) -> dict:
    user = _validate_init_data(init_data)
    user_id = int(user.get("id", 0))
    if user_id not in ADMIN_IDS:
        raise HTTPException(status_code=403, detail="Admin access required")
    return user


def _subscription_error_message() -> str:
    if REQUIRED_CHAT_TITLE:
        return f"Subscribe to {REQUIRED_CHAT_TITLE} to join."
    if REQUIRED_CHAT_ID:
        return f"Subscribe to {REQUIRED_CHAT_ID} to join."
    return "Subscription required."


async def _ensure_subscription(user_id: int) -> None:
    if not REQUIRED_CHAT_ID:
        return

    url = f"https://api.telegram.org/bot{BOT_TOKEN}/getChatMember"
    params = {"chat_id": REQUIRED_CHAT_ID, "user_id": user_id}
    timeout = aiohttp.ClientTimeout(total=6)

    async with aiohttp.ClientSession(timeout=timeout) as session:
        async with session.get(url, params=params) as resp:
            data = await resp.json(content_type=None)

    if not data.get("ok"):
        description = data.get("description") or "Subscription check failed"
        raise HTTPException(status_code=502, detail=description)

    status = data.get("result", {}).get("status")
    if status not in {"creator", "administrator", "member"}:
        raise HTTPException(status_code=403, detail=_subscription_error_message())


def _build_join_url(giveaway_id: int) -> str:
    if not BOT_USERNAME:
        raise HTTPException(
            status_code=400, detail="BOT_USERNAME is required for join link"
        )
    return f"https://t.me/{BOT_USERNAME}?startapp=g_{giveaway_id}"


def _announcement_text(title: str, description: str, ends_at: str | None) -> str:
    lines = [f"{title}", "", f"{description}"]
    if ends_at:
        lines += ["", f"Ends at: {ends_at}"]
    if REQUIRED_CHAT_ID:
        requirement = REQUIRED_CHAT_TITLE or REQUIRED_CHAT_ID
        lines += ["", f"Requirement: subscribe to {requirement}."]
    return "\n".join(lines)


async def _telegram_api(method: str, payload: dict) -> dict:
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/{method}"
    timeout = aiohttp.ClientTimeout(total=8)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        async with session.post(url, data=payload) as resp:
            data = await resp.json(content_type=None)
    if not data.get("ok"):
        description = data.get("description") or "Telegram API error"
        raise HTTPException(status_code=502, detail=description)
    return data


async def _announce_giveaway(
    giveaway_id: int,
    title: str,
    description: str,
    ends_at: str | None,
    photo_url: str | None = None,
) -> bool:
    if not ANNOUNCE_CHAT_ID:
        raise HTTPException(status_code=400, detail="ANNOUNCE_CHAT_ID not set")

    join_url = _build_join_url(giveaway_id)
    caption = _announcement_text(title, description, ends_at)
    reply_markup = {
        "inline_keyboard": [[{"text": "Join giveaway", "url": join_url}]]
    }

    if photo_url:
        try:
            await _telegram_api(
                "sendPhoto",
                {
                    "chat_id": ANNOUNCE_CHAT_ID,
                    "photo": photo_url,
                    "caption": caption,
                    "reply_markup": json.dumps(reply_markup),
                },
            )
            return True
        except HTTPException:
            pass

    await _telegram_api(
        "sendMessage",
        {
            "chat_id": ANNOUNCE_CHAT_ID,
            "text": caption,
            "reply_markup": json.dumps(reply_markup),
        },
    )
    return False


@app.get("/api/active")
async def active_giveaway():
    giveaway = await db.get_active_giveaway()
    if not giveaway:
        return {"active": False}

    return {
        "active": True,
        "giveaway": {
            "id": giveaway["id"],
            "title": giveaway["title"],
            "description": giveaway["description"],
            "ends_at": giveaway["ends_at"],
        },
    }


@app.get("/api/giveaway/{giveaway_id}")
async def get_giveaway(giveaway_id: int):
    giveaway = await db.get_giveaway(giveaway_id)
    if not giveaway:
        raise HTTPException(status_code=404, detail="Giveaway not found")

    return {
        "id": giveaway["id"],
        "title": giveaway["title"],
        "description": giveaway["description"],
        "ends_at": giveaway["ends_at"],
    }


@app.post("/api/join")
async def join_giveaway(payload: JoinRequest):
    user = _validate_init_data(payload.initData)

    giveaway = None
    if payload.giveawayId is not None:
        giveaway = await db.get_giveaway(payload.giveawayId)
    if giveaway is None:
        giveaway = await db.get_active_giveaway()

    if not giveaway:
        raise HTTPException(status_code=404, detail="No active giveaway")

    user_id = int(user.get("id", 0))
    if not user_id:
        raise HTTPException(status_code=400, detail="Missing user id")

    await _ensure_subscription(user_id)

    username = user.get("username") or ""
    first = user.get("first_name") or ""
    last = user.get("last_name") or ""
    full_name = (first + " " + last).strip()

    inserted = await db.add_entry(giveaway["id"], user_id, username, full_name)

    return {
        "ok": True,
        "joined": inserted,
        "giveaway_id": giveaway["id"],
    }


@app.post("/api/admin/check")
async def admin_check(payload: AdminBase):
    _require_admin(payload.initData)
    return {"admin": True}


@app.post("/api/admin/create")
async def admin_create(payload: AdminCreateRequest):
    _require_admin(payload.initData)
    giveaway_id = await db.create_giveaway(
        payload.title, payload.description, payload.ends_at
    )
    announced = False
    photo_posted = False
    if payload.announce:
        photo_posted = await _announce_giveaway(
            giveaway_id,
            payload.title,
            payload.description,
            payload.ends_at,
            payload.photo_url,
        )
        announced = True
    return {
        "ok": True,
        "giveaway_id": giveaway_id,
        "announced": announced,
        "photo_posted": photo_posted,
    }


@app.post("/api/admin/announce")
async def admin_announce(payload: AdminAnnounceRequest):
    _require_admin(payload.initData)
    giveaway = await db.get_giveaway(payload.giveaway_id)
    if not giveaway:
        raise HTTPException(status_code=404, detail="Giveaway not found")

    photo_posted = await _announce_giveaway(
        giveaway["id"],
        giveaway["title"],
        giveaway["description"],
        giveaway["ends_at"],
        payload.photo_url,
    )
    return {"ok": True, "photo_posted": photo_posted}


@app.post("/api/admin/list")
async def admin_list(payload: AdminBase):
    _require_admin(payload.initData)
    giveaways = await db.list_giveaways()
    return [
        {
            "id": g["id"],
            "title": g["title"],
            "description": g["description"],
            "ends_at": g["ends_at"],
            "is_active": bool(g["is_active"]),
            "entry_count": g["entry_count"],
        }
        for g in giveaways
    ]


@app.post("/api/admin/activate")
async def admin_activate(payload: AdminIdRequest):
    _require_admin(payload.initData)
    await db.set_active(payload.giveaway_id)
    announced = False
    announce_error = None

    giveaway = await db.get_giveaway(payload.giveaway_id)
    if not giveaway:
        return {"ok": True, "announced": False, "announce_error": "Giveaway not found"}

    if not ANNOUNCE_CHAT_ID:
        announce_error = "ANNOUNCE_CHAT_ID not set"
    elif not BOT_USERNAME:
        announce_error = "BOT_USERNAME not set"
    else:
        try:
            await _announce_giveaway(
                giveaway["id"],
                giveaway["title"],
                giveaway["description"],
                giveaway["ends_at"],
            )
            announced = True
        except HTTPException as exc:
            announce_error = exc.detail

    return {"ok": True, "announced": announced, "announce_error": announce_error}


@app.post("/api/admin/close")
async def admin_close(payload: AdminIdRequest):
    _require_admin(payload.initData)
    await db.close_giveaway(payload.giveaway_id)
    return {"ok": True}


@app.post("/api/admin/draw")
async def admin_draw(payload: AdminDrawRequest):
    _require_admin(payload.initData)
    giveaway = (
        await db.get_giveaway(payload.giveaway_id)
        if payload.giveaway_id
        else await db.get_active_giveaway()
    )
    if not giveaway:
        raise HTTPException(status_code=404, detail="Giveaway not found")

    winner = await db.pick_winner(giveaway["id"])
    if not winner:
        raise HTTPException(status_code=404, detail="No entries for this giveaway")

    return {
        "ok": True,
        "giveaway_id": giveaway["id"],
        "user_id": winner["user_id"],
        "username": winner["username"],
        "full_name": winner["full_name"],
    }
