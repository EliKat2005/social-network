from flask import Flask, jsonify, request, render_template
from pymongo import MongoClient
from flask_bcrypt import Bcrypt
from datetime import datetime, timezone
from datetime import datetime, timezone
import random
from bson import ObjectId # Para manejar IDs de Mongo
import os

# Pydantic para validación de payloads
from pydantic import BaseModel, ValidationError, Field
from typing import List, Optional, Literal
from werkzeug.exceptions import HTTPException
from flask import g
import jwt
from datetime import timedelta


app = Flask(__name__)

# Configuración sensible desde variables de entorno
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'dev-secret')
bcrypt = Bcrypt(app)

# Configs
MAX_LIKED_BY = int(os.getenv('MAX_LIKED_BY', '10000'))  # safeguard array growth; consider separate collection when scaling
# Gamification / Streaks / Reputation
STREAK_DAILY_REP = int(os.getenv('STREAK_DAILY_REP', '3'))
REP_RECEIVE_LIKE = int(os.getenv('REP_RECEIVE_LIKE', '2'))
REP_POST_CREATE = int(os.getenv('REP_POST_CREATE', '5'))
CHEST_EVERY_DAYS = int(os.getenv('CHEST_EVERY_DAYS', '7'))

# Helper function to make datetime timezone-aware for comparison
def make_aware(dt):
    """Convert naive datetime to UTC-aware datetime if needed"""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt

# --- Manejo centralizado de errores ---
@app.errorhandler(ValidationError)
def handle_validation_error(exc: ValidationError):
    try:
        details = exc.errors()
    except Exception:
        details = []
    return jsonify({"error": "validation_error", "details": details}), 422


@app.errorhandler(HTTPException)
def handle_http_exception(exc: HTTPException):
    return jsonify({"error": exc.name, "description": exc.description}), exc.code


@app.errorhandler(Exception)
def handle_general_exception(exc: Exception):
    return jsonify({"error": "internal_server_error", "message": str(exc)}), 500

# --- CONEXIÓN MONGODB ---
# Leer URI desde variable de entorno para no hardcodear credenciales
#MONGO_URI = os.getenv('MONGO_URI', 'mongodb://root:passwordV11@db:27017/social_network?authSource=admin')
# Debe quedar así:
MONGO_URI = "mongodb://root:passwordV11@localhost:27017/social_network?authSource=admin"

client = None
db = None
users_collection = None
posts_collection = None

try:
    client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
    # Verificar conexión
    client.admin.command('ping')
    db = client.social_network
    users_collection = db.users
    posts_collection = db.posts

    # Asegurar índices importantes
    try:
        users_collection.create_index('email', unique=True)
        users_collection.create_index('username', unique=True)
        posts_collection.create_index([('created_at', -1)])
        posts_collection.create_index('visibility')
    except Exception as idx_e:
        print(f"⚠️ No se pudieron crear índices: {idx_e}")

    print("✅ Base de Datos Conectada (Schema V2: Gamification Ready)")
except Exception as e:
    print(f"❌ Error BD: {e}")

# --- RUTAS DE VISTAS (PÁGINAS) ---
@app.route('/')
def home():
    return render_template('feed.html') # Página principal (Feed TikTok style)

@app.route('/login-page')
def login_page():
    return render_template('login.html')

@app.route('/register-page')
def register_page():
    return render_template('register.html')

@app.route('/profile')
def my_profile_page():
    return render_template('profile.html') # Nueva página de perfil

# --- API: REGISTRO (CON GAMIFICACIÓN) ---
@app.route('/register', methods=['POST'])
def register():
    data = request.get_json() or {}

    class RegisterModel(BaseModel):
        username: str = Field(..., min_length=3, max_length=30)
        email: str = Field(..., pattern=r"^\S+@\S+\.\S+$")
        password: str = Field(..., min_length=6)

    # Compatibilidad pydantic v2/v1 - dejar que ValidationError se propague al handler
    try:
        payload = RegisterModel.model_validate(data)
    except AttributeError:
        payload = RegisterModel(**data)

    username = payload.username
    email = payload.email
    password = payload.password

    if users_collection.find_one({"email": email}):
        return jsonify({"error": "El email ya está registrado"}), 409

    if users_collection.find_one({"username": username}):
        return jsonify({"error": "El username ya está en uso"}), 409

    hashed_password = bcrypt.generate_password_hash(password).decode('utf-8')

    # --- SCHEMA V2: EL USUARIO MODERNO ---
    new_user = {
        "username": username,
        "email": email,
        "password": hashed_password,
        "role": "user",
        "created_at": datetime.now(timezone.utc),
        
        # Privacidad y Social
        "is_private": False,
        "followers": [],
        "following": [],
        "friends": [],
        "friend_requests": [],

        # Gamificación y Rachas
        "reputation": 100,
        "streak": {"days": 0, "last_active": None, "frozen": False},
        "inventory": {"chests": 0, "skins": ["default"]},
        
        # Intereses (Tags)
        "tags_interest": {}
    }

    result = users_collection.insert_one(new_user)

    return jsonify({"message": "Cuenta creada", "username": username}), 201

# --- API: LOGIN ---
@app.route('/login', methods=['POST'])
def login():
    data = request.get_json()
    email = data.get('email')
    password = data.get('password')

    user = users_collection.find_one({"email": email})

    if user and bcrypt.check_password_hash(user['password'], password):
        # Gamification: streak handling on daily login
        now = datetime.now(timezone.utc)
        streak = user.get('streak', {}) or {}
        last_active = streak.get('last_active')
        days = int(streak.get('days', 0) or 0)
        frozen = bool(streak.get('frozen', False))

        delta_days = None
        try:
            if last_active:
                delta_days = (now.date() - last_active.date()).days
        except Exception:
            delta_days = None

        rep_gain = 0
        chest_gain = 0

        # Determine streak logic
        if delta_days is None:
            # First time (no last_active) -> start streak
            days = 1
            rep_gain += STREAK_DAILY_REP
        elif delta_days == 0:
            # already logged today -> no change
            pass
        elif delta_days == 1 or (delta_days > 1 and frozen):
            # continued streak (or saved by lifesaver)
            days = days + 1
            rep_gain += STREAK_DAILY_REP
            frozen = False
        else:
            # missed more than one day and not frozen -> break streak, start new
            days = 1

        # award chest every CHEST_EVERY_DAYS
        if days and days % CHEST_EVERY_DAYS == 0:
            chest_gain = 1

        # Persist streak, rep and inventory changes atomically
        update_ops = {}
        set_ops = {"streak.last_active": now, "streak.days": days, "streak.frozen": frozen}
        inc_ops = {}
        if rep_gain > 0:
            inc_ops['reputation'] = rep_gain
        if chest_gain > 0:
            inc_ops['inventory.chests'] = chest_gain
            # give a lifesaver item from chest by default
            inc_ops['inventory.lifesavers'] = 1

        ops = {}
        if set_ops:
            ops['$set'] = set_ops
        if inc_ops:
            ops['$inc'] = inc_ops
        if ops:
            users_collection.update_one({"_id": user['_id']}, ops)

        # Generar JWT
        secret = app.config['SECRET_KEY']
        payload = {
            'sub': str(user['_id']),
            'email': user['email'],
            'exp': datetime.now(timezone.utc) + timedelta(hours=2)
        }
        token = jwt.encode(payload, secret, algorithm='HS256')

        # compute fire color
        def fire_color(day_count: int):
            if day_count >= 10:
                return 'violet'
            if day_count >= 4:
                return 'blue'
            return 'orange'

        # reload user summary
        user = users_collection.find_one({"_id": user['_id']}, { 'password': 0 })

        return jsonify({
            "message": "Login exitoso",
            "username": user['username'],
            "email": user['email'],
            "role": user.get('role', 'user'),
            "reputation": user.get('reputation', 0),
            "id": str(user['_id']),
            "token": token,
            "streak": {"days": user.get('streak', {}).get('days', 0), "fire_color": fire_color(user.get('streak', {}).get('days', 0))},
            "inventory": user.get('inventory', {})
        }), 200
    else:
        return jsonify({"error": "Credenciales inválidas"}), 401


def require_auth(fn):
    def wrapper(*args, **kwargs):
        auth = request.headers.get('Authorization', '')
        if not auth.startswith('Bearer '):
            return jsonify({"error": "missing_token"}), 401
        token = auth.split(' ', 1)[1]
        try:
            data = jwt.decode(token, app.config['SECRET_KEY'], algorithms=['HS256'])
            user_id = data.get('sub')
            user = users_collection.find_one({"_id": ObjectId(user_id)})
            if not user:
                return jsonify({"error": "invalid_token_user"}), 401
            g.current_user = user
        except jwt.ExpiredSignatureError:
            return jsonify({"error": "token_expired"}), 401
        except Exception as e:
            return jsonify({"error": "invalid_token", "message": str(e)}), 401
        return fn(*args, **kwargs)
    wrapper.__name__ = fn.__name__
    return wrapper

# --- API: OBTENER PERFIL ---
@app.route('/api/profile/<username>', methods=['GET'])
def get_profile(username):
    user = users_collection.find_one({"username": username}, {"password": 0}) # Ocultamos password

    if not user:
        return jsonify({"error": "Usuario no encontrado"}), 404

    # Serializar campos que pueden contener ObjectId o datetime
    def serialize_doc(doc: dict):
        out = {}
        for k, v in doc.items():
            if isinstance(v, ObjectId):
                out[k] = str(v)
            elif isinstance(v, list):
                new_list = []
                for item in v:
                    if isinstance(item, ObjectId):
                        new_list.append(str(item))
                    else:
                        new_list.append(item)
                out[k] = new_list
            elif hasattr(v, 'isoformat') and not isinstance(v, str):
                # datetime-like
                try:
                    out[k] = v.isoformat()
                except Exception:
                    out[k] = str(v)
            else:
                out[k] = v
        return out

    return jsonify(serialize_doc(user)), 200


@app.route('/api/profile/<username>/followers', methods=['GET'])
def profile_followers(username):
    # Return followers list, masking private follower usernames as 'Anónimo' unless they are friends
    profile = users_collection.find_one({"username": username})
    if not profile:
        return jsonify({"error": "Usuario no encontrado"}), 404

    # requester (may be None)
    requester = None
    try:
        auth = request.headers.get('Authorization', '')
        if auth.startswith('Bearer '):
            token = auth.split(' ', 1)[1]
            data = jwt.decode(token, app.config['SECRET_KEY'], algorithms=['HS256'])
            requester = users_collection.find_one({"_id": ObjectId(data.get('sub'))})
    except Exception:
        requester = None

    followers = profile.get('followers', []) or []
    out = []
    for fid in followers:
        fdoc = users_collection.find_one({"_id": fid}, {"username": 1, "is_private": 1})
        if not fdoc:
            continue
        # If follower is private and not friend with profile owner, mask
        if fdoc.get('is_private') and (requester is None or fid not in (profile.get('friends') or []) ):
            out.append({"id": str(fid), "username": "Anónimo", "is_private": True})
        else:
            out.append({"id": str(fid), "username": fdoc.get('username'), "is_private": bool(fdoc.get('is_private'))})

    return jsonify(out), 200


# --- COMMENTS ---
comments_collection = None
try:
    comments_collection = db.comments
except Exception:
    comments_collection = None


def can_view_post(user, post):
    # user may be None (anonymous)
    owner_id = post.get('user_id')
    # If profile owner set profile to private, only friends or owner can view any post
    owner = users_collection.find_one({"_id": owner_id})
    if owner and owner.get('is_private'):
        if not user:
            return False
        if user.get('_id') == owner_id or user.get('_id') in (owner.get('friends') or []):
            return True
        return False
    # Otherwise check visibility
    vis = post.get('visibility', 'public')
    if vis == 'public':
        return True
    if not user:
        return False
    # friends visibility
    if vis == 'friends':
        return user.get('_id') in (owner.get('friends') or []) or user.get('_id') == owner_id
    if vis == 'private':
        return user.get('_id') == owner_id
    return False


@app.route('/api/posts/<post_id>/comments', methods=['POST'])
@require_auth
def add_comment(post_id):
    if comments_collection is None:
        return jsonify({"error": "comments_not_available"}), 500
    try:
        oid = ObjectId(post_id)
    except Exception:
        return jsonify({"error": "invalid_post_id"}), 400

    post = posts_collection.find_one({"_id": oid})
    if not post:
        return jsonify({"error": "post_not_found"}), 404

    if not can_view_post(g.current_user, post):
        return jsonify({"error": "forbidden"}), 403

    data = request.get_json() or {}
    text = data.get('text')
    if not text or not text.strip():
        return jsonify({"error": "empty_comment"}), 400

    comment = {
        'post_id': oid,
        'user_id': g.current_user.get('_id'),
        'username': g.current_user.get('username'),
        'text': text.strip(),
        'created_at': datetime.now(timezone.utc)
    }
    comments_collection.insert_one(comment)
    return jsonify({"message": "comment_added"}), 201


@app.route('/api/posts/<post_id>/tap', methods=['POST'])
@require_auth
def tap_post(post_id):
    """Tap Tap: reveal random pieces of a time-capsule post for the authenticated user."""
    try:
        oid = ObjectId(post_id)
    except Exception:
        return jsonify({"error": "invalid_post_id"}), 400

    post = posts_collection.find_one({"_id": oid})
    if not post:
        return jsonify({"error": "post_not_found"}), 404

    now = datetime.now(timezone.utc)
    unlock_at = make_aware(post.get('unlock_at'))
    if not unlock_at or unlock_at <= now:
        return jsonify({"error": "not_time_capsule_or_unlocked"}), 400

    user_id = g.current_user.get('_id')
    user_key = str(user_id)
    pieces = int(post.get('pieces', 100) or 100)
    rev_map = post.get('tap_reveals', {}) or {}
    revealed = set(rev_map.get(user_key, []))

    remaining = set(range(pieces)) - revealed
    if not remaining:
        return jsonify({"message": "already_fully_revealed", "percent": 100}), 200

    # reveal N random pieces (small UX boost)
    reveal_n = min(5, len(remaining))
    newly = random.sample(list(remaining), reveal_n)
    revealed.update(newly)

    # persist updated reveals for this user
    rev_map[user_key] = list(revealed)
    posts_collection.update_one({"_id": oid}, {"$set": {"tap_reveals": rev_map}})

    percent = int(len(revealed) / pieces * 100)
    return jsonify({"newly_revealed": newly, "percent": percent}), 200


@app.route('/api/posts/<post_id>/view', methods=['POST'])
@require_auth
def view_post_track(post_id):
    """Track that the authenticated user viewed a post — update `tags_interest` for recommendation."""
    try:
        oid = ObjectId(post_id)
    except Exception:
        return jsonify({}), 200

    post = posts_collection.find_one({"_id": oid})
    if not post:
        return jsonify({}), 200

    user = g.current_user
    # increment counters for each tag the user consumed
    tags = post.get('tags', []) or []
    if tags:
        inc_map = {}
        for t in tags:
            inc_map[f"tags_interest.{t}"] = 1
        try:
            users_collection.update_one({"_id": user['_id']}, {"$inc": inc_map})
        except Exception:
            pass

    return jsonify({"message": "view_tracked", "tags": tags}), 200


@app.route('/api/posts/<post_id>/comments', methods=['GET'])
def list_comments(post_id):
    if comments_collection is None:
        return jsonify([]), 200
    try:
        oid = ObjectId(post_id)
    except Exception:
        return jsonify([]), 200

    cursor = comments_collection.find({'post_id': oid}).sort('created_at', 1)
    out = []
    for c in cursor:
        out.append({
            'id': str(c.get('_id')),
            'user': c.get('username'),
            'user_id': str(c.get('user_id')),
            'text': c.get('text'),
            'created_at': c.get('created_at').isoformat() if c.get('created_at') else None
        })
    return jsonify(out), 200

# --- LÓGICA DE POSTS V11 (CON TAGS Y PRIVACIDAD) ---

@app.route('/api/posts', methods=['POST'])
@require_auth
def create_post_v11():
    data = request.get_json() or {}

    class PostModel(BaseModel):
        email: Optional[str] = None
        content: Optional[str] = None
        video_url: str = Field(..., min_length=5)
        tags: List[str] = []
        visibility: Literal['public', 'friends', 'private'] = 'public'
        unlock_at: Optional[str] = None  # ISO datetime string for Time Capsule
        pieces: Optional[int] = None  # number of tap pieces (default 100)

    # Compatibilidad pydantic v2/v1 - dejar que ValidationError se propague al handler
    try:
        payload = PostModel.model_validate(data)
    except AttributeError:
        payload = PostModel(**data)

    # email ignored for authenticated requests
    email = getattr(g, 'current_user', {}).get('email') if getattr(g, 'current_user', None) else None
    content = payload.content
    video_url = payload.video_url
    tags = payload.tags
    visibility = payload.visibility
    user = g.current_user
    # parse optional unlock_at
    unlock_at = None
    pieces = None
    raw_unlock = data.get('unlock_at') or getattr(payload, 'unlock_at', None)
    raw_pieces = data.get('pieces') or getattr(payload, 'pieces', None)
    if raw_unlock:
        try:
            unlock_at = datetime.fromisoformat(raw_unlock)
            if unlock_at.tzinfo is None:
                unlock_at = unlock_at.replace(tzinfo=timezone.utc)
        except Exception:
            unlock_at = None
    if raw_pieces:
        try:
            pieces = int(raw_pieces)
            if pieces <= 0:
                pieces = None
        except Exception:
            pieces = None

    new_post = {
        "user_id": user['_id'],
        "author": user['username'],
        "content": content,
        "video_url": video_url,
        "type": "video",
        "tags": tags,
        "visibility": visibility,
        "likes": 0,
        "liked_by": [],
        "unlock_at": unlock_at,
        "pieces": pieces or 100,
        "tap_reveals": {},  # map user_id_str -> list of revealed piece indices
        "created_at": datetime.now(timezone.utc)
    }

    posts_collection.insert_one(new_post)

    users_collection.update_one({"_id": user['_id']}, {"$inc": {"reputation": 5}})

    return jsonify({"message": "Publicado exitosamente (+5 Reputación)", "new_rep": user.get('reputation', 0) + 5}), 201

@app.route('/api/posts', methods=['GET'])
def get_posts_v11():
    # Filtrado según visibilidad y relación con el usuario
    user = None
    try:
        auth = request.headers.get('Authorization', '')
        if auth.startswith('Bearer '):
            token = auth.split(' ', 1)[1]
            data = jwt.decode(token, app.config['SECRET_KEY'], algorithms=['HS256'])
            user = users_collection.find_one({"_id": ObjectId(data.get('sub'))})
    except Exception:
        user = None

    query = {"visibility": "public"}
    # If authenticated, expand results to include followed users and friends visibility
    if user:
        following_ids = user.get('following', []) or []
        friends_ids = user.get('friends', []) or []
        # show posts that are public OR (by someone you follow and not private) OR (by friend and friends) OR your own posts
        query = {
            "$or": [
                {"visibility": "public"},
                {"user_id": {"$in": following_ids}, "visibility": {"$in": ["public", "friends"]}},
                {"user_id": {"$in": friends_ids}, "visibility": {"$in": ["public", "friends"]}},
                {"user_id": user.get('_id')}
            ]
        }

    cursor = posts_collection.find(query).sort("created_at", -1).limit(50)
    output = []
    for post in cursor:
        liked = False
        if user and 'liked_by' in post and user.get('_id') in post.get('liked_by', []):
            liked = True
        # handle time-capsule locked posts
        locked = False
        reveal_progress = 0
        now = datetime.now(timezone.utc)
        unlock_at = make_aware(post.get('unlock_at'))
        if unlock_at and unlock_at > now:
            locked = True
            # compute reveal progress for this requester
            if user:
                rev_map = post.get('tap_reveals', {}) or {}
                user_key = str(user.get('_id'))
                revealed = rev_map.get(user_key, [])
                reveal_progress = int(len(revealed) / max(1, post.get('pieces', 100)) * 100)

        output.append({
            "id": str(post['_id']),
            "author": post['author'],
            "desc": post.get('content', '' if not locked else ''),
            "video": post.get('video_url', '' if not locked else ''),
            "likes": post.get('likes', 0),
            "tags": post.get('tags', []),
            "visibility": post.get('visibility', 'public'),
            "liked": liked
            ,"locked": locked,
            "reveal_progress": reveal_progress
        })

    return jsonify(output), 200


@app.route('/api/feed/for-you', methods=['GET'])
def feed_for_you():
    """Feed 'For You': mezcla posts según tags de interés y popularidad.
    Si el usuario está autenticado, usamos `tags_interest` para ponderar resultados.
    """
    user = None
    try:
        auth = request.headers.get('Authorization', '')
        if auth.startswith('Bearer '):
            token = auth.split(' ', 1)[1]
            data = jwt.decode(token, app.config['SECRET_KEY'], algorithms=['HS256'])
            user = users_collection.find_one({"_id": ObjectId(data.get('sub'))})
    except Exception:
        user = None

    # base query: public posts for anonymous, expanded for authenticated
    if user:
        following_ids = user.get('following', []) or []
        friends_ids = user.get('friends', []) or []
        query = {
            "$or": [
                {"visibility": "public"},
                {"user_id": {"$in": following_ids}, "visibility": {"$in": ["public", "friends"]}},
                {"user_id": {"$in": friends_ids}, "visibility": {"$in": ["public", "friends"]}},
                {"user_id": user.get('_id')}
            ]
        }
    else:
        query = {"visibility": "public"}

    # Fetch candidate posts (bounded) and score in-memory
    candidates = list(posts_collection.find(query).limit(200))

    def score_post(p):
        s = p.get('likes', 0) or 0
        # Tag boost if user has interests
        if user:
            tags_interest = user.get('tags_interest', {}) or {}
            for t in p.get('tags', []) or []:
                # weight by interest value if available
                w = tags_interest.get(t, 1)
                try:
                    s += float(w) * 5
                except Exception:
                    s += 5
        # recency bonus (small)
        dt = p.get('created_at')
        if dt and hasattr(dt, 'timestamp'):
            age_hours = (datetime.now(timezone.utc) - dt).total_seconds() / 3600.0
            if age_hours < 24:
                s += max(0, (24 - age_hours) / 24.0) * 2
        return s

    scored = [(score_post(p), p) for p in candidates]
    scored.sort(key=lambda x: (x[0], x[1].get('created_at')), reverse=True)

    out = []
    limit = int(request.args.get('limit', 50))
    for score, post in scored[:limit]:
        liked = False
        if user and 'liked_by' in post and user.get('_id') in post.get('liked_by', []):
            liked = True
        # time-capsule locked handling
        locked = False
        reveal_progress = 0
        now = datetime.now(timezone.utc)
        unlock_at = make_aware(post.get('unlock_at'))
        if unlock_at and unlock_at > now:
            locked = True
            if user:
                rev_map = post.get('tap_reveals', {}) or {}
                user_key = str(user.get('_id'))
                revealed = rev_map.get(user_key, [])
                reveal_progress = int(len(revealed) / max(1, post.get('pieces', 100)) * 100)

        out.append({
            "id": str(post['_id']),
            "author": post.get('author'),
            "desc": post.get('content', ''),
            "video": post.get('video_url', ''),
            "likes": post.get('likes', 0),
            "tags": post.get('tags', []),
            "visibility": post.get('visibility', 'public'),
            "liked": liked,
            "score": score,
            "locked": locked,
            "reveal_progress": reveal_progress
        })

    return jsonify(out), 200


@app.route('/api/feed/friends', methods=['GET'])
@require_auth
def feed_friends():
    """Feed exclusivo de amigos: posts creados por miembros del círculo de amigos.
    Requiere autenticación.
    """
    user = g.current_user
    friends_ids = user.get('friends', []) or []
    if not friends_ids:
        return jsonify([]), 200

    # Dado que son amigos, permitimos visibilidad 'public' y 'friends'
    cursor = posts_collection.find({"user_id": {"$in": friends_ids}, "visibility": {"$in": ["public", "friends"]}}).sort('created_at', -1).limit(50)
    out = []
    for post in cursor:
        liked = False
        if 'liked_by' in post and user.get('_id') in post.get('liked_by', []):
            liked = True
        # time-capsule handling
        locked = False
        reveal_progress = 0
        now = datetime.now(timezone.utc)
        unlock_at = make_aware(post.get('unlock_at'))
        if unlock_at and unlock_at > now:
            locked = True
            rev_map = post.get('tap_reveals', {}) or {}
            user_key = str(user.get('_id'))
            revealed = rev_map.get(user_key, [])
            reveal_progress = int(len(revealed) / max(1, post.get('pieces', 100)) * 100)

        out.append({
            "id": str(post['_id']),
            "author": post.get('author'),
            "desc": post.get('content', ''),
            "video": post.get('video_url', ''),
            "likes": post.get('likes', 0),
            "tags": post.get('tags', []),
            "visibility": post.get('visibility', 'public'),
            "liked": liked,
            "locked": locked,
            "reveal_progress": reveal_progress
        })

    return jsonify(out), 200


@app.route('/api/profile/<username>/posts', methods=['GET'])
def get_profile_posts(username):
    # Returns posts for a given username respecting visibility rules
    profile = users_collection.find_one({"username": username})
    if not profile:
        return jsonify({"error": "Usuario no encontrado"}), 404

    # Determine requester
    requester = None
    try:
        auth = request.headers.get('Authorization', '')
        if auth.startswith('Bearer '):
            token = auth.split(' ', 1)[1]
            data = jwt.decode(token, app.config['SECRET_KEY'], algorithms=['HS256'])
            requester = users_collection.find_one({"_id": ObjectId(data.get('sub'))})
    except Exception:
        requester = None

    # Build visibility filter: if profile is private, only owner or friends can see any posts
    if profile.get('is_private'):
        if requester and (requester.get('_id') == profile.get('_id') or requester.get('_id') in (profile.get('friends') or [])):
            query = {"user_id": profile.get('_id')}
        else:
            return jsonify({"error": "profile_private"}), 403
    else:
        # public profile: owner sees all, friends see public+friends, others see public
        if requester and requester.get('_id') == profile.get('_id'):
            query = {"user_id": profile.get('_id')}
        else:
            is_friend = requester and requester.get('_id') in (profile.get('friends') or [])
            if is_friend:
                query = {"user_id": profile.get('_id'), "visibility": {"$in": ["public", "friends"]}}
            else:
                query = {"user_id": profile.get('_id'), "visibility": "public"}

    cursor = posts_collection.find(query).sort('created_at', -1).limit(50)
    out = []
    now = datetime.now(timezone.utc)
    for post in cursor:
        liked = False
        if requester and 'liked_by' in post and requester.get('_id') in post.get('liked_by', []):
            liked = True
        
        # Time capsule handling
        locked = False
        reveal_progress = 0
        unlock_at = make_aware(post.get('unlock_at'))
        if unlock_at and unlock_at > now:
            locked = True
            if requester:
                rev_map = post.get('tap_reveals', {}) or {}
                user_key = str(requester.get('_id'))
                revealed = rev_map.get(user_key, [])
                reveal_progress = int(len(revealed) / max(1, post.get('pieces', 100)) * 100)
        
        out.append({
            "id": str(post['_id']),
            "video": post.get('video_url', ''),
            "desc": post.get('content', ''),
            "likes": post.get('likes', 0),
            "liked": liked,
            "tags": post.get('tags', []),
            "locked": locked,
            "reveal_progress": reveal_progress
        })

    return jsonify(out), 200


# --- POST EDIT / DELETE (propietario sólo) ---
@app.route('/api/posts/<post_id>', methods=['PUT', 'PATCH'])
@require_auth
def edit_post(post_id):
    try:
        oid = ObjectId(post_id)
    except Exception:
        return jsonify({"error": "invalid_post_id"}), 400

    post = posts_collection.find_one({"_id": oid})
    if not post:
        return jsonify({"error": "post_not_found"}), 404

    liked_by = post.get('liked_by', [])
    # safeguard against unbounded array growth
    if len(liked_by) >= MAX_LIKED_BY:
        return jsonify({'error': 'like_list_limit_reached', 'hint': 'move likes to a separate collection for scale'}), 413
    # Sólo el autor puede editar
    if post.get('user_id') != g.current_user.get('_id'):
        return jsonify({"error": "forbidden"}), 403

    data = request.get_json() or {}
    update = {}
    if 'content' in data:
        update['content'] = data['content']
    if 'video_url' in data:
        update['video_url'] = data['video_url']
    if 'tags' in data:
        update['tags'] = data['tags']
    if 'visibility' in data:
        update['visibility'] = data['visibility']

    if not update:
        return jsonify({"error": "no_changes_provided"}), 400

    posts_collection.update_one({"_id": oid}, {"$set": update})
    return jsonify({"message": "post_updated"}), 200


@app.route('/api/posts/<post_id>', methods=['DELETE'])
@require_auth
def delete_post(post_id):
    try:
        oid = ObjectId(post_id)
    except Exception:
        return jsonify({"error": "invalid_post_id"}), 400

    post = posts_collection.find_one({"_id": oid})
    if not post:
        return jsonify({"error": "post_not_found"}), 404

    if post.get('user_id') != g.current_user.get('_id'):
        return jsonify({"error": "forbidden"}), 403

    posts_collection.delete_one({"_id": oid})

    # Reducir reputación del autor en 5 (no negativo)
    users_collection.update_one({"_id": g.current_user.get('_id')}, {"$inc": {"reputation": -5}})
    user = users_collection.find_one({"_id": g.current_user.get('_id')})
    if user and user.get('reputation', 0) < 0:
        users_collection.update_one({"_id": g.current_user.get('_id')}, {"$set": {"reputation": 0}})

    return jsonify({"message": "post_deleted"}), 200


# --- LIKES ---
@app.route('/api/posts/<post_id>/like', methods=['POST'])
@require_auth
def like_post(post_id):
    try:
        oid = ObjectId(post_id)
    except Exception:
        return jsonify({"error": "invalid_post_id"}), 400

    user_id = g.current_user.get('_id')
    # Add like only if not already liked
    res = posts_collection.update_one({"_id": oid, "liked_by": {"$ne": user_id}}, {"$addToSet": {"liked_by": user_id}, "$inc": {"likes": 1}})
    if res.modified_count == 0:
        return jsonify({"message": "already_liked"}), 200

    # Increment reputation for the post owner
    post = posts_collection.find_one({"_id": oid})
    owner_id = post.get('user_id') if post else None
    if owner_id:
        try:
            users_collection.update_one({"_id": owner_id}, {"$inc": {"reputation": REP_RECEIVE_LIKE}})
        except Exception:
            pass

    return jsonify({"message": "liked", "likes": post.get('likes', 0) if post else posts_collection.find_one({"_id": oid}).get('likes', 0)}), 200


@app.route('/api/posts/<post_id>/like', methods=['DELETE'])
@require_auth
def unlike_post(post_id):
    try:
        oid = ObjectId(post_id)
    except Exception:
        return jsonify({"error": "invalid_post_id"}), 400

    user_id = g.current_user.get('_id')
    res = posts_collection.update_one({"_id": oid, "liked_by": user_id}, {"$pull": {"liked_by": user_id}, "$inc": {"likes": -1}})
    if res.modified_count == 0:
        return jsonify({"message": "not_liked"}), 200
    # Ensure likes not negative
    post = posts_collection.find_one({"_id": oid})
    if post.get('likes', 0) < 0:
        posts_collection.update_one({"_id": oid}, {"$set": {"likes": 0}})
    # Optionally reduce reputation of owner when unliked (skip to avoid abuse)
    return jsonify({"message": "unliked", "likes": posts_collection.find_one({"_id": oid}).get('likes', 0)}), 200


# --- FOLLOW / UNFOLLOW ---
@app.route('/api/follow', methods=['POST'])
@require_auth
def follow_user():
    data = request.get_json() or {}
    target = data.get('target_username')
    if not target:
        return jsonify({"error": "target_required"}), 400

    if target == g.current_user.get('username'):
        return jsonify({"error": "cannot_follow_self"}), 400

    target_user = users_collection.find_one({"username": target})
    if not target_user:
        return jsonify({"error": "target_not_found"}), 404

    # If the target profile is private, create a friend request instead of immediate follow
    if target_user.get('is_private'):
        # do not duplicate requests
        if g.current_user.get('_id') in (target_user.get('friend_requests') or []):
            return jsonify({"message": "request_already_sent"}), 200
        users_collection.update_one({"_id": target_user['_id']}, {"$addToSet": {"friend_requests": g.current_user.get('_id')}})
        return jsonify({"message": "friend_request_sent_instead_of_follow"}), 200

    # Añadir follower y following atomically for public targets
    users_collection.update_one({"_id": target_user['_id']}, {"$addToSet": {"followers": g.current_user.get('_id')}})
    users_collection.update_one({"_id": g.current_user.get('_id')}, {"$addToSet": {"following": target_user['_id']}})

    return jsonify({"message": "followed"}), 200


@app.route('/api/follow', methods=['DELETE'])
@require_auth
def unfollow_user():
    data = request.get_json() or {}
    target = data.get('target_username')
    if not target:
        return jsonify({"error": "target_required"}), 400

    target_user = users_collection.find_one({"username": target})
    if not target_user:
        return jsonify({"error": "target_not_found"}), 404

    users_collection.update_one({"_id": target_user['_id']}, {"$pull": {"followers": g.current_user.get('_id')}})
    users_collection.update_one({"_id": g.current_user.get('_id')}, {"$pull": {"following": target_user['_id']}})

    return jsonify({"message": "unfollowed"}), 200


# --- FRIEND REQUESTS ---
@app.route('/api/friends/request', methods=['POST'])
@require_auth
def send_friend_request():
    data = request.get_json() or {}
    target = data.get('target_username')
    if not target:
        return jsonify({"error": "target_required"}), 400

    if target == g.current_user.get('username'):
        return jsonify({"error": "cannot_request_self"}), 400

    target_user = users_collection.find_one({"username": target})
    if not target_user:
        return jsonify({"error": "target_not_found"}), 404

    # Avoid duplicate requests
    if g.current_user.get('_id') in target_user.get('friend_requests', []):
        return jsonify({"error": "already_requested"}), 400

    # If already friends
    if g.current_user.get('_id') in target_user.get('friends', []):
        return jsonify({"error": "already_friends"}), 400

    users_collection.update_one({"_id": target_user['_id']}, {"$addToSet": {"friend_requests": g.current_user.get('_id')}})
    return jsonify({"message": "friend_request_sent"}), 200


@app.route('/api/friends/accept', methods=['POST'])
@require_auth
def accept_friend_request():
    data = request.get_json() or {}
    requester = data.get('requester_username')
    if not requester:
        return jsonify({"error": "requester_required"}), 400

    requester_user = users_collection.find_one({"username": requester})
    if not requester_user:
        return jsonify({"error": "requester_not_found"}), 404

    # Check request exists
    if requester_user.get('_id') not in g.current_user.get('friend_requests', []):
        return jsonify({"error": "no_such_request"}), 400

    # Add each other as friends and remove request
    users_collection.update_one({"_id": g.current_user.get('_id')}, {"$addToSet": {"friends": requester_user['_id']}, "$pull": {"friend_requests": requester_user['_id']}})
    users_collection.update_one({"_id": requester_user['_id']}, {"$addToSet": {"friends": g.current_user.get('_id')}})

    return jsonify({"message": "friend_request_accepted"}), 200


@app.route('/api/friends/reject', methods=['POST'])
@require_auth
def reject_friend_request():
    data = request.get_json() or {}
    requester = data.get('requester_username')
    if not requester:
        return jsonify({"error": "requester_required"}), 400

    requester_user = users_collection.find_one({"username": requester})
    if not requester_user:
        return jsonify({"error": "requester_not_found"}), 404

    users_collection.update_one({"_id": g.current_user.get('_id')}, {"$pull": {"friend_requests": requester_user['_id']}})
    return jsonify({"message": "friend_request_rejected"}), 200


@app.route('/health', methods=['GET'])
def health():
    """Health endpoint: comprueba estado de la app y latencia de la BD."""
    result = {"app": "ok"}

    # Medir latencia de BD
    if client is None:
        result['db'] = 'unavailable'
        return jsonify(result), 503

    try:
        start = datetime.now(timezone.utc)
        client.admin.command('ping')
        end = datetime.now(timezone.utc)
        latency_ms = (end - start).total_seconds() * 1000
        result['db'] = 'ok'
        result['db_latency_ms'] = round(latency_ms, 2)
        return jsonify(result), 200
    except Exception as e:
        result['db'] = 'error'
        result['error'] = str(e)
        return jsonify(result), 503


@app.route('/api/streak/use-lifesaver', methods=['POST'])
@require_auth
def use_lifesaver():
    """Consume un item 'lifesaver' para proteger la racha del siguiente día perdido.
    Reduce `inventory.lifesavers` en 1 y marca `streak.frozen` = True para la cuenta.
    """
    user = g.current_user
    inv = user.get('inventory', {}) or {}
    lifesavers = int(inv.get('lifesavers', 0) or 0)
    if lifesavers <= 0:
        return jsonify({'error': 'no_lifesavers'}), 400

    users_collection.update_one({'_id': user['_id']}, {'$inc': {'inventory.lifesavers': -1}, '$set': {'streak.frozen': True}})
    return jsonify({'message': 'lifesaver_used'}), 200

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
