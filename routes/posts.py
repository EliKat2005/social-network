"""
Posts routes: CRUD, likes, comments, time capsule
"""
from flask import Blueprint, request, jsonify, g
from datetime import datetime, timezone
from bson import ObjectId
import random
import os
from pydantic import ValidationError
import jwt
from werkzeug.utils import secure_filename

from database import get_users_collection, get_posts_collection, get_comments_collection
from utils.auth import require_auth
from utils.helpers import make_aware, can_view_post, serialize_doc
from utils.validation import PostModel

posts_bp = Blueprint('posts', __name__)

# Configs
MAX_LIKED_BY = int(os.getenv('MAX_LIKED_BY', '10000'))
REP_RECEIVE_LIKE = int(os.getenv('REP_RECEIVE_LIKE', '2'))
REP_POST_CREATE = int(os.getenv('REP_POST_CREATE', '5'))

# Video upload config
UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'static', 'uploads')
ALLOWED_EXTENSIONS = {'mp4', 'webm', 'ogg', 'mov', 'mkv', 'avi', 'flv'}
MAX_VIDEO_SIZE = 200 * 1024 * 1024  # 200MB (se comprimirá en el cliente)

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def get_user_revealed_pixels(rev_map, user_key):
    """Helper para obtener píxeles revelados soportando formato antiguo y nuevo"""
    user_data = rev_map.get(user_key, {})
    if isinstance(user_data, list):
        # Formato antiguo: solo array de índices
        return user_data
    else:
        # Formato nuevo: objeto con revealed y daily_taps
        return user_data.get('revealed', [])

def calculate_pieces_from_time(unlock_at):
    """Calcula automáticamente las piezas basándose en el tiempo hasta desbloqueo"""
    now = datetime.now(timezone.utc)
    unlock_time = make_aware(unlock_at)
    time_diff = unlock_time - now
    
    # Convertir a días (puede ser fracción)
    days = time_diff.total_seconds() / 86400
    
    # Fórmula: más días = más piezas
    # - Menos de 1 día: 50 piezas
    # - 1-2 días: 75 piezas
    # - 2-5 días: 100-150 piezas
    # - 5-10 días: 200-300 piezas
    # - 10+ días: 400-500 piezas
    pieces = int(min(500, max(50, days * 35)))
    return pieces

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

@posts_bp.route('/posts', methods=['POST'])
@require_auth
def create_post():
    """Create a new post"""
    users_collection = get_users_collection()
    posts_collection = get_posts_collection()
    user = g.current_user

    # Check if request is multipart (file upload) or JSON
    if request.content_type and 'multipart/form-data' in request.content_type:
        # File upload
        content = request.form.get('content', '')
        video_url = request.form.get('video_url', '')
        tags = request.form.get('tags', '[]')
        visibility = request.form.get('visibility', 'public')
        
        # Parse tags
        import json
        try:
            tags = json.loads(tags)
        except:
            tags = []
        
        # Handle video file
        if 'video' in request.files:
            video_file = request.files['video']
            if video_file and video_file.filename and allowed_file(video_file.filename):
                # Create upload folder if not exists
                os.makedirs(UPLOAD_FOLDER, exist_ok=True)
                
                # Generate unique filename
                timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
                filename = secure_filename(video_file.filename)
                # Siempre guardar como .webm ya que viene comprimido del cliente
                base_name = filename.rsplit('.', 1)[0]
                unique_filename = f"{user['username']}_{timestamp}_{base_name}.webm"
                filepath = os.path.join(UPLOAD_FOLDER, unique_filename)
                
                # Save file (ya viene comprimido del cliente)
                video_file.save(filepath)
                video_url = f"/static/uploads/{unique_filename}"
        
        unlock_at = request.form.get('unlock_at')
        pieces = request.form.get('pieces')
    else:
        # JSON request
        data = request.get_json() or {}
        
        try:
            payload = PostModel.model_validate(data)
        except AttributeError:
            payload = PostModel(**data)

        content = payload.content
        video_url = payload.video_url
        tags = payload.tags
        visibility = payload.visibility
        unlock_at = data.get('unlock_at') or getattr(payload, 'unlock_at', None)
        pieces = data.get('pieces') or getattr(payload, 'pieces', None)
    
    # Process unlock_at and pieces
    unlock_at_dt = None
    pieces_int = None
    
    if unlock_at:
        try:
            unlock_at_dt = datetime.fromisoformat(unlock_at)
            if unlock_at_dt.tzinfo is None:
                unlock_at_dt = unlock_at_dt.replace(tzinfo=timezone.utc)
            
            # Calcular piezas automáticamente basándose en el tiempo hasta desbloqueo
            now = datetime.now(timezone.utc)
            if unlock_at_dt > now:
                time_diff = unlock_at_dt - now
                days = time_diff.total_seconds() / 86400
                # Fórmula: más días = más piezas (50-500 rango)
                pieces_int = int(min(500, max(50, days * 35)))
            
        except Exception:
            unlock_at_dt = None
    
    # Si se proporciona pieces manualmente (desde API), úsalo
    if pieces and not pieces_int:
        try:
            pieces_int = int(pieces)
            if pieces_int <= 0:
                pieces_int = None
        except Exception:
            pieces_int = None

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
        "unlock_at": unlock_at_dt,
        "pieces": pieces_int or 100,
        "tap_reveals": {},
        "created_at": datetime.now(timezone.utc)
    }

    result = posts_collection.insert_one(new_post)
    users_collection.update_one({"_id": user['_id']}, {"$inc": {"reputation": REP_POST_CREATE}})

    return jsonify({
        "message": "Publicado exitosamente (+5 Reputación)",
        "post_id": str(result.inserted_id),
        "new_rep": user.get('reputation', 0) + REP_POST_CREATE
    }), 201

@posts_bp.route('/posts', methods=['GET'])
def get_posts():
    """Get posts feed"""
    users_collection = get_users_collection()
    posts_collection = get_posts_collection()
    
    user = None
    try:
        from flask import current_app
        auth = request.headers.get('Authorization', '')
        if auth.startswith('Bearer '):
            token = auth.split(' ', 1)[1]
            data = jwt.decode(token, current_app.config['SECRET_KEY'], algorithms=['HS256'])
            username = data.get('username')
            if username:
                user = users_collection.find_one({"username": username})
    except Exception:
        user = None
    except Exception:
        user = None

    query = {"visibility": "public"}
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

    cursor = posts_collection.find(query).sort("created_at", -1).limit(50)
    output = []
    for post in cursor:
        liked = False
        if user and 'liked_by' in post and user.get('_id') in post.get('liked_by', []):
            liked = True
        
        locked = False
        reveal_progress = 0
        revealed_indices = []
        now = datetime.now(timezone.utc)
        unlock_at = make_aware(post.get('unlock_at'))
        if unlock_at and unlock_at > now:
            locked = True
            if user:
                rev_map = post.get('tap_reveals', {}) or {}
                user_key = str(user.get('_id'))
                revealed = get_user_revealed_pixels(rev_map, user_key)
                revealed_indices = revealed  # Enviar los índices revelados
                pieces = post.get('pieces', 100)
                reveal_progress = int(len(revealed) / max(1, pieces) * 100)

        output.append({
            "id": str(post['_id']),
            "author": post['author'],
            "desc": post.get('content', '' if not locked else ''),
            "video": post.get('video_url', '' if not locked else ''),
            "likes": post.get('likes', 0),
            "tags": post.get('tags', []),
            "visibility": post.get('visibility', 'public'),
            "liked": liked,
            "locked": locked,
            "reveal_progress": reveal_progress,
            "revealed_indices": revealed_indices
        })

    return jsonify(output), 200

@posts_bp.route('/posts/<post_id>', methods=['PUT', 'PATCH'])
@require_auth
def edit_post(post_id):
    """Edit a post (owner only)"""
    posts_collection = get_posts_collection()
    
    try:
        oid = ObjectId(post_id)
    except Exception:
        return jsonify({"error": "invalid_post_id"}), 400

    post = posts_collection.find_one({"_id": oid})
    if not post:
        return jsonify({"error": "post_not_found"}), 404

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

@posts_bp.route('/posts/<post_id>', methods=['DELETE'])
@require_auth
def delete_post(post_id):
    """Delete a post (owner only)"""
    users_collection = get_users_collection()
    posts_collection = get_posts_collection()
    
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
    users_collection.update_one({"_id": g.current_user.get('_id')}, {"$inc": {"reputation": -5}})
    
    user = users_collection.find_one({"_id": g.current_user.get('_id')})
    if user and user.get('reputation', 0) < 0:
        users_collection.update_one({"_id": g.current_user.get('_id')}, {"$set": {"reputation": 0}})

    return jsonify({"message": "post_deleted"}), 200

@posts_bp.route('/posts/<post_id>/like', methods=['POST'])
@require_auth
def like_post(post_id):
    """Like a post"""
    users_collection = get_users_collection()
    posts_collection = get_posts_collection()
    
    try:
        oid = ObjectId(post_id)
    except Exception:
        return jsonify({"error": "invalid_post_id"}), 400

    user_id = g.current_user.get('_id')
    res = posts_collection.update_one(
        {"_id": oid, "liked_by": {"$ne": user_id}},
        {"$addToSet": {"liked_by": user_id}, "$inc": {"likes": 1}}
    )
    
    if res.modified_count == 0:
        return jsonify({"message": "already_liked"}), 200

    post = posts_collection.find_one({"_id": oid})
    owner_id = post.get('user_id') if post else None
    if owner_id:
        try:
            users_collection.update_one({"_id": owner_id}, {"$inc": {"reputation": REP_RECEIVE_LIKE}})
        except Exception:
            pass

    return jsonify({"message": "liked", "likes": post.get('likes', 0) if post else 0}), 200

@posts_bp.route('/posts/<post_id>/like', methods=['DELETE'])
@require_auth
def unlike_post(post_id):
    """Unlike a post"""
    posts_collection = get_posts_collection()
    
    try:
        oid = ObjectId(post_id)
    except Exception:
        return jsonify({"error": "invalid_post_id"}), 400

    user_id = g.current_user.get('_id')
    res = posts_collection.update_one(
        {"_id": oid, "liked_by": user_id},
        {"$pull": {"liked_by": user_id}, "$inc": {"likes": -1}}
    )
    
    if res.modified_count == 0:
        return jsonify({"message": "not_liked"}), 200
    
    post = posts_collection.find_one({"_id": oid})
    if post.get('likes', 0) < 0:
        posts_collection.update_one({"_id": oid}, {"$set": {"likes": 0}})
    
    return jsonify({"message": "unliked", "likes": posts_collection.find_one({"_id": oid}).get('likes', 0)}), 200

@posts_bp.route('/posts/<post_id>/comments', methods=['POST'])
@require_auth
def add_comment(post_id):
    """Add a comment to a post"""
    posts_collection = get_posts_collection()
    comments_collection = get_comments_collection()
    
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

@posts_bp.route('/posts/<post_id>/comments', methods=['GET'])
def list_comments(post_id):
    """List comments for a post"""
    comments_collection = get_comments_collection()
    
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

@posts_bp.route('/posts/<post_id>/tap', methods=['POST'])
@require_auth
def tap_post(post_id):
    """
    Tap Tap: reveal pieces of time capsule
    Mecánica mejorada:
    - Límite de taps diarios por usuario
    - Revelación proporcional al tiempo restante
    - Evita que se revele todo de golpe
    """
    posts_collection = get_posts_collection()
    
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
        return jsonify({"error": "not_time_capsule_or_unlocked", "unlocked": True}), 200

    user_id = g.current_user.get('_id')
    user_key = str(user_id)
    pieces = int(post.get('pieces', 100) or 100)
    rev_map = post.get('tap_reveals', {}) or {}
    
    # Obtener taps del usuario (estructura: {user_id: {"revealed": [indices], "daily_taps": {date: count}}})
    user_data = rev_map.get(user_key, {})
    if isinstance(user_data, list):
        # Migrar formato antiguo
        user_data = {"revealed": user_data, "daily_taps": {}}
        rev_map[user_key] = user_data
    
    revealed = set(user_data.get('revealed', []))
    daily_taps = user_data.get('daily_taps', {})
    
    # Calcular límite diario basado en el tiempo restante
    time_remaining = (unlock_at - now).total_seconds()
    days_remaining = max(1, time_remaining / 86400)  # Mínimo 1 día
    
    # Fórmula: Taps diarios = piezas totales / días restantes * factor de seguridad
    # Factor de seguridad: 0.5 = solo se puede revelar 50% del total por día
    daily_limit = max(5, int(pieces / days_remaining * 0.5))
    
    # Verificar límite diario
    today = now.date().isoformat()
    taps_today = daily_taps.get(today, 0)
    
    if taps_today >= daily_limit:
        return jsonify({
            "error": "daily_limit_reached",
            "message": f"Has alcanzado el límite de {daily_limit} taps por hoy. Vuelve mañana! ⏰",
            "taps_today": taps_today,
            "daily_limit": daily_limit,
            "percent": int(len(revealed) / pieces * 100)
        }), 429

    # Calcular cuántos píxeles revelar por tap (menos si es más largo el tiempo)
    # Si es para 1 día: revela 5 píxeles
    # Si es para 7 días: revela 1-2 píxeles
    pixels_per_tap = max(1, int(5 / max(1, days_remaining / 2)))
    
    remaining = set(range(pieces)) - revealed
    if not remaining:
        return jsonify({
            "message": "already_fully_revealed", 
            "percent": 100,
            "unlocked": False
        }), 200

    reveal_n = min(pixels_per_tap, len(remaining))
    newly = random.sample(list(remaining), reveal_n)
    revealed.update(newly)
    
    # Actualizar contador de taps diarios
    daily_taps[today] = taps_today + 1
    
    # Guardar en DB
    user_data['revealed'] = list(revealed)
    user_data['daily_taps'] = daily_taps
    rev_map[user_key] = user_data
    posts_collection.update_one({"_id": oid}, {"$set": {"tap_reveals": rev_map}})

    percent = int(len(revealed) / pieces * 100)
    
    return jsonify({
        "newly_revealed": newly, 
        "percent": percent,
        "pixels_revealed": reveal_n,
        "taps_today": daily_taps[today],
        "daily_limit": daily_limit,
        "days_remaining": round(days_remaining, 1),
        "unlocked": False
    }), 200

@posts_bp.route('/posts/<post_id>/view', methods=['POST'])
@require_auth
def view_post_track(post_id):
    """Track post view for recommendation"""
    users_collection = get_users_collection()
    posts_collection = get_posts_collection()
    
    try:
        oid = ObjectId(post_id)
    except Exception:
        return jsonify({}), 200

    post = posts_collection.find_one({"_id": oid})
    if not post:
        return jsonify({}), 200

    user = g.current_user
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

@posts_bp.route('/feed/for-you', methods=['GET'])
def feed_for_you():
    """Feed 'For You' with scoring"""
    from flask import current_app
    
    users_collection = get_users_collection()
    posts_collection = get_posts_collection()
    
    user = None
    try:
        auth = request.headers.get('Authorization', '')
        if auth.startswith('Bearer '):
            token = auth.split(' ', 1)[1]
            data = jwt.decode(token, current_app.config['SECRET_KEY'], algorithms=['HS256'])
            username = data.get('username')
            if username:
                user = users_collection.find_one({"username": username})
    except Exception:
        user = None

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

    candidates = list(posts_collection.find(query).limit(200))

    def score_post(p):
        s = p.get('likes', 0) or 0
        if user:
            tags_interest = user.get('tags_interest', {}) or {}
            for t in p.get('tags', []) or []:
                w = tags_interest.get(t, 1)
                try:
                    s += float(w) * 5
                except Exception:
                    s += 5
        dt = p.get('created_at')
        if dt:
            try:
                # Asegurar que ambos datetimes sean aware
                dt_aware = make_aware(dt)
                now_aware = datetime.now(timezone.utc)
                if dt_aware and hasattr(dt_aware, 'timestamp'):
                    age_hours = (now_aware - dt_aware).total_seconds() / 3600.0
                    if age_hours < 24:
                        s += max(0, (24 - age_hours) / 24.0) * 2
            except Exception:
                pass  # Ignorar errores de fecha
        return s

    scored = [(score_post(p), p) for p in candidates]
    scored.sort(key=lambda x: (x[0], x[1].get('created_at')), reverse=True)

    out = []
    limit = int(request.args.get('limit', 50))
    for score, post in scored[:limit]:
        liked = False
        if user and 'liked_by' in post and user.get('_id') in post.get('liked_by', []):
            liked = True
        
        locked = False
        reveal_progress = 0
        now = datetime.now(timezone.utc)
        unlock_at = make_aware(post.get('unlock_at'))
        if unlock_at and unlock_at > now:
            locked = True
            if user:
                rev_map = post.get('tap_reveals', {}) or {}
                user_key = str(user.get('_id'))
                revealed = get_user_revealed_pixels(rev_map, user_key)
                pieces = post.get('pieces', 100)
                reveal_progress = int(len(revealed) / max(1, pieces) * 100)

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

@posts_bp.route('/feed/friends', methods=['GET'])
@require_auth
def feed_friends():
    """Feed exclusive for friends"""
    posts_collection = get_posts_collection()
    
    user = g.current_user
    friends_ids = user.get('friends', []) or []
    if not friends_ids:
        return jsonify([]), 200

    cursor = posts_collection.find({
        "user_id": {"$in": friends_ids},
        "visibility": {"$in": ["public", "friends"]}
    }).sort('created_at', -1).limit(50)
    
    out = []
    for post in cursor:
        liked = False
        if 'liked_by' in post and user.get('_id') in post.get('liked_by', []):
            liked = True
        
        locked = False
        reveal_progress = 0
        revealed_indices = []
        now = datetime.now(timezone.utc)
        unlock_at = make_aware(post.get('unlock_at'))
        if unlock_at and unlock_at > now:
            locked = True
            rev_map = post.get('tap_reveals', {}) or {}
            user_key = str(user.get('_id'))
            revealed = get_user_revealed_pixels(rev_map, user_key)
            revealed_indices = revealed
            pieces = post.get('pieces', 100)
            reveal_progress = int(len(revealed) / max(1, pieces) * 100)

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
            "reveal_progress": reveal_progress,
            "revealed_indices": revealed_indices
        })

    return jsonify(out), 200

@posts_bp.route('/profile/<username>', methods=['GET'])
def get_profile(username):
    """Get user profile"""
    users_collection = get_users_collection()
    user = users_collection.find_one({"username": username}, {"password": 0})

    if not user:
        return jsonify({"error": "Usuario no encontrado"}), 404

    return jsonify(serialize_doc(user)), 200

@posts_bp.route('/profile/<username>/posts', methods=['GET'])
def get_profile_posts(username):
    """Get posts for a user profile"""
    from flask import current_app
    
    users_collection = get_users_collection()
    posts_collection = get_posts_collection()
    
    profile = users_collection.find_one({"username": username})
    if not profile:
        return jsonify({"error": "Usuario no encontrado"}), 404

    requester = None
    try:
        auth = request.headers.get('Authorization', '')
        if auth.startswith('Bearer '):
            token = auth.split(' ', 1)[1]
            data = jwt.decode(token, current_app.config['SECRET_KEY'], algorithms=['HS256'])
            requester = users_collection.find_one({"_id": ObjectId(data.get('sub'))})
    except Exception:
        requester = None

    if profile.get('is_private'):
        if requester and (requester.get('_id') == profile.get('_id') or requester.get('_id') in (profile.get('friends') or [])):
            query = {"user_id": profile.get('_id')}
        else:
            return jsonify({"error": "profile_private"}), 403
    else:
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
        
        locked = False
        reveal_progress = 0
        revealed_indices = []
        unlock_at = make_aware(post.get('unlock_at'))
        if unlock_at and unlock_at > now:
            locked = True
            if requester:
                rev_map = post.get('tap_reveals', {}) or {}
                user_key = str(requester.get('_id'))
                revealed = get_user_revealed_pixels(rev_map, user_key)
                revealed_indices = revealed
                pieces = post.get('pieces', 100)
                reveal_progress = int(len(revealed) / max(1, pieces) * 100)
        
        out.append({
            "id": str(post['_id']),
            "video": post.get('video_url', ''),
            "desc": post.get('content', ''),
            "likes": post.get('likes', 0),
            "liked": liked,
            "tags": post.get('tags', []),
            "locked": locked,
            "reveal_progress": reveal_progress,
            "revealed_indices": revealed_indices
        })

    return jsonify(out), 200

@posts_bp.route('/profile/<username>/followers', methods=['GET'])
def profile_followers(username):
    """Get profile followers"""
    from flask import current_app
    
    users_collection = get_users_collection()
    profile = users_collection.find_one({"username": username})
    if not profile:
        return jsonify({"error": "Usuario no encontrado"}), 404

    requester = None
    try:
        auth = request.headers.get('Authorization', '')
        if auth.startswith('Bearer '):
            token = auth.split(' ', 1)[1]
            data = jwt.decode(token, current_app.config['SECRET_KEY'], algorithms=['HS256'])
            requester = users_collection.find_one({"_id": ObjectId(data.get('sub'))})
    except Exception:
        requester = None

    followers = profile.get('followers', []) or []
    out = []
    for fid in followers:
        fdoc = users_collection.find_one({"_id": fid}, {"username": 1, "is_private": 1})
        if not fdoc:
            continue
        if fdoc.get('is_private') and (requester is None or fid not in (profile.get('friends') or [])):
            out.append({"id": str(fid), "username": "Anónimo", "is_private": True})
        else:
            out.append({"id": str(fid), "username": fdoc.get('username'), "is_private": bool(fdoc.get('is_private'))})

    return jsonify(out), 200
