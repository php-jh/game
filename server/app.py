import json
import hashlib
import os
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from functools import wraps

import bcrypt
import jwt
import mysql.connector
import requests
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from dotenv import load_dotenv
from flask import Flask, jsonify, request, send_file
from flask_cors import CORS
from werkzeug.exceptions import HTTPException
from werkzeug.utils import secure_filename

load_dotenv()
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 6 * 1024 * 1024
origins = [value.strip() for value in os.getenv("ADMIN_ORIGIN", "http://localhost:5174").split(",") if value.strip()]
CORS(app, resources={r"/api/*": {"origins": origins}, r"/health": {"origins": origins}})

JWT_SECRET = os.getenv("JWT_SECRET", "")
if not JWT_SECRET:
    raise RuntimeError("JWT_SECRET is required in server/.env")


def get_db():
    return mysql.connector.connect(
        host=os.getenv("DB_HOST", "127.0.0.1"),
        port=int(os.getenv("DB_PORT", "3306")),
        user=os.getenv("DB_USER", "fruit_app"),
        password=os.getenv("DB_PASSWORD", ""),
        database=os.getenv("DB_NAME", "fruit_game"),
        charset="utf8mb4",
        autocommit=False,
    )


def query_all(sql, params=()):
    db = get_db()
    try:
        cur = db.cursor(dictionary=True)
        cur.execute(sql, params)
        return cur.fetchall()
    finally:
        db.close()


def query_one(sql, params=()):
    rows = query_all(sql, params)
    return rows[0] if rows else None


def issue_token(claims):
    now = datetime.now(timezone.utc)
    payload = {**claims, "iat": now, "exp": now + timedelta(hours=12)}
    return jwt.encode(payload, JWT_SECRET, algorithm="HS256")


def require_auth(required_role=None, required_kind=None):
    def decorator(handler):
        @wraps(handler)
        def wrapped(*args, **kwargs):
            token = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
            if not token:
                return jsonify(error="需要登录"), 401
            try:
                actor = jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
            except jwt.PyJWTError:
                return jsonify(error="登录已失效"), 401
            if required_kind and actor.get("kind") != required_kind:
                return jsonify(error="登录类型不正确"), 403
            if required_role and actor.get("role") not in (required_role, "owner"):
                return jsonify(error="权限不足"), 403
            if actor.get("kind") == "player":
                player = query_one("SELECT status FROM players WHERE id=%s",(int(actor.get("sub",0)),))
                if not player or player["status"] != "active":
                    return jsonify(error="账号已停用或已注销"),403
            request.actor = actor
            return handler(*args, **kwargs)
        return wrapped
    return decorator


def as_json(value):
    if isinstance(value, str):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return value
    return value


def get_game_rules(cursor=None):
    if cursor is None:
        row = query_one("SELECT setting_value FROM app_settings WHERE setting_key='game_rules'")
        return as_json(row["setting_value"]) if row else {}
    cursor.execute("SELECT setting_value FROM app_settings WHERE setting_key='game_rules'")
    row = cursor.fetchone()
    if not row:
        return {}
    value = row["setting_value"] if isinstance(row, dict) else row[0]
    return as_json(value)


def refresh_stamina(cursor, player):
    rules = get_game_rules(cursor)
    maximum = max(1, int(rules.get("max_stamina", 100)))
    regen_amount = max(0, int(rules.get("stamina_regen_amount", 10)))
    interval_hours = max(1, int(rules.get("stamina_regen_interval_hours", 1)))
    balance = int(player["stamina_balance"])
    last_update = player["stamina_updated_at"]
    now = datetime.utcnow()
    elapsed_hours = max(0, int((now - last_update).total_seconds() // 3600))
    completed_intervals = elapsed_hours // interval_hours
    if completed_intervals:
        balance = min(maximum, balance + completed_intervals * regen_amount)
        updated_at = now if balance >= maximum else last_update + timedelta(hours=completed_intervals * interval_hours)
        cursor.execute(
            "UPDATE players SET stamina_balance=%s, stamina_updated_at=%s WHERE id=%s",
            (balance, updated_at, player["id"]),
        )
    return balance, maximum, regen_amount, interval_hours


@app.get("/health")
def health():
    try:
        row = query_one("SELECT 1 AS ok")
        return jsonify(ok=bool(row and row["ok"]))
    except mysql.connector.Error:
        return jsonify(ok=False, error="database unavailable"), 503


@app.after_request
def audit_admin_mutations(response):
    if request.path.startswith("/api/admin/") and request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        try:
            actor = getattr(request, "actor", {})
            admin_id = int(actor["sub"]) if actor.get("kind") == "admin" else None
            db = get_db()
            try:
                cur = db.cursor()
                cur.execute(
                    "INSERT INTO admin_audit_logs (admin_id,method,endpoint,status_code,remote_addr) VALUES (%s,%s,%s,%s,%s)",
                    (admin_id, request.method, request.path[:255], response.status_code, (request.remote_addr or "")[:64]),
                )
                db.commit()
            finally:
                db.close()
        except Exception:
            app.logger.exception("Could not persist admin audit entry")
    return response


@app.post("/api/admin/login")
def admin_login():
    data = request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""
    remote_addr = (request.remote_addr or "")[:64]
    recent = query_one(
        "SELECT COUNT(*) AS attempts FROM admin_login_events WHERE remote_addr=%s AND created_at>=DATE_SUB(UTC_TIMESTAMP(),INTERVAL 15 MINUTE)",
        (remote_addr,),
    )
    if int(recent["attempts"] if recent else 0) >= 8:
        db = get_db()
        try:
            cur = db.cursor()
            cur.execute("INSERT INTO admin_login_events (username,remote_addr,succeeded) VALUES (%s,%s,0)", (username[:64], remote_addr))
            db.commit()
        finally:
            db.close()
        return jsonify(error="登录尝试过多，请 15 分钟后再试"), 429
    user = query_one(
        "SELECT id, username, password_hash, role, status FROM admin_users WHERE username=%s LIMIT 1",
        (username,),
    )
    if not user or user["status"] != "active" or not bcrypt.checkpw(password.encode(), user["password_hash"].encode()):
        db = get_db()
        try:
            cur = db.cursor()
            cur.execute("INSERT INTO admin_login_events (username,remote_addr,succeeded) VALUES (%s,%s,0)", (username[:64], remote_addr))
            db.commit()
        finally:
            db.close()
        return jsonify(error="账号或密码不正确"), 401
    db = get_db()
    try:
        cur = db.cursor()
        cur.execute("UPDATE admin_users SET last_login_at=NOW() WHERE id=%s", (user["id"],))
        cur.execute("INSERT INTO admin_login_events (username,remote_addr,succeeded) VALUES (%s,%s,1)", (username[:64], remote_addr))
        db.commit()
    finally:
        db.close()
    token = issue_token({"sub": str(user["id"]), "role": user["role"], "kind": "admin"})
    return jsonify(token=token, user={"username": user["username"], "role": user["role"]})


@app.get("/api/config")
def public_config():
    products = query_all(
        "SELECT id, code, title, step_count AS steps, price_fen, status FROM step_products "
        "WHERE status='active' ORDER BY sort_order, id"
    )
    settings_rows = query_all("SELECT setting_key, setting_value FROM app_settings")
    settings = {row["setting_key"]: as_json(row["setting_value"]) for row in settings_rows if row["setting_key"] in {"ad_revive", "ad_stamina_pass", "game_rules", "retention_rewards"}}
    stamina_products = query_all(
        "SELECT id, code, title, stamina_amount, price_fen, status, is_first_charge FROM stamina_products "
        "WHERE status='active' ORDER BY sort_order, id"
    )
    product_bonus_rows = query_all(
        "SELECT b.product_id,b.item_code,b.quantity,c.title AS item_title,c.icon FROM stamina_product_bonus_items b "
        "JOIN stamina_products p ON p.id=b.product_id JOIN powerup_catalog c ON c.code=b.item_code "
        "WHERE p.status='active' ORDER BY c.sort_order"
    )
    bonuses = {}
    for item in product_bonus_rows:
        bonuses.setdefault(item["product_id"],[]).append({"item_code":item["item_code"],"title":item["item_title"],"icon":item["icon"],"quantity":item["quantity"]})
    for product in stamina_products:
        product["bonus_items"] = bonuses.get(product["id"],[])
    powerups = query_all("SELECT code,title,description,icon,status FROM powerup_catalog WHERE status='active' ORDER BY sort_order")
    def configured(name):
        value = os.getenv(name, "").strip().lower()
        return bool(value and not value.startswith(("your-", "replace-with")) and "example.com" not in value)

    return jsonify(
        products=products, stamina_products=stamina_products, powerups=powerups, settings=settings,
        integrations={"wechat_login": configured("WECHAT_APP_ID") and configured("WECHAT_APP_SECRET"),
                      "wechat_pay": all(configured(key) for key in ("WECHAT_APP_ID","WECHAT_MCH_ID","WECHAT_PAY_NOTIFY_URL","WECHAT_PAY_PRIVATE_KEY_PATH","WECHAT_PAY_CERT_SERIAL","WECHAT_PAY_PLATFORM_CERT_PATH","WECHAT_PAY_PLATFORM_CERT_SERIAL","WECHAT_PAY_API_V3_KEY")) and os.path.isfile(os.getenv("WECHAT_PAY_PRIVATE_KEY_PATH","")) and os.path.isfile(os.getenv("WECHAT_PAY_PLATFORM_CERT_PATH","")),
                      "rewarded_ad": bool((settings.get("ad_revive") or {}).get("ad_unit_id") or (settings.get("ad_stamina_pass") or {}).get("ad_unit_id"))},
    )


def add_powerups(cursor, player_id, item_code, quantity, event_type, reference_no):
    if quantity <= 0:
        raise ValueError("奖励数量必须大于 0")
    cursor.execute("SELECT code FROM powerup_catalog WHERE code=%s AND status='active'", (item_code,))
    if not cursor.fetchone():
        raise ValueError("道具不存在或已下架")
    cursor.execute(
        "INSERT INTO player_powerups (player_id,item_code,quantity) VALUES (%s,%s,%s) "
        "ON DUPLICATE KEY UPDATE quantity=quantity+VALUES(quantity)", (player_id,item_code,quantity),
    )
    cursor.execute("SELECT quantity FROM player_powerups WHERE player_id=%s AND item_code=%s", (player_id,item_code))
    balance_row = cursor.fetchone()
    balance = balance_row["quantity"] if isinstance(balance_row,dict) else balance_row[0]
    cursor.execute(
        "INSERT INTO powerup_ledger (player_id,item_code,delta,balance_after,event_type,reference_no) "
        "VALUES (%s,%s,%s,%s,%s,%s)", (player_id,item_code,quantity,balance,event_type,reference_no),
    )
    return balance


@app.get("/api/leaderboard")
def leaderboard():
    period = request.args.get("period", "weekly")
    if period not in {"daily", "weekly", "alltime"}:
        return jsonify(error="排行周期无效"), 400
    where = ""
    if period == "daily":
        where = "AND s.ended_at >= UTC_DATE()"
    elif period == "weekly":
        where = "AND s.ended_at >= DATE_SUB(UTC_DATE(), INTERVAL WEEKDAY(UTC_DATE()) DAY)"
    rows = query_all(
        "SELECT p.id,p.nickname,MAX(s.score) AS best_score,COUNT(s.id) AS games "
        "FROM game_sessions s JOIN players p ON p.id=s.player_id "
        f"WHERE s.ended_at IS NOT NULL AND s.review_status IN ('normal','approved') {where} AND p.status='active' "
        "GROUP BY p.id,p.nickname ORDER BY best_score DESC,MIN(s.ended_at) ASC LIMIT 100"
    )
    return jsonify(period=period,rows=rows)


def friend_ids(cursor, player_id):
    cursor.execute(
        "SELECT CASE WHEN player_low_id=%s THEN player_high_id ELSE player_low_id END AS friend_id "
        "FROM player_friendships WHERE player_low_id=%s OR player_high_id=%s",
        (player_id,player_id,player_id),
    )
    return [int(row["friend_id"]) for row in cursor.fetchall()]


def ensure_friend_code(player_id):
    db = get_db()
    try:
        db.start_transaction()
        cur = db.cursor(dictionary=True)
        cur.execute("SELECT friend_code FROM players WHERE id=%s AND status='active' FOR UPDATE", (player_id,))
        player = cur.fetchone()
        if not player:
            db.rollback()
            return None
        code = player["friend_code"]
        if not code:
            for _ in range(5):
                code = uuid.uuid4().hex[:12].upper()
                cur.execute("SELECT id FROM players WHERE friend_code=%s", (code,))
                if not cur.fetchone():
                    cur.execute("UPDATE players SET friend_code=%s WHERE id=%s", (code,player_id))
                    break
            else:
                raise RuntimeError("could not allocate a unique friend code")
        db.commit()
        return code
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def friend_scores(cursor, player_id, score_date):
    ids = [player_id, *friend_ids(cursor,player_id)]
    placeholders = ",".join(["%s"] * len(ids))
    cursor.execute(
        "SELECT p.id,p.nickname,MAX(s.score) AS best_score,COUNT(s.id) AS games,MIN(s.ended_at) AS first_finished_at "
        "FROM players p JOIN game_sessions s ON s.player_id=p.id "
        f"WHERE p.id IN ({placeholders}) AND p.status='active' AND s.review_status IN ('normal','approved') AND s.ended_at >= %s AND s.ended_at < DATE_ADD(%s,INTERVAL 1 DAY) "
        "GROUP BY p.id,p.nickname ORDER BY best_score DESC,first_finished_at ASC,p.id ASC",
        (*ids,score_date,score_date),
    )
    return cursor.fetchall()


@app.get("/api/player/friends")
@require_auth(required_kind="player")
def player_friends():
    player_id = int(request.actor["sub"])
    code = ensure_friend_code(player_id)
    if not code:
        return jsonify(error="玩家账号不可用"),404
    rows = query_all(
        "SELECT p.id,p.nickname,p.friend_code FROM player_friendships f "
        "JOIN players p ON p.id=CASE WHEN f.player_low_id=%s THEN f.player_high_id ELSE f.player_low_id END "
        "WHERE f.player_low_id=%s OR f.player_high_id=%s ORDER BY p.nickname,p.id",
        (player_id,player_id,player_id),
    )
    return jsonify(player_id=player_id,friend_code=code,friends=rows)


@app.post("/api/player/friends")
@require_auth(required_kind="player")
def add_player_friend():
    player_id = int(request.actor["sub"])
    code = str((request.get_json(silent=True) or {}).get("friend_code","")).strip().upper()
    if len(code) != 12 or not code.isalnum():
        return jsonify(error="请输入 12 位好友码"),400
    db = get_db()
    try:
        db.start_transaction()
        cur = db.cursor(dictionary=True)
        cur.execute("SELECT id FROM players WHERE friend_code=%s AND status='active'",(code,))
        friend = cur.fetchone()
        if not friend:
            db.rollback(); return jsonify(error="没有找到这个好友码"),404
        friend_id = int(friend["id"])
        if friend_id == player_id:
            db.rollback(); return jsonify(error="不能添加自己的好友码"),400
        low,high = sorted((player_id,friend_id))
        cur.execute("SELECT COUNT(*) AS total FROM player_friendships WHERE player_low_id=%s OR player_high_id=%s",(player_id,player_id))
        if int(cur.fetchone()["total"]) >= 50:
            db.rollback(); return jsonify(error="好友数量已到上限（50 人）"),409
        cur.execute("INSERT IGNORE INTO player_friendships (player_low_id,player_high_id) VALUES (%s,%s)",(low,high))
        if cur.rowcount == 0:
            db.rollback(); return jsonify(error="已经是好友了"),409
        db.commit()
    except Exception:
        db.rollback(); raise
    finally:
        db.close()
    return jsonify(ok=True,friend_id=friend_id),201


@app.delete("/api/player/friends/<int:friend_id>")
@require_auth(required_kind="player")
def remove_player_friend(friend_id):
    player_id = int(request.actor["sub"])
    low,high = sorted((player_id,friend_id))
    db = get_db()
    try:
        cur = db.cursor()
        cur.execute("DELETE FROM player_friendships WHERE player_low_id=%s AND player_high_id=%s",(low,high))
        db.commit()
        removed = cur.rowcount
    finally:
        db.close()
    return (jsonify(ok=True),200) if removed else (jsonify(error="好友关系不存在"),404)


@app.get("/api/player/friends/leaderboard")
@require_auth(required_kind="player")
def player_friend_leaderboard():
    player_id = int(request.actor["sub"])
    today = datetime.utcnow().date()
    yesterday = today - timedelta(days=1)
    db = get_db()
    try:
        cur = db.cursor(dictionary=True)
        today_rows = friend_scores(cur,player_id,today)
        yesterday_rows = friend_scores(cur,player_id,yesterday)
        cur.execute("SELECT COUNT(*) AS claimed FROM friend_daily_rewards WHERE player_id=%s AND reward_date=%s",(player_id,yesterday))
        already_claimed = bool(cur.fetchone()["claimed"])
    finally:
        db.close()
    settings = query_one("SELECT setting_value FROM app_settings WHERE setting_key='friend_daily_reward'")
    reward_items = (as_json(settings["setting_value"]) if settings else {}).get("items",[])
    reward_items = [item for item in reward_items if isinstance(item,dict) and int(item.get("quantity",0)) > 0]
    for item in reward_items:
        item_row = query_one("SELECT title,icon FROM powerup_catalog WHERE code=%s AND status='active'",(item.get("item_code"),))
        item["title"] = item_row["title"] if item_row else str(item.get("item_code","道具"))
        item["icon"] = item_row["icon"] if item_row else "🎁"
    return jsonify(player_id=player_id,friend_code=ensure_friend_code(player_id),today=today_rows,yesterday_date=yesterday.isoformat(),
                   yesterday_winner=yesterday_rows[0] if yesterday_rows else None,
                   yesterday_is_me=bool(yesterday_rows and int(yesterday_rows[0]["id"]) == player_id),
                   yesterday_reward_claimed=already_claimed,reward_items=reward_items)


@app.post("/api/player/friends/daily-reward/claim")
@require_auth(required_kind="player")
def claim_friend_daily_reward():
    player_id = int(request.actor["sub"])
    reward_date = datetime.utcnow().date() - timedelta(days=1)
    db = get_db()
    try:
        db.start_transaction()
        cur = db.cursor(dictionary=True)
        cur.execute("SELECT id FROM players WHERE id=%s AND status='active' FOR UPDATE",(player_id,))
        if not cur.fetchone():
            db.rollback(); return jsonify(error="玩家账号不可用"),404
        rows = friend_scores(cur,player_id,reward_date)
        if not rows or int(rows[0]["id"]) != player_id:
            db.rollback(); return jsonify(error="昨天的好友榜第一名不是你，或还没有有效成绩"),409
        settings = query_one("SELECT setting_value FROM app_settings WHERE setting_key='friend_daily_reward'")
        reward_items = (as_json(settings["setting_value"]) if settings else {}).get("items",[])
        reward_items = [item for item in reward_items if isinstance(item,dict) and int(item.get("quantity",0)) > 0]
        if not reward_items:
            db.rollback(); return jsonify(error="好友榜奖励尚未配置"),503
        cur.execute("INSERT INTO friend_daily_rewards (player_id,reward_date,reward_items) VALUES (%s,%s,%s)",
                    (player_id,reward_date,json.dumps(reward_items,separators=(",",":"))))
        reward_id = cur.lastrowid
        for item in reward_items:
            add_powerups(cur,player_id,str(item["item_code"]),int(item["quantity"]),"friend_daily_reward",
                         f"friend-day-{reward_date.isoformat()}-{player_id}-{item['item_code']}")
        db.commit()
    except mysql.connector.IntegrityError:
        db.rollback(); return jsonify(error="昨天的好友榜礼包已领取"),409
    except (KeyError,TypeError,ValueError):
        db.rollback(); return jsonify(error="好友榜奖励配置无效"),503
    except Exception:
        db.rollback(); raise
    finally:
        db.close()
    return jsonify(ok=True,reward_date=reward_date.isoformat(),reward_items=reward_items,reward_id=reward_id)


@app.get("/api/player/retention")
@require_auth(required_kind="player")
def player_retention():
    player_id = int(request.actor["sub"])
    rules = query_one("SELECT setting_value FROM app_settings WHERE setting_key='retention_rewards'")
    rules = as_json(rules["setting_value"]) if rules else {}
    today = query_one("SELECT UTC_DATE() AS day") ["day"]
    checked = query_one("SELECT id FROM daily_checkins WHERE player_id=%s AND checkin_date=%s", (player_id,today))
    progress = query_one(
        "SELECT COUNT(*) AS games,COALESCE(MAX(score),0) AS best,COALESCE(SUM(score),0) AS total "
        "FROM game_sessions WHERE player_id=%s AND started_at>=UTC_DATE() AND started_at<DATE_ADD(UTC_DATE(),INTERVAL 1 DAY) AND (ended_at IS NULL OR review_status IN ('normal','approved'))", (player_id,),
    )
    tasks = [
        ("play_1", "完成 1 局", min(1,int(progress["games"])),1,rules.get("task_play_item","bomb"),int(rules.get("task_play_quantity",1))),
        ("score_100", "单局达到 100 分", min(100,int(progress["best"])),100,rules.get("task_score_item","freeze"),int(rules.get("task_score_quantity",1))),
        ("daily_score_500", "今日累计 500 分", min(500,int(progress["total"])),500,rules.get("task_score_item","freeze"),int(rules.get("task_score_quantity",1))),
    ]
    claimed = {row["task_code"] for row in query_all("SELECT task_code FROM daily_task_claims WHERE player_id=%s AND task_date=%s",(player_id,today))}
    task_rows = []
    for code,title,value,target,item,quantity in tasks:
        item_row = query_one("SELECT title,icon FROM powerup_catalog WHERE code=%s", (item,))
        task_rows.append({"code":code,"title":title,"progress":value,"target":target,"claimed":code in claimed,"reward_item_code":item,"reward_title":item_row["title"] if item_row else item,"reward_icon":item_row["icon"] if item_row else "🎁","reward_quantity":quantity,"complete":value>=target})
    recent = query_all("SELECT checkin_date FROM daily_checkins WHERE player_id=%s AND checkin_date>=DATE_SUB(%s,INTERVAL 6 DAY) ORDER BY checkin_date DESC",(player_id,today))
    streak_dates = {row["checkin_date"] for row in recent}
    streak = 0
    for offset in range(7):
        if today - timedelta(days=offset) in streak_dates: streak += 1
        else: break
    item = rules.get("checkin_item","hammer")
    item_row = query_one("SELECT title,icon FROM powerup_catalog WHERE code=%s",(item,))
    return jsonify(today=str(today),checked_in=bool(checked),streak=streak,checkin_reward={"item_code":item,"title":item_row["title"] if item_row else item,"icon":item_row["icon"] if item_row else "🎁","quantity":int(rules.get("checkin_quantity",1))},tasks=task_rows)


@app.post("/api/player/checkin")
@require_auth(required_kind="player")
def player_checkin():
    player_id = int(request.actor["sub"])
    config = query_one("SELECT setting_value FROM app_settings WHERE setting_key='retention_rewards'")
    config = as_json(config["setting_value"]) if config else {}
    item = config.get("checkin_item","hammer")
    quantity = max(1,min(100,int(config.get("checkin_quantity",1))))
    db = get_db()
    try:
        db.start_transaction()
        cur = db.cursor()
        cur.execute("INSERT INTO daily_checkins (player_id,checkin_date,reward_item_code,reward_quantity) VALUES (%s,UTC_DATE(),%s,%s)",(player_id,item,quantity))
        add_powerups(cur,player_id,item,quantity,"event_reward",f"checkin-{player_id}-{datetime.utcnow().date()}")
        db.commit()
    except mysql.connector.IntegrityError as error:
        db.rollback()
        if error.errno == 1062: return jsonify(error="今天已经签到过了"),409
        raise
    finally:
        db.close()
    return jsonify(ok=True,item_code=item,quantity=quantity)


@app.post("/api/player/tasks/<task_code>/claim")
@require_auth(required_kind="player")
def claim_daily_task(task_code):
    player_id = int(request.actor["sub"])
    db = get_db()
    try:
        db.start_transaction()
        cur = db.cursor(dictionary=True)
        cur.execute("SELECT setting_value FROM app_settings WHERE setting_key='retention_rewards'")
        raw = cur.fetchone()
        rules = as_json(raw["setting_value"]) if raw else {}
        cur.execute("SELECT COUNT(*) AS games,COALESCE(MAX(score),0) AS best,COALESCE(SUM(score),0) AS total FROM game_sessions WHERE player_id=%s AND started_at>=UTC_DATE() AND started_at<DATE_ADD(UTC_DATE(),INTERVAL 1 DAY) AND (ended_at IS NULL OR review_status IN ('normal','approved'))",(player_id,))
        stats = cur.fetchone()
        options = {
            "play_1": (int(stats["games"]),1,rules.get("task_play_item","bomb"),int(rules.get("task_play_quantity",1))),
            "score_100": (int(stats["best"]),100,rules.get("task_score_item","freeze"),int(rules.get("task_score_quantity",1))),
            "daily_score_500": (int(stats["total"]),500,rules.get("task_score_item","freeze"),int(rules.get("task_score_quantity",1))),
        }
        if task_code not in options:
            db.rollback(); return jsonify(error="任务不存在"),404
        progress,target,item,quantity=options[task_code]
        if progress < target:
            db.rollback(); return jsonify(error="任务还没有完成"),400
        cur.execute("INSERT INTO daily_task_claims (player_id,task_date,task_code,reward_item_code,reward_quantity) VALUES (%s,UTC_DATE(),%s,%s,%s)",(player_id,task_code,item,quantity))
        add_powerups(cur,player_id,item,quantity,"event_reward",f"task-{player_id}-{datetime.utcnow().date()}-{task_code}")
        db.commit()
    except mysql.connector.IntegrityError as error:
        db.rollback()
        if error.errno == 1062: return jsonify(error="这个任务今天已经领过奖励"),409
        raise
    finally:
        db.close()
    return jsonify(ok=True,item_code=item,quantity=quantity)


ACHIEVEMENT_DEFINITIONS = [
    {"code":"first_game","title":"初次开局","description":"完成第一局游戏","metric":"games","target":1,"item":"hammer","quantity":1},
    {"code":"games_10","title":"常来看看","description":"累计完成 10 局","metric":"games","target":10,"item":"bomb","quantity":2},
    {"code":"games_50","title":"水果熟手","description":"累计完成 50 局","metric":"games","target":50,"item":"freeze","quantity":3},
    {"code":"score_1000","title":"小有成就","description":"单局达到 1,000 分","metric":"best_score","target":1000,"item":"bomb","quantity":1},
    {"code":"score_5000","title":"合成高手","description":"单局达到 5,000 分","metric":"best_score","target":5000,"item":"hammer","quantity":3},
    {"code":"fruit_3","title":"水果收藏家","description":"合成到等级 3 的水果","metric":"max_fruit_level","target":3,"item":"freeze","quantity":1},
    {"code":"fruit_6","title":"大果达人","description":"合成到等级 6 的水果","metric":"max_fruit_level","target":6,"item":"bomb","quantity":2},
    {"code":"fruit_9","title":"西瓜大师","description":"合成到西瓜","metric":"max_fruit_level","target":9,"item":"hammer","quantity":5},
]


def achievement_snapshot(cursor, player_id):
    cursor.execute(
        "SELECT COUNT(*) AS games,COALESCE(MAX(score),0) AS best_score,COALESCE(MAX(max_fruit_level),0) AS max_fruit_level "
        "FROM game_sessions WHERE player_id=%s AND ended_at IS NOT NULL AND review_status IN ('normal','approved')",
        (player_id,),
    )
    stats = cursor.fetchone()
    cursor.execute("SELECT achievement_code FROM player_achievement_claims WHERE player_id=%s",(player_id,))
    claimed = {row["achievement_code"] for row in cursor.fetchall()}
    achievements = []
    for definition in ACHIEVEMENT_DEFINITIONS:
        progress = int(stats[definition["metric"]])
        item = query_one("SELECT title,icon FROM powerup_catalog WHERE code=%s",(definition["item"],))
        achievements.append({**definition,"progress":min(progress,definition["target"]),"complete":progress>=definition["target"],
                             "claimed":definition["code"] in claimed,"reward_title":item["title"] if item else definition["item"],
                             "reward_icon":item["icon"] if item else "🎁"})
    return achievements,int(stats["max_fruit_level"])


@app.get("/api/player/achievements")
@require_auth(required_kind="player")
def player_achievements():
    player_id = int(request.actor["sub"])
    db = get_db()
    try:
        cur = db.cursor(dictionary=True)
        achievements,max_fruit_level = achievement_snapshot(cur,player_id)
    finally:
        db.close()
    album = [{"level":level,"emoji":["🍒","🍓","🍇","🍊","🍎","🍐","🍑","🍍","🥥","🍉"][level],"unlocked":level<=max_fruit_level} for level in range(10)]
    return jsonify(achievements=achievements,album=album)


@app.post("/api/player/achievements/<achievement_code>/claim")
@require_auth(required_kind="player")
def claim_achievement(achievement_code):
    definition = next((item for item in ACHIEVEMENT_DEFINITIONS if item["code"] == achievement_code),None)
    if not definition:
        return jsonify(error="成就不存在"),404
    player_id = int(request.actor["sub"])
    db = get_db()
    try:
        db.start_transaction()
        cur = db.cursor(dictionary=True)
        cur.execute("SELECT id FROM players WHERE id=%s AND status='active' FOR UPDATE",(player_id,))
        if not cur.fetchone():
            db.rollback(); return jsonify(error="玩家账号不可用"),404
        cur.execute("SELECT COUNT(*) AS games,COALESCE(MAX(score),0) AS best_score,COALESCE(MAX(max_fruit_level),0) AS max_fruit_level FROM game_sessions WHERE player_id=%s AND ended_at IS NOT NULL AND review_status IN ('normal','approved')",(player_id,))
        stats = cur.fetchone()
        if int(stats[definition["metric"]]) < definition["target"]:
            db.rollback(); return jsonify(error="成就还没有完成"),409
        cur.execute("INSERT INTO player_achievement_claims (player_id,achievement_code,reward_item_code,reward_quantity) VALUES (%s,%s,%s,%s)",(player_id,achievement_code,definition["item"],definition["quantity"]))
        balance = add_powerups(cur,player_id,definition["item"],definition["quantity"],"achievement_reward",f"achievement-{player_id}-{achievement_code}")
        db.commit()
    except mysql.connector.IntegrityError:
        db.rollback(); return jsonify(error="这个成就奖励已领取"),409
    except Exception:
        db.rollback(); raise
    finally:
        db.close()
    return jsonify(ok=True,item_code=definition["item"],quantity=definition["quantity"],balance=balance)


def daily_challenge_state(player_id, cursor=None):
    settings = query_one("SELECT setting_value FROM app_settings WHERE setting_key='daily_challenge'")
    config = as_json(settings["setting_value"]) if settings else {"score_target":1000,"reward_item":"freeze","reward_quantity":1}
    today = datetime.utcnow().date()
    if cursor:
        cursor.execute("SELECT COALESCE(MAX(score),0) AS best FROM game_sessions WHERE player_id=%s AND ended_at>=UTC_DATE() AND ended_at<DATE_ADD(UTC_DATE(),INTERVAL 1 DAY) AND review_status IN ('normal','approved')",(player_id,))
        best = int(cursor.fetchone()["best"])
    else:
        row = query_one("SELECT COALESCE(MAX(score),0) AS best FROM game_sessions WHERE player_id=%s AND ended_at>=UTC_DATE() AND ended_at<DATE_ADD(UTC_DATE(),INTERVAL 1 DAY) AND review_status IN ('normal','approved')",(player_id,))
        best = int(row["best"])
    target = max(1,min(1_000_000,int(config.get("score_target",1000))))
    item = str(config.get("reward_item","freeze"))
    quantity = max(1,min(100,int(config.get("reward_quantity",1))))
    claimed = query_one("SELECT id FROM daily_challenge_claims WHERE player_id=%s AND challenge_date=%s",(player_id,today))
    item_row = query_one("SELECT title,icon FROM powerup_catalog WHERE code=%s",(item,))
    return {"date":today.isoformat(),"progress":min(best,target),"best_score":best,"target":target,"complete":best>=target,
            "claimed":bool(claimed),"reward_item":item,"reward_title":item_row["title"] if item_row else item,
            "reward_icon":item_row["icon"] if item_row else "🎁","reward_quantity":quantity}


@app.get("/api/player/daily-challenge")
@require_auth(required_kind="player")
def player_daily_challenge():
    return jsonify(daily_challenge_state(int(request.actor["sub"])))


@app.post("/api/player/daily-challenge/claim")
@require_auth(required_kind="player")
def claim_daily_challenge():
    player_id = int(request.actor["sub"])
    db = get_db()
    try:
        db.start_transaction()
        cur = db.cursor(dictionary=True)
        cur.execute("SELECT id FROM players WHERE id=%s AND status='active' FOR UPDATE",(player_id,))
        if not cur.fetchone():
            db.rollback(); return jsonify(error="玩家账号不可用"),404
        state = daily_challenge_state(player_id,cur)
        if not state["complete"]:
            db.rollback(); return jsonify(error="每日挑战还没有完成"),409
        cur.execute("INSERT INTO daily_challenge_claims (player_id,challenge_date,reward_item_code,reward_quantity) VALUES (%s,UTC_DATE(),%s,%s)",(player_id,state["reward_item"],state["reward_quantity"]))
        balance = add_powerups(cur,player_id,state["reward_item"],state["reward_quantity"],"challenge_reward",f"challenge-{player_id}-{state['date']}")
        db.commit()
    except mysql.connector.IntegrityError:
        db.rollback(); return jsonify(error="今天的挑战奖励已经领过了"),409
    except Exception:
        db.rollback(); raise
    finally:
        db.close()
    return jsonify(ok=True,item_code=state["reward_item"],quantity=state["reward_quantity"],balance=balance)


@app.post("/api/player/redeem")
@require_auth(required_kind="player")
def redeem_code():
    player_id = int(request.actor["sub"])
    code = str((request.get_json(silent=True) or {}).get("code","")).strip().upper()
    if not code or len(code)>32:
        return jsonify(error="兑换码格式不正确"),400
    db = get_db()
    try:
        db.start_transaction()
        cur = db.cursor(dictionary=True)
        cur.execute("SELECT * FROM redeem_codes WHERE code=%s FOR UPDATE",(code,))
        gift = cur.fetchone()
        now = datetime.utcnow()
        if not gift or gift["status"] != "active" or gift["starts_at"] > now or gift["ends_at"] < now:
            db.rollback(); return jsonify(error="兑换码不存在、未开始或已过期"),404
        if gift["max_claims"] and gift["claim_count"] >= gift["max_claims"]:
            db.rollback(); return jsonify(error="兑换码已领完"),409
        cur.execute("INSERT INTO redeem_code_claims (code_id,player_id,reward_item_code,reward_quantity) VALUES (%s,%s,%s,%s)",(gift["id"],player_id,gift["reward_item_code"],gift["reward_quantity"]))
        cur.execute("UPDATE redeem_codes SET claim_count=claim_count+1 WHERE id=%s",(gift["id"],))
        balance = add_powerups(cur,player_id,gift["reward_item_code"],gift["reward_quantity"],"redeem_reward",f"redeem-{gift['id']}-{player_id}")
        db.commit()
    except mysql.connector.IntegrityError as error:
        db.rollback()
        if error.errno == 1062: return jsonify(error="你已经兑换过这个礼包码"),409
        raise
    except Exception:
        db.rollback(); raise
    finally:
        db.close()
    return jsonify(ok=True,item_code=gift["reward_item_code"],quantity=gift["reward_quantity"],balance=balance)


@app.get("/api/announcements")
@require_auth(required_kind="player")
def player_announcements():
    return jsonify(query_all("SELECT id,title,body,starts_at,ends_at FROM game_announcements WHERE status='active' AND starts_at<=UTC_TIMESTAMP() AND ends_at>=UTC_TIMESTAMP() ORDER BY created_at DESC LIMIT 20"))


SUPPORT_UPLOAD_DIR = os.path.join(os.path.dirname(__file__),"uploads","support")


@app.post("/api/player/support")
@require_auth(required_kind="player")
def create_support_ticket():
    player_id = int(request.actor["sub"])
    message = str(request.form.get("message","") if request.files else (request.get_json(silent=True) or {}).get("message","")).strip()
    if not message or len(message)>2000:
        return jsonify(error="请填写 1–2000 字的问题描述"),400
    uploaded = request.files.get("screenshot")
    attachment_path = attachment_name = None
    if uploaded and uploaded.filename:
        header = uploaded.stream.read(16)
        uploaded.stream.seek(0)
        if header.startswith(b"\x89PNG\r\n\x1a\n"):
            extension="png"
        elif header.startswith(b"\xff\xd8\xff"):
            extension="jpg"
        elif header[:4]==b"RIFF" and header[8:12]==b"WEBP":
            extension="webp"
        else:
            return jsonify(error="截图仅支持 PNG、JPG 或 WebP 图片"),400
        os.makedirs(SUPPORT_UPLOAD_DIR,exist_ok=True)
        stored_name=f"{uuid.uuid4().hex}.{extension}"
        uploaded.save(os.path.join(SUPPORT_UPLOAD_DIR,stored_name))
        attachment_path=stored_name
        attachment_name=secure_filename(uploaded.filename)[:255] or stored_name
    db=get_db()
    try:
        cur=db.cursor()
        cur.execute("INSERT INTO support_tickets (player_id,message,attachment_path,attachment_name) VALUES (%s,%s,%s,%s)",(player_id,message,attachment_path,attachment_name))
        ticket_id=cur.lastrowid
        db.commit()
    except Exception:
        db.rollback()
        if attachment_path:
            try: os.remove(os.path.join(SUPPORT_UPLOAD_DIR,attachment_path))
            except OSError: pass
        raise
    finally:
        db.close()
    return jsonify(ok=True,ticket_id=ticket_id),201


@app.post("/api/player/deletion-request")
@require_auth(required_kind="player")
def request_player_deletion():
    player_id = int(request.actor["sub"])
    db = get_db()
    try:
        cur = db.cursor()
        cur.execute("INSERT INTO player_deletion_requests (player_id) VALUES (%s)",(player_id,))
        db.commit()
    except mysql.connector.IntegrityError as error:
        db.rollback()
        if error.errno == 1062: return jsonify(error="已有账号注销申请正在处理"),409
        raise
    finally:
        db.close()
    return jsonify(ok=True,message="已提交账号注销申请"),202


@app.get("/api/admin/events")
@require_auth("owner")
def admin_events():
    rows = query_all(
        "SELECT e.id,e.code,e.title,e.description,e.starts_at,e.ends_at,e.reward_item_code,e.reward_quantity,e.reward_pool,e.claim_mode,e.status, "
        "p.title AS reward_title,COALESCE(c.claim_count,0) AS claim_count "
        "FROM game_events e JOIN powerup_catalog p ON p.code=e.reward_item_code "
        "LEFT JOIN (SELECT event_id,COUNT(*) AS claim_count FROM event_claims GROUP BY event_id) c ON c.event_id=e.id "
        "ORDER BY e.created_at DESC"
    )
    for row in rows:
        row["reward_pool"] = as_json(row.get("reward_pool")) or []
        if row["reward_pool"]:
            row["reward_title"] = "随机礼包"
    return jsonify(rows)


@app.get("/api/admin/redeem-codes")
@require_auth("owner")
def admin_redeem_codes():
    return jsonify(query_all("SELECT c.*,p.title AS reward_title,p.icon AS reward_icon FROM redeem_codes c JOIN powerup_catalog p ON p.code=c.reward_item_code ORDER BY c.created_at DESC LIMIT 200"))


@app.post("/api/admin/redeem-codes")
@require_auth("owner")
def create_redeem_code():
    data=request.get_json(silent=True) or {}
    code=str(data.get("code","")).strip().upper()
    title=str(data.get("title","")).strip()[:100]
    item=str(data.get("reward_item_code","")).strip()
    try:
        quantity=max(1,min(100,int(data.get("reward_quantity",1))))
        max_claims=max(0,min(1_000_000,int(data.get("max_claims",0))))
        starts=parse_event_datetime(data.get("starts_at")); ends=parse_event_datetime(data.get("ends_at"))
    except (TypeError,ValueError):
        return jsonify(error="兑换码数量或时间格式无效"),400
    if not code or len(code)>32 or not code.replace("-","").isalnum() or not title or ends<=starts:
        return jsonify(error="兑换码、名称或有效期不合法"),400
    if not query_one("SELECT code FROM powerup_catalog WHERE code=%s AND status='active'",(item,)):
        return jsonify(error="礼包道具不存在或已停用"),400
    status=str(data.get("status","active"))
    if status not in {"active","inactive"}:
        return jsonify(error="兑换码状态无效"),400
    try:
        db=get_db(); cur=db.cursor(); cur.execute("INSERT INTO redeem_codes (code,title,reward_item_code,reward_quantity,max_claims,starts_at,ends_at,status) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",(code,title,item,quantity,max_claims,starts,ends,status)); db.commit()
    except mysql.connector.IntegrityError:
        return jsonify(error="兑换码已经存在"),409
    finally:
        if 'db' in locals(): db.close()
    return jsonify(ok=True),201


@app.patch("/api/admin/redeem-codes/<int:code_id>")
@require_auth("owner")
def update_redeem_code(code_id):
    status=str((request.get_json(silent=True) or {}).get("status",""))
    if status not in {"active","inactive"}:
        return jsonify(error="兑换码状态无效"),400
    db=get_db()
    try:
        cur=db.cursor(); cur.execute("UPDATE redeem_codes SET status=%s WHERE id=%s",(status,code_id)); db.commit()
        if cur.rowcount==0 and not query_one("SELECT id FROM redeem_codes WHERE id=%s",(code_id,)):
            return jsonify(error="兑换码不存在"),404
    finally: db.close()
    return jsonify(ok=True)


@app.get("/api/admin/announcements")
@require_auth("owner")
def admin_announcements():
    return jsonify(query_all("SELECT * FROM game_announcements ORDER BY created_at DESC LIMIT 200"))


@app.post("/api/admin/announcements")
@require_auth("owner")
def create_announcement():
    data=request.get_json(silent=True) or {}
    title=str(data.get("title","")).strip()[:120]
    body=str(data.get("body","")).strip()[:10000]
    try: starts=parse_event_datetime(data.get("starts_at")); ends=parse_event_datetime(data.get("ends_at"))
    except (TypeError,ValueError): return jsonify(error="公告时间格式无效"),400
    status=str(data.get("status","active"))
    if not title or not body or starts>=ends or status not in {"active","inactive"}:
        return jsonify(error="请填写公告标题、内容和有效时间"),400
    db=get_db()
    try:
        cur=db.cursor(); cur.execute("INSERT INTO game_announcements (title,body,status,starts_at,ends_at) VALUES (%s,%s,%s,%s,%s)",(title,body,status,starts,ends)); db.commit()
    finally: db.close()
    return jsonify(ok=True),201


@app.patch("/api/admin/announcements/<int:announcement_id>")
@require_auth("owner")
def update_announcement(announcement_id):
    status=str((request.get_json(silent=True) or {}).get("status",""))
    if status not in {"active","inactive"}:
        return jsonify(error="公告状态无效"),400
    db=get_db()
    try:
        cur=db.cursor(); cur.execute("UPDATE game_announcements SET status=%s WHERE id=%s",(status,announcement_id)); db.commit()
        if cur.rowcount==0 and not query_one("SELECT id FROM game_announcements WHERE id=%s",(announcement_id,)):
            return jsonify(error="公告不存在"),404
    finally: db.close()
    return jsonify(ok=True)


@app.get("/api/admin/support-tickets")
@require_auth("owner")
def admin_support_tickets():
    return jsonify(query_all("SELECT t.id,t.player_id,t.message,t.attachment_path,t.attachment_name,t.status,t.created_at,t.updated_at,p.nickname,p.openid FROM support_tickets t JOIN players p ON p.id=t.player_id ORDER BY t.created_at DESC LIMIT 200"))


@app.patch("/api/admin/support-tickets/<int:ticket_id>")
@require_auth("owner")
def update_support_ticket(ticket_id):
    status=str((request.get_json(silent=True) or {}).get("status",""))
    if status not in {"open","in_progress","resolved"}:
        return jsonify(error="反馈状态无效"),400
    db=get_db()
    try:
        cur=db.cursor(); cur.execute("UPDATE support_tickets SET status=%s WHERE id=%s",(status,ticket_id)); db.commit()
        if cur.rowcount==0 and not query_one("SELECT id FROM support_tickets WHERE id=%s",(ticket_id,)):
            return jsonify(error="反馈不存在"),404
    finally: db.close()
    return jsonify(ok=True)


@app.get("/api/admin/support-tickets/<int:ticket_id>/attachment")
@require_auth("owner")
def admin_support_attachment(ticket_id):
    row=query_one("SELECT attachment_path FROM support_tickets WHERE id=%s",(ticket_id,))
    if not row or not row["attachment_path"]:
        return jsonify(error="没有截图附件"),404
    filename=secure_filename(os.path.basename(row["attachment_path"]))
    path=os.path.join(SUPPORT_UPLOAD_DIR,filename)
    if not filename or not os.path.isfile(path):
        return jsonify(error="截图附件不存在"),404
    return send_file(path,as_attachment=False)


@app.get("/api/admin/game-reviews")
@require_auth("owner")
def admin_game_reviews():
    return jsonify(query_all("SELECT s.id,s.session_no,s.player_id,p.nickname,s.score,s.steps_used,s.max_fruit_level,s.review_reason,s.started_at,s.ended_at FROM game_sessions s JOIN players p ON p.id=s.player_id WHERE s.review_status='flagged' ORDER BY s.ended_at DESC LIMIT 200"))


@app.post("/api/admin/game-reviews/<int:session_id>")
@require_auth("owner")
def resolve_game_review(session_id):
    action=str((request.get_json(silent=True) or {}).get("action",""))
    if action not in {"approved","rejected"}:
        return jsonify(error="复核动作无效"),400
    db=get_db()
    try:
        cur=db.cursor(); cur.execute("UPDATE game_sessions SET review_status=%s,reviewed_by=%s,reviewed_at=UTC_TIMESTAMP() WHERE id=%s AND review_status='flagged'",(action,int(request.actor["sub"]),session_id)); db.commit()
        if cur.rowcount==0: return jsonify(error="待复核成绩不存在"),404
    finally: db.close()
    return jsonify(ok=True,status=action)


@app.get("/api/admin/growth-metrics")
@require_auth("owner")
def admin_growth_metrics():
    result=query_one(
        "SELECT (SELECT COUNT(*) FROM players WHERE status='active') AS players,"
        "(SELECT COUNT(DISTINCT player_id) FROM payment_orders WHERE status='paid') AS payers,"
        "(SELECT COUNT(*) FROM game_sessions WHERE ended_at>=UTC_DATE() AND review_status='flagged') AS flagged_today,"
        "(SELECT COUNT(*) FROM redeem_code_claims WHERE created_at>=UTC_DATE()) AS redeem_claims_today,"
        "(SELECT COUNT(*) FROM daily_challenge_claims WHERE challenge_date=UTC_DATE()) AS challenge_claims_today,"
        "(SELECT COUNT(*) FROM support_tickets WHERE status IN ('open','in_progress')) AS unresolved_tickets,"
        "(SELECT COUNT(*) FROM game_announcements WHERE status='active' AND starts_at<=UTC_TIMESTAMP() AND ends_at>=UTC_TIMESTAMP()) AS live_announcements"
    )
    result["payer_conversion_percent"]=round(100*int(result["payers"])/max(1,int(result["players"])),1)
    cohort=query_one("SELECT COUNT(*) AS n FROM players WHERE DATE(created_at)=DATE_SUB(UTC_DATE(),INTERVAL 1 DAY)")
    returned=query_one("SELECT COUNT(DISTINCT p.id) AS n FROM players p JOIN game_sessions s ON s.player_id=p.id WHERE DATE(p.created_at)=DATE_SUB(UTC_DATE(),INTERVAL 1 DAY) AND DATE(s.ended_at)=UTC_DATE() AND s.review_status IN ('normal','approved')")
    result["d1_cohort_players"]=int(cohort["n"])
    result["d1_returned_players"]=int(returned["n"])
    result["d1_retention_percent"]=round(100*result["d1_returned_players"]/max(1,result["d1_cohort_players"]),1)
    return jsonify(result)


def birthday_gift_pool():
    row = query_one("SELECT setting_value FROM app_settings WHERE setting_key='birthday_gift_pool'")
    config = as_json(row["setting_value"]) if row else {}
    packages = config.get("packages",[]) if isinstance(config,dict) else []
    valid = []
    for package in packages:
        items = package.get("items",[]) if isinstance(package,dict) else []
        clean_items = []
        for item in items:
            if not isinstance(item,dict):
                continue
            code = str(item.get("item_code",""))
            try:
                quantity = int(item.get("quantity",0))
            except (TypeError,ValueError):
                continue
            if code and 0 < quantity <= 99 and query_one("SELECT code FROM powerup_catalog WHERE code=%s AND status='active'",(code,)):
                clean_items.append({"item_code":code,"quantity":quantity})
        if clean_items:
            valid.append(clean_items)
    return valid


def china_business_date():
    return datetime.now(timezone(timedelta(hours=8))).date()


@app.get("/api/player/birthday")
@require_auth(required_kind="player")
def get_player_birthday():
    player_id = int(request.actor["sub"])
    row = query_one("SELECT birthday_mmdd FROM players WHERE id=%s AND status='active'",(player_id,))
    if not row:
        return jsonify(error="玩家账号不可用"),404
    today = china_business_date()
    claimed = query_one("SELECT id FROM birthday_gift_claims WHERE player_id=%s AND reward_year=%s",(player_id,today.year))
    packages = birthday_gift_pool()
    return jsonify(month_day=row["birthday_mmdd"],is_birthday=bool(row["birthday_mmdd"] == today.strftime("%m-%d")),
                   claimed=bool(claimed),reward_available=bool(packages),package_count=len(packages))


@app.put("/api/player/birthday")
@require_auth(required_kind="player")
def save_player_birthday():
    player_id = int(request.actor["sub"])
    raw = (request.get_json(silent=True) or {}).get("month_day")
    month_day = None if raw in (None,"") else str(raw).strip()
    if month_day:
        try:
            month_day = datetime.strptime(f"2000-{month_day}","%Y-%m-%d").strftime("%m-%d")
        except ValueError:
            return jsonify(error="生日格式无效，请选择月和日"),400
    db = get_db()
    try:
        cur = db.cursor()
        cur.execute("UPDATE players SET birthday_mmdd=%s WHERE id=%s AND status='active'",(month_day,player_id))
        db.commit()
    finally:
        db.close()
    return jsonify(ok=True,month_day=month_day)


@app.post("/api/player/birthday/claim")
@require_auth(required_kind="player")
def claim_birthday_gift():
    player_id = int(request.actor["sub"])
    today = china_business_date()
    db = get_db()
    try:
        db.start_transaction()
        cur = db.cursor(dictionary=True)
        cur.execute("SELECT birthday_mmdd FROM players WHERE id=%s AND status='active' FOR UPDATE",(player_id,))
        player = cur.fetchone()
        if not player:
            db.rollback(); return jsonify(error="玩家账号不可用"),404
        if not player["birthday_mmdd"] or player["birthday_mmdd"] != today.strftime("%m-%d"):
            db.rollback(); return jsonify(error="今天不是登记的生日"),409
        packages = birthday_gift_pool()
        if not packages:
            db.rollback(); return jsonify(error="生日礼包尚未配置"),503
        reward_items = secrets.choice(packages)
        cur.execute("INSERT INTO birthday_gift_claims (player_id,reward_year,birthday_mmdd,reward_items) VALUES (%s,%s,%s,%s)",
                    (player_id,today.year,player["birthday_mmdd"],json.dumps(reward_items,separators=(",",":"))))
        for item in reward_items:
            add_powerups(cur,player_id,item["item_code"],item["quantity"],"birthday_reward",
                         f"birthday-{today.year}-{player_id}-{item['item_code']}")
            cur.execute("SELECT title,icon FROM powerup_catalog WHERE code=%s",(item["item_code"],))
            catalog_item = cur.fetchone()
            item["title"] = catalog_item["title"] if catalog_item else item["item_code"]
            item["icon"] = catalog_item["icon"] if catalog_item else "🎁"
        db.commit()
    except mysql.connector.IntegrityError:
        db.rollback(); return jsonify(error="今年的生日礼包已经领取过了"),409
    except Exception:
        db.rollback(); raise
    finally:
        db.close()
    return jsonify(ok=True,items=reward_items)


def parse_event_datetime(value):
    if not value:
        raise ValueError("缺少活动时间")
    return datetime.fromisoformat(str(value).replace("Z", "+00:00")).replace(tzinfo=None)


def parse_event_reward_pool(value):
    if not value:
        return None
    if not isinstance(value,list) or len(value) > 10:
        raise ValueError("随机奖池最多选择 10 种道具")
    cleaned = []
    seen = set()
    for entry in value:
        code = str(entry.get("item_code", "")) if isinstance(entry,dict) else ""
        quantity = int(entry.get("quantity",1)) if isinstance(entry,dict) else 0
        if not code or quantity < 1 or quantity > 99 or code in seen:
            raise ValueError("随机奖池配置无效")
        if not query_one("SELECT code FROM powerup_catalog WHERE code=%s AND status='active'",(code,)):
            raise ValueError("随机奖池包含已停用的道具")
        cleaned.append({"item_code":code,"quantity":quantity})
        seen.add(code)
    return cleaned


@app.post("/api/admin/events")
@require_auth("owner")
def create_event():
    data = request.get_json(silent=True) or {}
    title = (data.get("title") or "").strip()
    description = (data.get("description") or "").strip()
    item_code = data.get("reward_item_code")
    try:
        reward_pool = parse_event_reward_pool(data.get("reward_pool"))
    except (TypeError,ValueError) as error:
        return jsonify(error=str(error)),400
    claim_mode = data.get("claim_mode", "once")
    status = data.get("status", "active")
    try:
        quantity = int(data.get("reward_quantity"))
        starts_at = parse_event_datetime(data.get("starts_at"))
        ends_at = parse_event_datetime(data.get("ends_at"))
    except (TypeError, ValueError):
        return jsonify(error="奖励数量或活动时间格式不正确"), 400
    if not title or not description or quantity < 1 or ends_at <= starts_at or claim_mode not in ("once", "daily") or status not in ("active", "inactive"):
        return jsonify(error="活动内容不合法"), 400
    if not query_one("SELECT code FROM powerup_catalog WHERE code=%s AND status='active'", (item_code,)):
        return jsonify(error="奖励道具不存在或已停用"), 400
    code = "event_" + uuid.uuid4().hex[:12]
    db = get_db()
    try:
        cur = db.cursor()
        cur.execute(
            "INSERT INTO game_events (code,title,description,starts_at,ends_at,reward_item_code,reward_quantity,claim_mode,status,reward_pool) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (code,title,description,starts_at,ends_at,item_code,quantity,claim_mode,status,json.dumps(reward_pool) if reward_pool else None),
        )
        event_id = cur.lastrowid
        db.commit()
    finally:
        db.close()
    return jsonify(id=event_id, code=code, ok=True), 201


@app.patch("/api/admin/events/<int:event_id>")
@require_auth("owner")
def update_event(event_id):
    data = request.get_json(silent=True) or {}
    title = (data.get("title") or "").strip()
    description = (data.get("description") or "").strip()
    item_code = data.get("reward_item_code")
    try:
        reward_pool = parse_event_reward_pool(data.get("reward_pool"))
    except (TypeError,ValueError) as error:
        return jsonify(error=str(error)),400
    claim_mode = data.get("claim_mode")
    status = data.get("status")
    try:
        quantity = int(data.get("reward_quantity"))
        starts_at = parse_event_datetime(data.get("starts_at"))
        ends_at = parse_event_datetime(data.get("ends_at"))
    except (TypeError, ValueError):
        return jsonify(error="奖励数量或活动时间格式不正确"), 400
    if not title or not description or quantity < 1 or ends_at <= starts_at or claim_mode not in ("once", "daily") or status not in ("active", "inactive"):
        return jsonify(error="活动内容不合法"), 400
    if not query_one("SELECT code FROM powerup_catalog WHERE code=%s AND status='active'", (item_code,)):
        return jsonify(error="奖励道具不存在或已停用"), 400
    db = get_db()
    try:
        cur = db.cursor()
        cur.execute(
            "UPDATE game_events SET title=%s,description=%s,starts_at=%s,ends_at=%s,reward_item_code=%s,reward_quantity=%s,claim_mode=%s,status=%s,reward_pool=%s WHERE id=%s",
            (title,description,starts_at,ends_at,item_code,quantity,claim_mode,status,json.dumps(reward_pool) if reward_pool else None,event_id),
        )
        if not cur.rowcount:
            cur.execute("SELECT id FROM game_events WHERE id=%s", (event_id,))
            if not cur.fetchone():
                return jsonify(error="活动不存在"), 404
        db.commit()
    finally:
        db.close()
    return jsonify(ok=True)


@app.get("/api/events")
@require_auth(required_kind="player")
def player_events():
    player_id = int(request.actor["sub"])
    rows = query_all(
        "SELECT e.id,e.title,e.description,e.starts_at,e.ends_at,e.reward_item_code,e.reward_quantity,e.claim_mode,e.reward_pool,p.title AS reward_title, "
        "CASE WHEN e.claim_mode='once' AND EXISTS(SELECT 1 FROM event_claims c WHERE c.event_id=e.id AND c.player_id=%s AND c.claim_date='1970-01-01') THEN 1 "
        "WHEN e.claim_mode='daily' AND EXISTS(SELECT 1 FROM event_claims c WHERE c.event_id=e.id AND c.player_id=%s AND c.claim_date=UTC_DATE()) THEN 1 ELSE 0 END AS claimed "
        "FROM game_events e JOIN powerup_catalog p ON p.code=e.reward_item_code "
        "WHERE e.status='active' AND e.starts_at<=UTC_TIMESTAMP() AND e.ends_at>=UTC_TIMESTAMP() ORDER BY e.starts_at DESC,e.id DESC",
        (player_id, player_id),
    )
    for row in rows:
        row["reward_pool"] = as_json(row.get("reward_pool")) or []
        if row["reward_pool"]:
            row["reward_title"] = "随机礼包"
    return jsonify(rows)


@app.post("/api/events/<int:event_id>/claim")
@require_auth(required_kind="player")
def claim_event(event_id):
    player_id = int(request.actor["sub"])
    db = get_db()
    try:
        db.start_transaction()
        cur = db.cursor(dictionary=True)
        cur.execute("SELECT * FROM game_events WHERE id=%s FOR UPDATE", (event_id,))
        event = cur.fetchone()
        now = datetime.utcnow()
        if not event or event["status"] != "active" or event["starts_at"] > now or event["ends_at"] < now:
            db.rollback()
            return jsonify(error="活动不存在或已结束"), 404
        claim_date = datetime(1970, 1, 1).date() if event["claim_mode"] == "once" else now.date()
        pool = as_json(event.get("reward_pool")) or [] if event else []
        reward = secrets.choice(pool) if pool else {"item_code":event["reward_item_code"],"quantity":event["reward_quantity"]}
        reward_code = reward["item_code"]
        reward_quantity = int(reward["quantity"])
        cur.execute(
            "INSERT INTO event_claims (player_id,event_id,claim_date,reward_item_code,reward_quantity) VALUES (%s,%s,%s,%s,%s)",
            (player_id,event_id,claim_date,reward_code,reward_quantity),
        )
        cur.execute(
            "INSERT INTO player_powerups (player_id,item_code,quantity) VALUES (%s,%s,%s) "
            "ON DUPLICATE KEY UPDATE quantity=quantity+VALUES(quantity)",
            (player_id,reward_code,reward_quantity),
        )
        cur.execute("SELECT quantity FROM player_powerups WHERE player_id=%s AND item_code=%s", (player_id,reward_code))
        balance = cur.fetchone()["quantity"]
        cur.execute("SELECT title,icon FROM powerup_catalog WHERE code=%s",(reward_code,))
        reward_meta = cur.fetchone()
        cur.execute(
            "INSERT INTO powerup_ledger (player_id,item_code,delta,balance_after,event_type,reference_no) VALUES (%s,%s,%s,%s,'event_reward',%s)",
            (player_id,reward_code,reward_quantity,balance,f"event-{event_id}-{player_id}-{claim_date}"),
        )
        db.commit()
    except mysql.connector.IntegrityError as error:
        db.rollback()
        if error.errno == 1062:
            return jsonify(error="这个活动奖励已经领过了"), 409
        raise
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
    return jsonify(ok=True,item_code=reward_code,title=reward_meta["title"],icon=reward_meta["icon"],quantity=reward_quantity,balance=balance)


@app.get("/api/player/powerups")
@require_auth(required_kind="player")
def player_powerups():
    rows = query_all(
        "SELECT c.code,c.title,c.description,c.icon,COALESCE(i.quantity,0) AS quantity "
        "FROM powerup_catalog c LEFT JOIN player_powerups i ON i.item_code=c.code AND i.player_id=%s "
        "WHERE c.status='active' ORDER BY c.sort_order",
        (int(request.actor["sub"]),),
    )
    return jsonify(rows)


@app.post("/api/player/powerups/use")
@require_auth(required_kind="player")
def use_player_powerup():
    data = request.get_json(silent=True) or {}
    item_code = data.get("item_code")
    session_no = data.get("session_no")
    player_id = int(request.actor["sub"])
    db = get_db()
    try:
        db.start_transaction()
        cur = db.cursor(dictionary=True)
        cur.execute("SELECT id FROM game_sessions WHERE session_no=%s AND player_id=%s AND ended_at IS NULL FOR UPDATE", (session_no,player_id))
        session = cur.fetchone()
        if not session:
            db.rollback()
            return jsonify(error="当前对局不存在或已结束"), 409
        cur.execute("SELECT quantity FROM player_powerups WHERE player_id=%s AND item_code=%s FOR UPDATE", (player_id,item_code))
        inventory = cur.fetchone()
        if not inventory or inventory["quantity"] < 1:
            db.rollback()
            return jsonify(error="道具数量不足"), 409
        balance = inventory["quantity"] - 1
        cur.execute("UPDATE player_powerups SET quantity=%s WHERE player_id=%s AND item_code=%s", (balance,player_id,item_code))
        cur.execute(
            "INSERT INTO powerup_ledger (player_id,item_code,delta,balance_after,event_type,reference_no) VALUES (%s,%s,-1,%s,'consumption',%s)",
            (player_id,item_code,balance,f"{session_no}-{item_code}-{uuid.uuid4().hex[:8]}"),
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
    return jsonify(ok=True,item_code=item_code,quantity=balance)


@app.get("/api/admin/stamina-products")
@require_auth("owner")
def list_stamina_products():
    rows = query_all(
        "SELECT id, code, title, stamina_amount, price_fen, status, sort_order, updated_at, is_first_charge "
        "FROM stamina_products ORDER BY sort_order, id"
    )
    for product in rows:
        product["bonus_items"] = query_all(
            "SELECT b.item_code,c.title,c.icon,b.quantity FROM stamina_product_bonus_items b "
            "JOIN powerup_catalog c ON c.code=b.item_code WHERE b.product_id=%s ORDER BY c.sort_order",(product["id"],)
        )
    return jsonify(rows)


@app.patch("/api/admin/stamina-products/<int:product_id>")
@require_auth("owner")
def update_stamina_product(product_id):
    data = request.get_json(silent=True) or {}
    title = (data.get("title") or "").strip()
    try:
        amount = int(data.get("stamina_amount"))
        price_fen = int(data.get("price_fen"))
        sort_order = int(data.get("sort_order", 0))
    except (TypeError, ValueError):
        return jsonify(error="体力数量和价格必须是整数，价格单位为分"), 400
    status = data.get("status")
    if not title or amount < 1 or price_fen < 1 or status not in ("active", "inactive"):
        return jsonify(error="体力商品字段不合法"), 400
    db = get_db()
    try:
        cur = db.cursor()
        cur.execute("SELECT is_first_charge FROM stamina_products WHERE id=%s",(product_id,))
        first_charge=cur.fetchone()
        if not first_charge: return jsonify(error="体力商品不存在"),404
        if first_charge[0]: price_fen=600
        cur.execute(
            "UPDATE stamina_products SET title=%s, stamina_amount=%s, price_fen=%s, status=%s, sort_order=%s WHERE id=%s",
            (title, amount, price_fen, status, sort_order, product_id),
        )
        if cur.rowcount == 0:
            cur.execute("SELECT id FROM stamina_products WHERE id=%s", (product_id,))
            if not cur.fetchone():
                return jsonify(error="体力商品不存在"), 404
        db.commit()
    finally:
        db.close()
    return jsonify(ok=True)


@app.get("/api/admin/products")
@require_auth("owner")
def list_products():
    rows = query_all(
        "SELECT id, code, title, step_count, price_fen, status, sort_order, updated_at "
        "FROM step_products ORDER BY sort_order, id"
    )
    return jsonify(rows)


@app.patch("/api/admin/products/<int:product_id>")
@require_auth("owner")
def update_product(product_id):
    data = request.get_json(silent=True) or {}
    title = (data.get("title") or "").strip()
    try:
        steps = int(data.get("step_count"))
        price_fen = int(data.get("price_fen"))
        sort_order = int(data.get("sort_order", 0))
    except (TypeError, ValueError):
        return jsonify(error="步数和价格必须是整数，价格单位为分"), 400
    status = data.get("status")
    if not title or steps < 1 or price_fen < 1 or status not in ("active", "inactive"):
        return jsonify(error="商品字段不合法，价格以分为单位填写"), 400
    db = get_db()
    try:
        cur = db.cursor()
        cur.execute(
            "UPDATE step_products SET title=%s, step_count=%s, price_fen=%s, status=%s, sort_order=%s WHERE id=%s",
            (title, steps, price_fen, status, sort_order, product_id),
        )
        if cur.rowcount == 0:
            cur.execute("SELECT id FROM step_products WHERE id=%s", (product_id,))
            if not cur.fetchone():
                return jsonify(error="商品不存在"), 404
        db.commit()
    finally:
        db.close()
    return jsonify(ok=True)


@app.get("/api/admin/settings")
@require_auth("owner")
def list_settings():
    rows = query_all("SELECT setting_key, setting_value, updated_at FROM app_settings ORDER BY setting_key")
    return jsonify([{**row, "setting_value": as_json(row["setting_value"])} for row in rows])


@app.put("/api/admin/settings/<setting_key>")
@require_auth("owner")
def update_setting(setting_key):
    if setting_key not in {"ad_revive", "ad_stamina_pass", "game_rules", "retention_rewards", "release_controls"}:
        return jsonify(error="设置项不合法"), 400
    value = request.get_json(silent=True)
    if not isinstance(value, dict):
        return jsonify(error="设置内容必须是对象"), 400
    if setting_key == "release_controls":
        try:
            value["rollout_percent"] = max(0, min(100, int(value.get("rollout_percent", 0))))
        except (TypeError, ValueError):
            return jsonify(error="灰度比例必须是 0 到 100 的整数"), 400
        allowlist = value.get("allowlist_player_ids", [])
        if not isinstance(allowlist, list) or any(not str(item).isdigit() for item in allowlist):
            return jsonify(error="体验玩家名单必须是玩家 ID 列表"), 400
        value["allowlist_player_ids"] = [str(item) for item in allowlist[:500]]
        value["maintenance_message"] = str(value.get("maintenance_message", "游戏暂未开放，请稍后再来。"))[:180]
    if setting_key == "ad_stamina_pass":
        try:
            value["reward_minutes"] = max(5, min(180, int(value.get("reward_minutes", 60))))
            value["daily_limit"] = max(0, min(12, int(value.get("daily_limit", 3))))
        except (TypeError, ValueError):
            return jsonify(error="奖励时长或每日次数不合法"), 400
        value["ad_unit_id"] = str(value.get("ad_unit_id", "")).strip()[:128]
    db = get_db()
    try:
        cur = db.cursor()
        cur.execute(
            "INSERT INTO app_settings (setting_key, setting_value, updated_by) VALUES (%s, %s, %s) "
            "ON DUPLICATE KEY UPDATE setting_value=VALUES(setting_value), updated_by=VALUES(updated_by)",
            (setting_key, json.dumps(value), int(request.actor["sub"])),
        )
        db.commit()
    finally:
        db.close()
    return jsonify(ok=True)


@app.get("/api/admin/summary")
@require_auth("owner")
def admin_summary():
    players = query_one("SELECT COUNT(*) AS total_players FROM players WHERE status='active'")
    sales = query_one("SELECT COALESCE(SUM(amount_fen),0) AS paid_fen, COUNT(*) AS paid_orders,COUNT(DISTINCT player_id) AS paying_players FROM payment_orders WHERE status='paid'")
    ads = query_one("SELECT (SELECT COUNT(*) FROM ad_reward_claims WHERE status='verified')+(SELECT COUNT(*) FROM ad_stamina_pass_claims WHERE status='verified') AS verified_ad_rewards")
    activity = query_one("SELECT COUNT(*) AS sessions_started,COALESCE(SUM(ended_at IS NOT NULL),0) AS sessions_finished FROM game_sessions WHERE started_at>=UTC_DATE() AND started_at<DATE_ADD(UTC_DATE(),INTERVAL 1 DAY)")
    retention = query_one("SELECT (SELECT COUNT(*) FROM daily_checkins WHERE checkin_date=UTC_DATE()) AS checkins_today,(SELECT COUNT(*) FROM daily_task_claims WHERE task_date=UTC_DATE()) AS tasks_claimed_today,(SELECT COUNT(*) FROM first_charge_claims) AS first_charge_players")
    live = query_one(
        "SELECT COUNT(DISTINCT player_id) AS active_players_today,COALESCE(SUM(score),0) AS score_today "
        "FROM game_sessions WHERE started_at>=UTC_DATE() AND started_at<DATE_ADD(UTC_DATE(),INTERVAL 1 DAY)"
    )
    daily_sales = query_one("SELECT COALESCE(SUM(amount_fen),0) AS paid_fen_today,COUNT(*) AS paid_orders_today FROM payment_orders WHERE status='paid' AND paid_at>=UTC_DATE() AND paid_at<DATE_ADD(UTC_DATE(),INTERVAL 1 DAY)")
    daily_ads = query_one("SELECT (SELECT COUNT(*) FROM ad_reward_claims WHERE status='verified' AND created_at>=UTC_DATE() AND created_at<DATE_ADD(UTC_DATE(),INTERVAL 1 DAY))+(SELECT COUNT(*) FROM ad_stamina_pass_claims WHERE status='verified' AND created_at>=UTC_DATE() AND created_at<DATE_ADD(UTC_DATE(),INTERVAL 1 DAY)) AS ad_rewards_today")
    direct_ads = query_one("SELECT COALESCE(SUM(impressions),0) AS sponsor_impressions,COALESCE(SUM(clicks),0) AS sponsor_clicks FROM ad_campaigns")
    new_players = query_one("SELECT COUNT(*) AS new_players_today FROM players WHERE created_at>=UTC_DATE() AND created_at<DATE_ADD(UTC_DATE(),INTERVAL 1 DAY)")
    cohort = query_one(
        "SELECT COUNT(*) AS cohort_players,COUNT(DISTINCT p.id) AS returned_players FROM players p "
        "LEFT JOIN game_sessions s ON s.player_id=p.id AND s.started_at>=DATE_ADD(DATE(p.created_at),INTERVAL 7 DAY) "
        "AND s.started_at<DATE_ADD(DATE(p.created_at),INTERVAL 8 DAY) "
        "WHERE p.created_at>=DATE_SUB(UTC_DATE(),INTERVAL 8 DAY) AND p.created_at<DATE_SUB(UTC_DATE(),INTERVAL 7 DAY)"
    )
    retention_d7_percent = round(100 * cohort["returned_players"] / cohort["cohort_players"], 1) if cohort["cohort_players"] else 0
    return jsonify(**players, **sales, **ads, **activity, **retention, **live, **daily_sales, **daily_ads, **direct_ads, **new_players, **cohort, retention_d7_percent=retention_d7_percent)


@app.get("/api/admin/security-events")
@require_auth("owner")
def admin_security_events():
    limit = min(100, max(1, request.args.get("limit", default=50, type=int)))
    return jsonify(query_all(
        "(SELECT 'login' AS event_type,username AS actor,IF(succeeded=1,'success','failed') AS action,remote_addr,created_at "
        "FROM admin_login_events ORDER BY created_at DESC LIMIT %s) UNION ALL "
        "(SELECT 'admin_action' AS event_type,COALESCE(a.username,'disabled admin') AS actor,CONCAT(l.method,' ',l.endpoint,' [',l.status_code,']') AS action,l.remote_addr,l.created_at "
        "FROM admin_audit_logs l LEFT JOIN admin_users a ON a.id=l.admin_id ORDER BY l.created_at DESC LIMIT %s) "
        "ORDER BY created_at DESC LIMIT %s", (limit, limit, limit)
    ))


@app.get("/api/admin/orders")
@require_auth("owner")
def admin_orders():
    limit = min(100, max(1, request.args.get("limit", default=50, type=int)))
    offset = max(0, request.args.get("offset", default=0, type=int))
    rows = query_all(
        "SELECT o.order_no, p.openid, o.product_title_snapshot AS product, o.step_count_snapshot AS steps, "
        "o.amount_fen, o.status, o.wx_transaction_id, o.created_at, o.paid_at, r.status AS refund_status, r.reason AS refund_reason, r.provider_reference "
        "FROM payment_orders o JOIN players p ON p.id=o.player_id LEFT JOIN payment_refund_records r ON r.order_id=o.id "
        "ORDER BY o.created_at DESC LIMIT %s OFFSET %s",
        (limit, offset),
    )
    return jsonify(rows)


@app.get("/api/admin/ad-campaigns")
@require_auth("owner")
def admin_ad_campaigns():
    return jsonify(query_all("SELECT id,advertiser_name,campaign_name,placement,creative_title,creative_text,image_url,target_app_id,target_path,contracted_amount_fen,impression_limit,impressions,clicks,status,starts_at,ends_at,created_at FROM ad_campaigns ORDER BY created_at DESC LIMIT 200"))


def parse_campaign_datetime(value):
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo:
        parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
    return parsed


@app.post("/api/admin/ad-campaigns")
@require_auth("owner")
def create_ad_campaign():
    data = request.get_json(silent=True) or {}
    advertiser = str(data.get("advertiser_name", "")).strip()[:120]
    name = str(data.get("campaign_name", "")).strip()[:120]
    title = str(data.get("creative_title", "")).strip()[:120]
    target_app_id = str(data.get("target_app_id", "")).strip()[:64]
    image_url = str(data.get("image_url", "")).strip()[:1024]
    status = str(data.get("status", "draft"))
    try:
        starts_at = parse_campaign_datetime(data.get("starts_at"))
        ends_at = parse_campaign_datetime(data.get("ends_at"))
        contracted = max(0, min(2_000_000_000, int(data.get("contracted_amount_fen", 0))))
        impression_limit = max(0, min(100_000_000, int(data.get("impression_limit", 0))))
    except (TypeError, ValueError):
        return jsonify(error="时间、预算或曝光上限格式无效"), 400
    if not advertiser or not name or not title or not target_app_id or starts_at >= ends_at:
        return jsonify(error="请填写广告主、活动名、标题、目标小程序和有效投放时间"), 400
    if image_url and not image_url.lower().startswith("https://"):
        return jsonify(error="广告图片地址必须使用 HTTPS"), 400
    if status not in {"draft", "active", "paused"}:
        return jsonify(error="广告状态无效"), 400
    db = get_db()
    try:
        cur = db.cursor()
        cur.execute(
            "INSERT INTO ad_campaigns (advertiser_name,campaign_name,placement,creative_title,creative_text,image_url,target_app_id,target_path,contracted_amount_fen,impression_limit,status,starts_at,ends_at,created_by) "
            "VALUES (%s,%s,'home_sponsor',%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (advertiser,name,title,str(data.get("creative_text", "")).strip()[:255],image_url or None,target_app_id,str(data.get("target_path", "")).strip()[:512],contracted,impression_limit,status,starts_at,ends_at,int(request.actor["sub"])),
        )
        campaign_id = cur.lastrowid
        db.commit()
    finally:
        db.close()
    return jsonify(ok=True,id=campaign_id),201


@app.patch("/api/admin/ad-campaigns/<int:campaign_id>")
@require_auth("owner")
def update_ad_campaign(campaign_id):
    data = request.get_json(silent=True) or {}
    status = data.get("status")
    if status not in {"draft", "active", "paused", "ended"}:
        return jsonify(error="广告状态无效"), 400
    db = get_db()
    try:
        cur = db.cursor()
        cur.execute("UPDATE ad_campaigns SET status=%s WHERE id=%s", (status,campaign_id))
        if cur.rowcount == 0:
            cur.execute("SELECT id FROM ad_campaigns WHERE id=%s", (campaign_id,))
            if not cur.fetchone(): return jsonify(error="广告活动不存在"),404
        db.commit()
    finally:
        db.close()
    return jsonify(ok=True)


@app.get("/api/ads/serve")
def serve_direct_ad():
    placement = str(request.args.get("placement", "home_sponsor"))[:48]
    db = get_db()
    try:
        db.start_transaction()
        cur = db.cursor(dictionary=True)
        cur.execute(
            "SELECT id,creative_title,creative_text,image_url,target_app_id,target_path FROM ad_campaigns "
            "WHERE placement=%s AND status='active' AND starts_at<=UTC_TIMESTAMP() AND ends_at>UTC_TIMESTAMP() "
            "AND (impression_limit=0 OR impressions<impression_limit) ORDER BY created_at DESC LIMIT 1 FOR UPDATE",
            (placement,),
        )
        campaign = cur.fetchone()
        if not campaign:
            db.commit(); return jsonify(ad=None)
        delivery_id = str(uuid.uuid4())
        cur.execute("INSERT INTO ad_campaign_deliveries (delivery_id,campaign_id) VALUES (%s,%s)", (delivery_id,campaign["id"]))
        db.commit()
    finally:
        db.close()
    return jsonify(ad={"delivery_id":delivery_id,"title":campaign["creative_title"],"text":campaign["creative_text"],"image_url":campaign["image_url"],"target_app_id":campaign["target_app_id"],"target_path":campaign["target_path"]})


@app.post("/api/ads/<delivery_id>/impression")
def record_direct_ad_impression(delivery_id):
    db = get_db()
    try:
        db.start_transaction()
        cur = db.cursor(dictionary=True)
        cur.execute("SELECT d.shown_at,c.id,c.status,c.starts_at,c.ends_at,c.impression_limit,c.impressions FROM ad_campaign_deliveries d JOIN ad_campaigns c ON c.id=d.campaign_id WHERE d.delivery_id=%s FOR UPDATE", (delivery_id,))
        row = cur.fetchone()
        if not row:
            db.rollback(); return jsonify(error="广告展示记录不存在"),404
        if row["shown_at"]:
            db.commit(); return jsonify(ok=True,duplicate=True)
        if row["status"] != "active" or row["starts_at"] > datetime.utcnow() or row["ends_at"] <= datetime.utcnow() or (row["impression_limit"] and row["impressions"] >= row["impression_limit"]):
            db.rollback(); return jsonify(error="广告活动已暂停或达到曝光上限"),409
        cur.execute("UPDATE ad_campaign_deliveries SET shown_at=UTC_TIMESTAMP() WHERE delivery_id=%s", (delivery_id,))
        cur.execute("UPDATE ad_campaigns SET impressions=impressions+1 WHERE id=%s", (row["id"],))
        db.commit()
    finally:
        db.close()
    return jsonify(ok=True)


@app.post("/api/ads/<delivery_id>/click")
def record_direct_ad_click(delivery_id):
    db = get_db()
    try:
        db.start_transaction()
        cur = db.cursor(dictionary=True)
        cur.execute("SELECT d.shown_at,d.clicked_at,c.id FROM ad_campaign_deliveries d JOIN ad_campaigns c ON c.id=d.campaign_id WHERE d.delivery_id=%s FOR UPDATE", (delivery_id,))
        row = cur.fetchone()
        if not row or not row["shown_at"]:
            db.rollback(); return jsonify(error="广告展示记录不存在"),404
        if not row["clicked_at"]:
            cur.execute("UPDATE ad_campaign_deliveries SET clicked_at=UTC_TIMESTAMP() WHERE delivery_id=%s", (delivery_id,))
            cur.execute("UPDATE ad_campaigns SET clicks=clicks+1 WHERE id=%s", (row["id"],))
        db.commit()
    finally:
        db.close()
    return jsonify(ok=True)


@app.get("/api/admin/players")
@require_auth("owner")
def admin_players():
    limit = min(100, max(1, request.args.get("limit", default=50, type=int)))
    offset = max(0, request.args.get("offset", default=0, type=int))
    rows = query_all(
        "SELECT p.id, p.openid, p.nickname, p.status, p.created_at, p.stamina_balance, "
        "COALESCE((SELECT d.total_plays FROM daily_play_stats d WHERE d.player_id=p.id AND d.play_date=UTC_DATE()),0) AS plays_today, "
        "COALESCE((SELECT l.balance_after FROM step_ledger l WHERE l.player_id=p.id ORDER BY l.id DESC LIMIT 1),0) AS step_balance "
        "FROM players p ORDER BY p.created_at DESC LIMIT %s OFFSET %s",
        (limit, offset),
    )
    return jsonify(rows)


@app.get("/api/admin/powerup-ledger")
@require_auth("owner")
def admin_powerup_ledger():
    limit = min(200,max(1,request.args.get("limit",default=100,type=int)))
    rows = query_all(
        "SELECT l.id,l.player_id,p.openid,p.nickname,l.item_code,c.title AS item_title,l.delta,l.balance_after,l.event_type,l.reference_no,l.created_at "
        "FROM powerup_ledger l JOIN players p ON p.id=l.player_id JOIN powerup_catalog c ON c.code=l.item_code "
        "ORDER BY l.id DESC LIMIT %s",(limit,)
    )
    return jsonify(rows)


@app.post("/api/admin/players/<int:player_id>/powerups")
@require_auth("owner")
def admin_adjust_player_powerups(player_id):
    data = request.get_json(silent=True) or {}
    item_code = str(data.get("item_code", ""))
    delta = max(-10000,min(10000,int(data.get("delta",0))))
    note = str(data.get("note", "后台调整"))[:180]
    if not item_code or delta == 0: return jsonify(error="请选择道具并填写非零数量"),400
    db = get_db()
    try:
        db.start_transaction()
        cur = db.cursor(dictionary=True)
        cur.execute("SELECT id FROM players WHERE id=%s FOR UPDATE",(player_id,))
        if not cur.fetchone(): db.rollback(); return jsonify(error="玩家不存在"),404
        cur.execute("SELECT code FROM powerup_catalog WHERE code=%s AND status='active'",(item_code,))
        if not cur.fetchone(): db.rollback(); return jsonify(error="道具不存在或已下架"),404
        cur.execute("SELECT quantity FROM player_powerups WHERE player_id=%s AND item_code=%s FOR UPDATE",(player_id,item_code))
        inventory = cur.fetchone()
        balance = int(inventory["quantity"]) if inventory else 0
        new_balance = balance + delta
        if new_balance < 0: db.rollback(); return jsonify(error="道具库存不足，不能扣成负数"),400
        cur.execute("INSERT INTO player_powerups (player_id,item_code,quantity) VALUES (%s,%s,%s) ON DUPLICATE KEY UPDATE quantity=VALUES(quantity)",(player_id,item_code,new_balance))
        cur.execute("INSERT INTO powerup_ledger (player_id,item_code,delta,balance_after,event_type,reference_no) VALUES (%s,%s,%s,%s,'admin_adjustment',%s)",(player_id,item_code,delta,new_balance,f"admin-{uuid.uuid4()}"))
        db.commit()
    finally:
        db.close()
    return jsonify(ok=True,quantity=new_balance,note=note)


@app.get("/api/admin/deletion-requests")
@require_auth("owner")
def admin_deletion_requests():
    return jsonify(query_all(
        "SELECT r.id,r.player_id,r.status,r.requested_at,p.openid,p.nickname FROM player_deletion_requests r "
        "JOIN players p ON p.id=r.player_id WHERE r.status='pending' ORDER BY r.requested_at"
    ))


@app.post("/api/admin/deletion-requests/<int:request_id>/complete")
@require_auth("owner")
def complete_deletion_request(request_id):
    db=get_db()
    try:
        db.start_transaction()
        cur=db.cursor(dictionary=True)
        cur.execute("SELECT player_id FROM player_deletion_requests WHERE id=%s AND status='pending' FOR UPDATE",(request_id,))
        row=cur.fetchone()
        if not row:
            db.rollback(); return jsonify(error="注销申请不存在或已处理"),404
        player_id=row["player_id"]
        cur.execute("SELECT attachment_path FROM support_tickets WHERE player_id=%s AND attachment_path IS NOT NULL",(player_id,))
        attachment_names=[entry["attachment_path"] for entry in cur.fetchall()]
        cur.execute("DELETE FROM ad_reward_claims WHERE player_id=%s",(player_id,))
        cur.execute("DELETE FROM ad_stamina_pass_claims WHERE player_id=%s",(player_id,))
        cur.execute("DELETE FROM event_claims WHERE player_id=%s",(player_id,))
        cur.execute("DELETE FROM player_friendships WHERE player_low_id=%s OR player_high_id=%s",(player_id,player_id))
        cur.execute("DELETE FROM friend_daily_rewards WHERE player_id=%s",(player_id,))
        cur.execute("DELETE FROM birthday_gift_claims WHERE player_id=%s",(player_id,))
        cur.execute("DELETE FROM player_achievement_claims WHERE player_id=%s",(player_id,))
        cur.execute("DELETE FROM daily_challenge_claims WHERE player_id=%s",(player_id,))
        cur.execute("DELETE FROM redeem_code_claims WHERE player_id=%s",(player_id,))
        cur.execute("DELETE FROM support_tickets WHERE player_id=%s",(player_id,))
        cur.execute("DELETE FROM daily_checkins WHERE player_id=%s",(player_id,))
        cur.execute("DELETE FROM daily_task_claims WHERE player_id=%s",(player_id,))
        cur.execute("DELETE FROM powerup_ledger WHERE player_id=%s",(player_id,))
        cur.execute("DELETE FROM player_powerups WHERE player_id=%s",(player_id,))
        cur.execute("DELETE FROM stamina_ledger WHERE player_id=%s",(player_id,))
        cur.execute("DELETE FROM daily_play_stats WHERE player_id=%s",(player_id,))
        cur.execute("DELETE FROM game_sessions WHERE player_id=%s",(player_id,))
        cur.execute("UPDATE players SET openid=%s,unionid=NULL,nickname=NULL,avatar_url=NULL,friend_code=NULL,birthday_mmdd=NULL,status='blocked',stamina_balance=0 WHERE id=%s",(f"deleted-{uuid.uuid4()}",player_id))
        cur.execute("UPDATE player_deletion_requests SET status='completed',completed_at=UTC_TIMESTAMP() WHERE id=%s",(request_id,))
        db.commit()
        for attachment_name in attachment_names:
            try: os.remove(os.path.join(SUPPORT_UPLOAD_DIR,secure_filename(os.path.basename(attachment_name))))
            except OSError: pass
    except Exception:
        db.rollback(); raise
    finally: db.close()
    return jsonify(ok=True,message="账号数据已清除并匿名化")


@app.get("/api/player/status")
@require_auth(required_kind="player")
def player_status():
    db = get_db()
    try:
        cur = db.cursor(dictionary=True)
        cur.execute("SELECT id, stamina_balance, stamina_updated_at,stamina_unlimited_until FROM players WHERE id=%s", (int(request.actor["sub"]),))
        player = cur.fetchone()
        if not player:
            return jsonify(error="玩家不存在"), 404
        balance, maximum, regen, interval = refresh_stamina(cur, player)
        rules = get_game_rules(cur)
        cur.execute(
            "SELECT total_plays FROM daily_play_stats WHERE player_id=%s AND play_date=UTC_DATE()",
            (player["id"],),
        )
        day = cur.fetchone()
        plays_today = day[0] if day else 0
        cur.execute("SELECT player_id FROM first_charge_claims WHERE player_id=%s",(player["id"],))
        first_charge_claimed = bool(cur.fetchone())
        cur.execute("SELECT COUNT(*) AS used FROM ad_stamina_pass_claims WHERE player_id=%s AND status='verified' AND created_at>=UTC_DATE() AND created_at<DATE_ADD(UTC_DATE(),INTERVAL 1 DAY)",(player["id"],))
        ad_passes_today = int(cur.fetchone()["used"])
        db.commit()
    finally:
        db.close()
    return jsonify(
        stamina=balance,
        stamina_max=maximum,
        stamina_per_game=0 if player["stamina_unlimited_until"] and player["stamina_unlimited_until"] > datetime.utcnow() else int(rules.get("stamina_per_game", 10)),
        regular_stamina_per_game=int(rules.get("stamina_per_game", 10)),
        stamina_unlimited_until=player["stamina_unlimited_until"],
        ad_stamina_passes_today=ad_passes_today,
        regen_amount=regen,
        regen_interval_hours=interval,
        plays_today=plays_today,
        first_charge_claimed=first_charge_claimed,
        daily_play_limit=rules.get("daily_play_limit"),
    )


@app.post("/api/game/start")
@require_auth(required_kind="player")
def start_game():
    player_id = int(request.actor["sub"])
    session_no = str(uuid.uuid4())
    db = get_db()
    try:
        db.start_transaction()
        cur = db.cursor(dictionary=True)
        cur.execute("SELECT id, stamina_balance, stamina_updated_at,stamina_unlimited_until FROM players WHERE id=%s FOR UPDATE", (player_id,))
        player = cur.fetchone()
        if not player:
            db.rollback()
            return jsonify(error="玩家不存在"), 404
        cur.execute("SELECT session_no FROM game_sessions WHERE player_id=%s AND ended_at IS NULL ORDER BY started_at DESC LIMIT 1 FOR UPDATE",(player_id,))
        active = cur.fetchone()
        if active:
            db.rollback()
            return jsonify(error="已有一局正在进行，恢复当前对局即可",session_no=active["session_no"]),409
        cur.execute("SELECT setting_value FROM app_settings WHERE setting_key='release_controls'")
        release_row = cur.fetchone()
        release = as_json(release_row["setting_value"]) if release_row else {}
        if release.get("enabled"):
            allowlist = {str(value) for value in release.get("allowlist_player_ids", [])}
            bucket = int(hashlib.sha256(str(player_id).encode()).hexdigest()[:8], 16) % 100
            rollout = max(0, min(100, int(release.get("rollout_percent", 0))))
            if str(player_id) not in allowlist and bucket >= rollout:
                db.rollback()
                return jsonify(error=(release.get("maintenance_message") or "游戏正在维护，请稍后再来。")), 503
        balance, maximum, regen, interval = refresh_stamina(cur, player)
        rules = get_game_rules(cur)
        regular_cost = max(0, int(rules.get("stamina_per_game", 10)))
        pass_until = player.get("stamina_unlimited_until")
        pass_active = bool(pass_until and pass_until > datetime.utcnow())
        cost = 0 if pass_active else regular_cost
        if balance < cost:
            db.commit()
            return jsonify(error="体力不足", stamina=balance, stamina_max=maximum, stamina_per_game=cost), 402
        new_balance = balance - cost
        if cost:
            cur.execute("UPDATE players SET stamina_balance=%s WHERE id=%s", (new_balance, player_id))
        cur.execute(
            "INSERT INTO daily_play_stats (player_id,play_date,free_plays_used,total_plays) VALUES (%s,UTC_DATE(),0,1) "
            "ON DUPLICATE KEY UPDATE total_plays=total_plays+1",
            (player_id,),
        )
        cur.execute(
            "INSERT INTO game_sessions (session_no,player_id,paid_stamina_cost) VALUES (%s,%s,%s)",
            (session_no, player_id, cost),
        )
        if cost:
            cur.execute(
                "INSERT INTO stamina_ledger (player_id,amount,balance_after,event_type,reference_no,note) "
                "VALUES (%s,%s,%s,'consumption',%s,'开始一局游戏')",
                (player_id, -cost, new_balance, session_no),
            )
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
    return jsonify(session_no=session_no, stamina=new_balance, stamina_max=maximum, stamina_cost=cost, regular_stamina_cost=regular_cost, stamina_pass_active=pass_active, stamina_unlimited_until=pass_until, regen_amount=regen, regen_interval_hours=interval)


@app.get("/api/game/active")
@require_auth(required_kind="player")
def active_game():
    row = query_one(
        "SELECT session_no,score,steps_used,started_at FROM game_sessions "
        "WHERE player_id=%s AND ended_at IS NULL ORDER BY started_at DESC LIMIT 1",
        (int(request.actor["sub"]),),
    )
    return jsonify(active=row)


@app.post("/api/player/ad-revive")
@require_auth(required_kind="player")
def claim_ad_revive():
    data = request.get_json(silent=True) or {}
    session_no = str(data.get("session_no", ""))
    player_id = int(request.actor["sub"])
    config_row = query_one("SELECT setting_value FROM app_settings WHERE setting_key='ad_revive'")
    config = as_json(config_row["setting_value"]) if config_row else {}
    reward_steps = max(1,min(100,int(config.get("reward_steps",5))))
    daily_limit = max(0,min(100,int(config.get("daily_limit",3))))
    if not config.get("enabled") or not session_no:
        return jsonify(error="激励广告复活尚未配置"),503
    db=get_db()
    try:
        db.start_transaction()
        cur=db.cursor(dictionary=True)
        cur.execute("SELECT id,revived_by_ad,ended_at FROM game_sessions WHERE session_no=%s AND player_id=%s FOR UPDATE",(session_no,player_id))
        session=cur.fetchone()
        if not session or session["ended_at"] is None:
            db.rollback(); return jsonify(error="当前对局不能复活"),409
        if session["revived_by_ad"]:
            db.rollback(); return jsonify(error="本局广告复活次数已用完"),409
        cur.execute("SELECT COUNT(*) AS used FROM ad_reward_claims WHERE player_id=%s AND status='verified' AND created_at>=UTC_DATE() AND created_at<DATE_ADD(UTC_DATE(),INTERVAL 1 DAY)",(player_id,))
        used=int(cur.fetchone()["used"])
        if used>=daily_limit:
            db.rollback(); return jsonify(error="今天的广告复活次数已用完"),429
        reward_id=str(uuid.uuid4())
        cur.execute("INSERT INTO ad_reward_claims (player_id,session_id,provider,provider_reward_id,reward_steps,status,verified_at) VALUES (%s,%s,'wechat',%s,%s,'verified',UTC_TIMESTAMP())",(player_id,session["id"],reward_id,reward_steps))
        cur.execute("UPDATE game_sessions SET revived_by_ad=1,ended_at=NULL WHERE id=%s",(session["id"],))
        db.commit()
    except Exception:
        db.rollback(); raise
    finally: db.close()
    return jsonify(ok=True,reward_steps=reward_steps,remaining_today=max(0,daily_limit-used-1))


@app.post("/api/player/ad-stamina-pass")
@require_auth(required_kind="player")
def claim_ad_stamina_pass():
    player_id = int(request.actor["sub"])
    data = request.get_json(silent=True) or {}
    reward_id = str(data.get("reward_id", "")).strip()[:128] or str(uuid.uuid4())
    config_row = query_one("SELECT setting_value FROM app_settings WHERE setting_key='ad_stamina_pass'")
    config = as_json(config_row["setting_value"]) if config_row else {}
    minutes = max(5, min(180, int(config.get("reward_minutes", 60))))
    daily_limit = max(0, min(12, int(config.get("daily_limit", 3))))
    if not config.get("enabled") or not config.get("ad_unit_id"):
        return jsonify(error="无限体力广告尚未配置"), 503
    db = get_db()
    try:
        db.start_transaction()
        cur = db.cursor(dictionary=True)
        cur.execute("SELECT id,stamina_unlimited_until FROM players WHERE id=%s AND status='active' FOR UPDATE", (player_id,))
        player = cur.fetchone()
        if not player:
            db.rollback(); return jsonify(error="玩家不存在或账号不可用"), 404
        cur.execute("SELECT COUNT(*) AS used FROM ad_stamina_pass_claims WHERE player_id=%s AND status='verified' AND created_at>=UTC_DATE() AND created_at<DATE_ADD(UTC_DATE(),INTERVAL 1 DAY)", (player_id,))
        used = int(cur.fetchone()["used"])
        if used >= daily_limit:
            db.rollback(); return jsonify(error="今天的无限体力广告次数已用完", used_today=used, daily_limit=daily_limit), 429
        now = datetime.utcnow()
        current_until = player["stamina_unlimited_until"]
        starts_at = current_until if current_until and current_until > now else now
        max_until = now + timedelta(hours=3)
        if starts_at >= max_until:
            db.rollback(); return jsonify(error="当前免体力时长已接近上限，请稍后再领取"), 429
        ends_at = min(starts_at + timedelta(minutes=minutes), max_until)
        granted_minutes = max(1, int((ends_at - starts_at).total_seconds() // 60))
        cur.execute("INSERT INTO ad_stamina_pass_claims (player_id,provider_reward_id,granted_minutes,starts_at,ends_at,status) VALUES (%s,%s,%s,%s,%s,'verified')", (player_id, reward_id, granted_minutes, starts_at, ends_at))
        cur.execute("UPDATE players SET stamina_unlimited_until=%s WHERE id=%s", (ends_at, player_id))
        db.commit()
    except mysql.connector.IntegrityError:
        db.rollback(); return jsonify(error="这条广告奖励已处理"), 409
    finally:
        db.close()
    return jsonify(ok=True, reward_minutes=granted_minutes, stamina_unlimited_until=ends_at, used_today=used + 1, daily_limit=daily_limit)


@app.post("/api/game/sessions/<session_no>/finish")
@require_auth(required_kind="player")
def finish_game(session_no):
    data = request.get_json(silent=True) or {}
    score = max(0, min(2_000_000_000, int(data.get("score", 0))))
    steps_used = max(0, min(100_000, int(data.get("steps_used", 0))))
    max_fruit_level = max(0,min(9,int(data.get("max_fruit_level",0))))
    rules = get_game_rules()
    session = query_one("SELECT revived_by_ad FROM game_sessions WHERE session_no=%s AND player_id=%s",(session_no,int(request.actor["sub"])))
    ad_config_row = query_one("SELECT setting_value FROM app_settings WHERE setting_key='ad_revive'")
    ad_config = as_json(ad_config_row["setting_value"]) if ad_config_row else {}
    bonus_steps = max(0,min(100,int(ad_config.get("reward_steps",0)))) if session and session["revived_by_ad"] else 0
    maximum_steps = max(1,min(1000,int(rules.get("initial_steps",25))+bonus_steps))
    score_ceiling = min(50000,500 + steps_used * 2000)
    if steps_used > maximum_steps or score > score_ceiling or (steps_used == 0 and (score > 0 or max_fruit_level > 0)):
        return jsonify(error="对局数据超出合理范围，未计入排行榜"),400
    review_status = "flagged" if score >= 40000 else "normal"
    review_reason = "单局得分接近当前服务端阈值" if review_status == "flagged" else None
    db = get_db()
    try:
        cur = db.cursor()
        cur.execute(
            "UPDATE game_sessions SET score=%s,steps_used=%s,max_fruit_level=%s,review_status=%s,review_reason=%s,ended_at=UTC_TIMESTAMP() "
            "WHERE session_no=%s AND player_id=%s AND ended_at IS NULL",
            (score, steps_used, max_fruit_level, review_status, review_reason, session_no, int(request.actor["sub"])),
        )
        db.commit()
        if cur.rowcount == 0:
            return jsonify(error="游戏记录不存在或已结算"), 404
    finally:
        db.close()
    return jsonify(ok=True, stamina_charged="at_start_only",review_status=review_status)


@app.post("/api/auth/wechat")
def wechat_login():
    data = request.get_json(silent=True) or {}
    code = data.get("code")
    app_id = os.getenv("WECHAT_APP_ID", "")
    app_secret = os.getenv("WECHAT_APP_SECRET", "")
    if not code or not app_id or not app_secret:
        return jsonify(error="微信登录配置未完成"), 400
    try:
        response = requests.get(
            "https://api.weixin.qq.com/sns/jscode2session",
            params={"appid": app_id, "secret": app_secret, "js_code": code, "grant_type": "authorization_code"},
            timeout=8,
        )
        wx_data = response.json()
    except requests.RequestException:
        return jsonify(error="微信登录服务暂时不可用"), 502
    if not wx_data.get("openid") or wx_data.get("errcode"):
        return jsonify(error="微信登录失败"), 401
    db = get_db()
    try:
        cur = db.cursor()
        cur.execute(
            "INSERT INTO players (openid, unionid) VALUES (%s,%s) "
            "ON DUPLICATE KEY UPDATE unionid=COALESCE(VALUES(unionid),unionid)",
            (wx_data["openid"], wx_data.get("unionid")),
        )
        db.commit()
        cur.execute("SELECT id,status FROM players WHERE openid=%s", (wx_data["openid"],))
        player = cur.fetchone()
    finally:
        db.close()
    if player[1] != "active":
        return jsonify(error="账号已停用"), 403
    return jsonify(token=issue_token({"sub": str(player[0]), "kind": "player"}))


@app.post("/api/orders")
@require_auth(required_kind="player")
def create_order():
    required = ["WECHAT_APP_ID","WECHAT_MCH_ID","WECHAT_PAY_NOTIFY_URL","WECHAT_PAY_PRIVATE_KEY_PATH","WECHAT_PAY_CERT_SERIAL","WECHAT_PAY_PLATFORM_CERT_PATH","WECHAT_PAY_PLATFORM_CERT_SERIAL","WECHAT_PAY_API_V3_KEY"]
    if any(not os.getenv(key) for key in required):
        return jsonify(error="微信支付商户配置未完成，暂不能下单"), 503
    data = request.get_json(silent=True) or {}
    try: product_id = int(data.get("product_id"))
    except (TypeError,ValueError): return jsonify(error="商品参数无效"),400
    player_id = int(request.actor["sub"])
    player = query_one("SELECT openid FROM players WHERE id=%s AND status='active'",(player_id,))
    product = query_one("SELECT id,code,title,stamina_amount,price_fen,is_first_charge FROM stamina_products WHERE id=%s AND status='active'",(product_id,))
    if not player or not product: return jsonify(error="玩家或商品不存在"),404
    order_no = f"FG{datetime.utcnow():%Y%m%d%H%M%S}{uuid.uuid4().hex[:12].upper()}"
    db = get_db()
    try:
        db.start_transaction()
        cur = db.cursor()
        cur.execute("SELECT id FROM players WHERE id=%s AND status='active' FOR UPDATE",(player_id,))
        if not cur.fetchone(): db.rollback(); return jsonify(error="玩家不存在"),404
        if product["is_first_charge"]:
            cur.execute("SELECT order_id FROM first_charge_claims WHERE player_id=%s",(player_id,))
            if cur.fetchone(): db.rollback(); return jsonify(error="首充礼包每个账号只能购买一次"),409
            cur.execute("SELECT id FROM payment_orders WHERE player_id=%s AND product_id=%s AND status='pending' LIMIT 1",(player_id,product_id))
            if cur.fetchone(): db.rollback(); return jsonify(error="首充订单正在处理中，请稍后刷新订单状态"),409
        cur.execute("INSERT INTO payment_orders (order_no,player_id,product_id,product_title_snapshot,step_count_snapshot,amount_fen,status) VALUES (%s,%s,%s,%s,%s,%s,'pending')",(order_no,player_id,product_id,product["title"],product["stamina_amount"],product["price_fen"]))
        order_id=cur.lastrowid
        cur.execute("INSERT INTO payment_order_bonus_items (order_id,item_code,quantity) SELECT %s,item_code,quantity FROM stamina_product_bonus_items WHERE product_id=%s",(order_id,product_id))
        db.commit()
    finally: db.close()
    payload = {"appid":os.environ["WECHAT_APP_ID"],"mchid":os.environ["WECHAT_MCH_ID"],"description":product["title"],"out_trade_no":order_no,"notify_url":os.environ["WECHAT_PAY_NOTIFY_URL"],"amount":{"total":int(product["price_fen"]),"currency":"CNY"},"payer":{"openid":player["openid"]}}
    body = json.dumps(payload,separators=(",",":"),ensure_ascii=False)
    timestamp = str(int(datetime.now(timezone.utc).timestamp()))
    nonce = uuid.uuid4().hex
    message = f"POST\n/v3/pay/transactions/jsapi\n{timestamp}\n{nonce}\n{body}\n".encode()
    try:
        with open(os.environ["WECHAT_PAY_PRIVATE_KEY_PATH"],"rb") as key_file:
            private_key = serialization.load_pem_private_key(key_file.read(),password=None)
        signature = private_key.sign(message,padding.PKCS1v15(),hashes.SHA256()).hex()
        auth = f'WECHATPAY2-SHA256-RSA2048 mchid="{os.environ["WECHAT_MCH_ID"]}",nonce_str="{nonce}",timestamp="{timestamp}",serial_no="{os.environ["WECHAT_PAY_CERT_SERIAL"]}",signature="{signature}"'
        response = requests.post("https://api.mch.weixin.qq.com/v3/pay/transactions/jsapi",data=body.encode(),headers={"Authorization":auth,"Accept":"application/json","Content-Type":"application/json"},timeout=12)
        result = response.json()
        response.raise_for_status()
        prepay_id = result["prepay_id"]
        package = f"prepay_id={prepay_id}"
        pay_nonce = uuid.uuid4().hex
        pay_time = str(int(datetime.now(timezone.utc).timestamp()))
        pay_message = f'{os.environ["WECHAT_APP_ID"]}\n{pay_time}\n{pay_nonce}\n{package}\n'.encode()
        pay_sign = private_key.sign(pay_message,padding.PKCS1v15(),hashes.SHA256()).hex()
    except Exception as error:
        db = get_db()
        try:
            cur=db.cursor(); cur.execute("UPDATE payment_orders SET status='failed' WHERE order_no=%s",(order_no,)); db.commit()
        finally: db.close()
        app.logger.warning("WeChat order creation failed: %s",error)
        return jsonify(error="微信支付下单失败，请检查商户配置后重试"),502
    db = get_db()
    try:
        cur=db.cursor(); cur.execute("UPDATE payment_orders SET prepay_id=%s WHERE order_no=%s",(prepay_id,order_no)); db.commit()
    finally: db.close()
    return jsonify(order_no=order_no,payment={"timeStamp":pay_time,"nonceStr":pay_nonce,"package":package,"signType":"RSA","paySign":pay_sign})


@app.get("/api/orders/<order_no>")
@require_auth(required_kind="player")
def player_order_status(order_no):
    row = query_one(
        "SELECT order_no,status,amount_fen,wx_transaction_id,created_at,paid_at FROM payment_orders WHERE order_no=%s AND player_id=%s",
        (order_no, int(request.actor["sub"])),
    )
    if not row:
        return jsonify(error="订单不存在"), 404
    return jsonify(row)


@app.post("/api/player/orders/<order_no>/refund")
@require_auth(required_kind="player")
def request_order_refund(order_no):
    data = request.get_json(silent=True) or {}
    reason = str(data.get("reason", "玩家申请退款")).strip()[:255] or "玩家申请退款"
    db = get_db()
    try:
        db.start_transaction()
        cur = db.cursor(dictionary=True)
        cur.execute("SELECT id,amount_fen,status FROM payment_orders WHERE order_no=%s AND player_id=%s FOR UPDATE", (order_no, int(request.actor["sub"])))
        order = cur.fetchone()
        if not order:
            db.rollback(); return jsonify(error="订单不存在"), 404
        if order["status"] != "paid":
            db.rollback(); return jsonify(error="只有已支付订单可以申请退款"), 409
        cur.execute("INSERT INTO payment_refund_records (order_id,requested_by,amount_fen,reason,status) VALUES (%s,%s,%s,%s,'requested')", (order["id"], int(request.actor["sub"]), order["amount_fen"], reason))
        refund_id = cur.lastrowid
        db.commit()
    except mysql.connector.IntegrityError:
        db.rollback(); return jsonify(error="该订单已有退款申请"), 409
    finally:
        db.close()
    return jsonify(ok=True, refund_id=refund_id, status="requested"), 202


@app.get("/api/admin/refunds")
@require_auth("owner")
def admin_refunds():
    return jsonify(query_all(
        "SELECT r.id,r.order_id,o.order_no,o.amount_fen,r.reason,r.status,r.provider_reference,r.created_at,r.handled_at,p.openid,p.nickname "
        "FROM payment_refund_records r JOIN payment_orders o ON o.id=r.order_id JOIN players p ON p.id=o.player_id "
        "ORDER BY r.created_at DESC LIMIT 100"
    ))


@app.post("/api/admin/refunds/<int:refund_id>/resolve")
@require_auth("owner")
def resolve_refund(refund_id):
    data = request.get_json(silent=True) or {}
    action = data.get("action")
    reference = str(data.get("provider_reference", "")).strip()[:128]
    if action not in {"complete", "reject"}:
        return jsonify(error="退款处理动作无效"), 400
    if action == "complete" and not reference:
        return jsonify(error="退款完成后请填写微信退款单号或对账备注"), 400
    db = get_db()
    try:
        db.start_transaction()
        cur = db.cursor(dictionary=True)
        cur.execute("SELECT order_id,status FROM payment_refund_records WHERE id=%s FOR UPDATE", (refund_id,))
        refund = cur.fetchone()
        if not refund or refund["status"] != "requested":
            db.rollback(); return jsonify(error="待处理退款记录不存在"), 404
        status = "completed" if action == "complete" else "rejected"
        cur.execute("UPDATE payment_refund_records SET status=%s,provider_reference=%s,handled_by=%s,handled_at=UTC_TIMESTAMP() WHERE id=%s", (status, reference or None, int(request.actor["sub"]), refund_id))
        if action == "complete":
            cur.execute("UPDATE payment_orders SET status='refunded' WHERE id=%s AND status='paid'", (refund["order_id"],))
        db.commit()
    finally:
        db.close()
    return jsonify(ok=True, status=status)


@app.post("/api/payments/wechat/notify")
def wechat_payment_notify():
    cert_path=os.getenv("WECHAT_PAY_PLATFORM_CERT_PATH","")
    api_key=os.getenv("WECHAT_PAY_API_V3_KEY","")
    if not cert_path or len(api_key)!=32: return jsonify(code="FAIL",message="payment verification is not configured"),503
    timestamp=request.headers.get("Wechatpay-Timestamp","")
    nonce=request.headers.get("Wechatpay-Nonce","")
    signature=request.headers.get("Wechatpay-Signature","")
    serial=request.headers.get("Wechatpay-Serial","")
    if not all((timestamp,nonce,signature,serial)) or (os.getenv("WECHAT_PAY_PLATFORM_CERT_SERIAL") and serial!=os.getenv("WECHAT_PAY_PLATFORM_CERT_SERIAL")):
        return jsonify(code="FAIL",message="invalid signature headers"),401
    raw=request.get_data()
    try:
        with open(cert_path,"rb") as cert_file:
            from cryptography import x509
            cert=x509.load_pem_x509_certificate(cert_file.read())
        cert.public_key().verify(__import__("base64").b64decode(signature),f"{timestamp}\n{nonce}\n".encode()+raw+b"\n",padding.PKCS1v15(),hashes.SHA256())
        envelope=json.loads(raw)
        resource=envelope["resource"]
        plaintext=AESGCM(api_key.encode()).decrypt(resource["nonce"].encode(),__import__("base64").b64decode(resource["ciphertext"]),resource.get("associated_data","").encode())
        notice=json.loads(plaintext)
    except Exception:
        return jsonify(code="FAIL",message="notification verification failed"),401
    if notice.get("trade_state")!="SUCCESS": return jsonify(code="SUCCESS",message="ignored")
    if notice.get("appid")!=os.getenv("WECHAT_APP_ID") or notice.get("mchid")!=os.getenv("WECHAT_MCH_ID") or notice.get("amount",{}).get("currency")!="CNY":
        return jsonify(code="FAIL",message="merchant mismatch"),400
    order_no=notice.get("out_trade_no")
    db=get_db()
    try:
        db.start_transaction()
        cur=db.cursor(dictionary=True)
        cur.execute("SELECT * FROM payment_orders WHERE order_no=%s FOR UPDATE",(order_no,))
        order=cur.fetchone()
        if not order:
            db.rollback(); return jsonify(code="FAIL",message="order not found"),404
        if int(notice.get("amount",{}).get("total",-1))!=int(order["amount_fen"]):
            db.rollback(); return jsonify(code="FAIL",message="amount mismatch"),400
        if order["status"]!="paid":
            cur.execute("UPDATE payment_orders SET status='paid',wx_transaction_id=%s,paid_at=UTC_TIMESTAMP() WHERE id=%s",(notice.get("transaction_id"),order["id"]))
            cur.execute("SELECT stamina_balance FROM players WHERE id=%s FOR UPDATE",(order["player_id"],))
            player=cur.fetchone()
            new_balance=int(player["stamina_balance"])+int(order["step_count_snapshot"])
            cur.execute("UPDATE players SET stamina_balance=%s WHERE id=%s",(new_balance,order["player_id"]))
            cur.execute("INSERT INTO stamina_ledger (player_id,amount,balance_after,event_type,reference_no,note) VALUES (%s,%s,%s,'purchase',%s,'微信支付购买体力')",(order["player_id"],order["step_count_snapshot"],new_balance,order_no))
            cur.execute("SELECT is_first_charge FROM stamina_products WHERE id=%s",(order["product_id"]))
            first_charge=bool(cur.fetchone()["is_first_charge"])
            if first_charge:
                cur.execute("INSERT INTO first_charge_claims (player_id,order_id) VALUES (%s,%s)",(order["player_id"],order["id"]))
                cur.execute("SELECT item_code,quantity FROM payment_order_bonus_items WHERE order_id=%s",(order["id"]))
                for bonus in cur.fetchall():
                    add_powerups(cur,order["player_id"],bonus["item_code"],int(bonus["quantity"]),"purchase",f"first-{order_no}-{bonus['item_code']}")
        db.commit()
    finally: db.close()
    return jsonify(code="SUCCESS",message="成功")


@app.errorhandler(Exception)
def unexpected_error(error):
    if isinstance(error, HTTPException):
        return error
    app.logger.exception("Unhandled API error", exc_info=error)
    return jsonify(error="服务器内部错误"), 500


def bootstrap_admin():
    username = os.getenv("ADMIN_USERNAME", "").strip()
    password = os.getenv("ADMIN_PASSWORD", "")
    if not username or not password:
        return
    db = get_db()
    try:
        cur = db.cursor()
        cur.execute("SELECT COUNT(*) FROM admin_users")
        if cur.fetchone()[0] > 0:
            return
        password_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds=12)).decode()
        cur.execute("INSERT INTO admin_users (username,password_hash,role) VALUES (%s,%s,'owner')", (username, password_hash))
        db.commit()
        app.logger.info("Initial owner account created from environment")
    finally:
        db.close()


if __name__ == "__main__":
    bootstrap_admin()
    app.run(host=os.getenv("HOST", "127.0.0.1"), port=int(os.getenv("PORT", "8080")), debug=False)
