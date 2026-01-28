"""
Posts routes: CRUD, likes, comments, time capsule
"""
from flask import Blueprint, request, jsonify, g, render_template
from datetime import datetime, timezone, timedelta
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
IMAGE_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}

# Video upload config
UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'static', 'uploads')
ALLOWED_EXTENSIONS = {'mp4', 'webm', 'ogg', 'mov', 'mkv', 'avi', 'flv'}
MAX_VIDEO_SIZE = 200 * 1024 * 1024  # 200MB (se comprimirá en el cliente)

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def allowed_image_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in IMAGE_EXTENSIONS

def get_messages_collection():
    return get_users_collection().database.messages

def get_notifications_collection():
    return get_users_collection().database.notifications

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

    # Detect mentions (@username) in content and create notifications
    import re
    if content:
        mentions = re.findall(r'@(\w+)', content)
        if mentions:
            notif_col = get_notifications_collection()
            for username in set(mentions):  # Remove duplicates
                mentioned_user = users_collection.find_one({"username": username})
                if mentioned_user and mentioned_user['_id'] != user['_id']:
                    # Create mention notification
                    notif_col.insert_one({
                        "receiver_id": mentioned_user['_id'],
                        "sender_id": user['_id'],
                        "type": "mention",
                        "post_id": result.inserted_id,
                        "text": f"te etiquetó en una publicación",
                        "read": False,
                        "created_at": datetime.now(timezone.utc)
                    })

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
        
    # Exclude blocked users if authenticated
    if user:
        blocked_ids = user.get('blocked', [])
        if blocked_ids:
            query = {"$and": [query, {"user_id": {"$nin": blocked_ids}}]}
            
    saved_ids = set()
    if user:
        saved_ids = set(str(pid) for pid in (user.get('saved_posts', []) or []))

    cursor = posts_collection.find(query).sort("created_at", -1).limit(50)
    output = []
    for post in cursor:
        # Fetch extra info
        author_doc = users_collection.find_one({"username": post['author']}, {"avatar": 1})
        author_avatar = author_doc.get('avatar') if author_doc else None
        comments_count = get_comments_collection().count_documents({'post_id': post['_id']}) if get_comments_collection() is not None else 0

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
        
        saved = str(post['_id']) in saved_ids

        output.append({
            "id": str(post['_id']),
            "author": post['author'],
            "author_avatar": author_avatar,
            "desc": post.get('content', '' if not locked else ''),
            "video": post.get('video_url', '' if not locked else ''),
            "likes": post.get('likes', 0),
            "comments": comments_count,
            "tags": post.get('tags', []),
            "visibility": post.get('visibility', 'public'),
            "liked": liked,
            "locked": locked,
            "reveal_progress": reveal_progress,
            "revealed_indices": revealed_indices,
            "saved": saved
        })

    return jsonify(output), 200

@posts_bp.route('/posts/<post_id>', methods=['GET'])
def get_post_detail(post_id):
    """Get single post details"""
    users_collection = get_users_collection()
    posts_collection = get_posts_collection()
    
    try:
        oid = ObjectId(post_id)
    except:
        return jsonify({"error": "invalid_id"}), 400

    post = posts_collection.find_one({"_id": oid})
    if not post:
        return jsonify({"error": "not_found"}), 404

    # Auth context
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
    except:
        pass

    liked = False
    if user and 'liked_by' in post and user.get('_id') in post.get('liked_by', []):
        liked = True
    
    saved = user and str(post['_id']) in set(str(pid) for pid in (user.get('saved_posts', []) or []))
    
    # Get author avatar and comments count
    author_doc = users_collection.find_one({"username": post.get('author')}, {"avatar": 1})
    author_avatar = author_doc.get('avatar') if author_doc else None
    comments_count = get_comments_collection().count_documents({'post_id': post['_id']}) if get_comments_collection() is not None else 0
    
    # Time capsule logic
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
            revealed_indices = revealed
            pieces = post.get('pieces', 100)
            reveal_progress = int(len(revealed) / max(1, pieces) * 100)

    out = {
        "id": str(post['_id']),
        "author": post.get('author'),
        "author_avatar": author_avatar,
        "desc": post.get('content', '' if not locked else ''),
        "video": post.get('video_url', '' if not locked else ''),
        "likes": post.get('likes', 0),
        "comments": comments_count,
        "tags": post.get('tags', []),
        "visibility": post.get('visibility', 'public'),
        "liked": liked,
        "locked": locked,
        "reveal_progress": reveal_progress,
        "revealed_indices": revealed_indices,
        "saved": saved
    }
    
    return jsonify(out), 200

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
            
        # Notification
        if str(owner_id) != str(user_id):
            get_notifications_collection().insert_one({
                "type": "like",
                "sender_id": user_id,
                "receiver_id": owner_id,
                "post_id": oid,
                "created_at": datetime.now(timezone.utc),
                "read": False
            })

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
    
    # Notification
    if str(post['user_id']) != str(g.current_user.get('_id')):
        get_notifications_collection().insert_one({
            "type": "comment",
            "sender_id": g.current_user.get('_id'),
            "receiver_id": post['user_id'],
            "post_id": oid,
            "text": text[:50],
            "created_at": datetime.now(timezone.utc),
            "read": False
        })
        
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
    """Feed 'For You' with scoring + Collaborative Filtering"""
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

    # 1. Collaborative Filtering (CF) - User-Based
    cf_scores = {}
    cf_candidates = []
    
    saved_ids = set()
    if user:
        saved_ids = set(str(pid) for pid in (user.get('saved_posts', []) or []))
    
    if user:
        try:
            # Obtener likes recientes del usuario actual
            my_likes = list(posts_collection.find(
                {"liked_by": user['_id']},
                {"_id": 1}
            ).sort("created_at", -1).limit(50))
            
            my_liked_ids = [p['_id'] for p in my_likes]
            
            if my_liked_ids:
                pipeline = [
                    # 1. Encontrar posts que yo he likeado
                    {"$match": {"_id": {"$in": my_liked_ids}}},
                    # 2. Expandir usuarios que dieron like
                    {"$unwind": "$liked_by"},
                    # 3. Excluirme a mí mismo
                    {"$match": {"liked_by": {"$ne": user['_id']}}},
                    # 4. Encontrar usuarios similares (que dieron like a lo mismo)
                    {"$group": {"_id": "$liked_by", "similarity": {"$sum": 1}}},
                    {"$sort": {"similarity": -1}},
                    {"$limit": 10}, # Top 10 usuarios similares
                    
                    # 5. Buscar qué otros posts les gustaron a estos usuarios
                    {"$lookup": {
                        "from": "posts",
                        "localField": "_id",
                        "foreignField": "liked_by",
                        "as": "recs"
                    }},
                    {"$unwind": "$recs"},
                    
                    # 6. Excluir posts que ya he likeado y filtrar solo públicos por seguridad
                    {"$match": {
                        "recs._id": {"$nin": my_liked_ids},
                        "recs.visibility": "public"
                    }},
                    
                    # 7. Puntuar posts recomendados
                    {"$group": {
                        "_id": "$recs._id",
                        "score": {"$sum": "$similarity"}, # Score basado en similitud de usuarios
                        "doc": {"$first": "$recs"}
                    }},
                    {"$sort": {"score": -1}},
                    {"$limit": 20}
                ]
                
                agg_results = list(posts_collection.aggregate(pipeline))
                for res in agg_results:
                    pid = res['_id']
                    cf_scores[pid] = res['score']
                    cf_candidates.append(res['doc'])
        except Exception as e:
            print(f"CF Error: {e}")

    # 2. Standard Candidates (Recency + Following)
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

    # Exclude blocked users
    if user:
        blocked_ids = user.get('blocked', [])
        if blocked_ids:
            query = {"$and": [query, {"user_id": {"$nin": blocked_ids}}]}

    std_candidates = list(posts_collection.find(query).sort("created_at", -1).limit(200))

    # Merge candidates (deduplicate)
    seen_ids = set()
    final_candidates = []
    
    # Add CF candidates first
    for p in cf_candidates:
        if p['_id'] not in seen_ids:
            seen_ids.add(p['_id'])
            final_candidates.append(p)
            
    # Add standard candidates
    for p in std_candidates:
        if p['_id'] not in seen_ids:
            seen_ids.add(p['_id'])
            final_candidates.append(p)

    def score_post(p):
        s = 0
        
        # A. Collaborative Filtering Score (High weight)
        if p['_id'] in cf_scores:
            s += cf_scores[p['_id']] * 15  # Boost fuerte para recomendaciones personalizadas
            
        # B. Popularity
        s += (p.get('likes', 0) or 0) * 0.5

        # C. Content-Based (Tags)
        if user:
            tags_interest = user.get('tags_interest', {}) or {}
            for t in p.get('tags', []) or []:
                w = tags_interest.get(t, 1)
                try:
                    s += float(w) * 5
                except Exception:
                    s += 5
        
        # D. Recency
        dt = p.get('created_at')
        if dt:
            try:
                dt_aware = make_aware(dt)
                now_aware = datetime.now(timezone.utc)
                if dt_aware and hasattr(dt_aware, 'timestamp'):
                    age_hours = (now_aware - dt_aware).total_seconds() / 3600.0
                    if age_hours < 24:
                        s += max(0, (24 - age_hours) / 24.0) * 10
            except Exception:
                pass  # Ignorar errores de fecha
        return s

    scored = [(score_post(p), p) for p in final_candidates]
    scored.sort(key=lambda x: (x[0], x[1].get('created_at')), reverse=True)

    out = []
    limit = int(request.args.get('limit', 50))
    for score, post in scored[:limit]:
        author_doc = users_collection.find_one({"username": post['author']}, {"avatar": 1})
        author_avatar = author_doc.get('avatar') if author_doc else None
        comments_count = get_comments_collection().count_documents({'post_id': post['_id']}) if get_comments_collection() is not None else 0

        liked = False
        if user and 'liked_by' in post and user.get('_id') in post.get('liked_by', []):
            liked = True
        
        saved = post['_id'] in saved_ids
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
            "author_avatar": author_avatar,
            "desc": post.get('content', ''),
            "video": post.get('video_url', ''),
            "likes": post.get('likes', 0),
            "comments": comments_count,
            "tags": post.get('tags', []),
            "visibility": post.get('visibility', 'public'),
            "liked": liked,
            "score": score,
            "locked": locked,
            "reveal_progress": reveal_progress,
            "saved": saved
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
        
    saved_ids = set()
    if user:
        saved_ids = set(str(pid) for pid in (user.get('saved_posts', []) or []))

    cursor = posts_collection.find({
        "user_id": {"$in": friends_ids},
        "visibility": {"$in": ["public", "friends"]}
    }).sort('created_at', -1).limit(50)
    
    out = []
    for post in cursor:
        # Fetch extra info
        author_doc = get_users_collection().find_one({"username": post['author']}, {"avatar": 1})
        author_avatar = author_doc.get('avatar') if author_doc else None
        comments_count = get_comments_collection().count_documents({'post_id': post['_id']}) if get_comments_collection() is not None else 0
        liked = False
        if 'liked_by' in post and user.get('_id') in post.get('liked_by', []):
            liked = True
        
        saved = str(post['_id']) in saved_ids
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
            "author_avatar": author_avatar,
            "desc": post.get('content', ''),
            "video": post.get('video_url', ''),
            "likes": post.get('likes', 0),
            "comments": comments_count,
            "tags": post.get('tags', []),
            "visibility": post.get('visibility', 'public'),
            "liked": liked,
            "locked": locked,
            "reveal_progress": reveal_progress,
            "revealed_indices": revealed_indices,
            "saved": saved
        })

    return jsonify(out), 200

@posts_bp.route('/profile/<username>', methods=['GET'])
def get_profile(username):
    """Get user profile"""
    users_collection = get_users_collection()
    user = users_collection.find_one({"username": {"$regex": f"^{username}$", "$options": "i"}}, {"password": 0})

    if not user:
        return jsonify({"error": "Usuario no encontrado"}), 404
    
    # Determine requester for permissions/visibility
    requester_id = None
    try:
        from flask import current_app
        auth = request.headers.get('Authorization', '')
        if auth.startswith('Bearer '):
            token = auth.split(' ', 1)[1]
            data = jwt.decode(token, current_app.config['SECRET_KEY'], algorithms=['HS256'])
            requester_id = data.get('sub')
    except Exception:
        pass

    # Check blocking status
    if requester_id:
        requester = users_collection.find_one({"_id": ObjectId(requester_id)})
        if requester:
            if user['_id'] in requester.get('blocked', []) or requester['_id'] in user.get('blocked', []):
                return jsonify({"error": "Usuario no encontrado"}), 404
                
    # Check Close Friend status
    is_close_friend = False
    if requester_id:
        # Check if requester is in user's close_friends list
        # Note: close_friends are stored in the user document who owns the list
        is_close_friend = ObjectId(requester_id) in user.get('close_friends', [])

    # Obtener historias activas
    posts_collection = get_posts_collection()
    now = datetime.now(timezone.utc)
    stories_cursor = posts_collection.find({
        "user_id": user['_id'],
        "type": "story",
        "expires_at": {"$gt": now}
    }).sort("created_at", 1)
    
    user_data = serialize_doc(user)
    user_data['is_close_friend'] = is_close_friend
    
    # Obtener historias destacadas
    highlights_docs = list(posts_collection.find({
        "user_id": user['_id'],
        "type": "story",
        "highlighted": True
    }))
    
    # Ordenamiento personalizado
    order = user.get('highlights_order', [])
    h_map = {str(h['_id']): h for h in highlights_docs}
    
    ordered_docs = []
    # 1. Agregar los que están en el orden guardado
    for hid in order:
        if hid in h_map:
            ordered_docs.append(h_map.pop(hid))
    # 2. Agregar el resto ordenados por fecha
    remaining = sorted(h_map.values(), key=lambda x: x.get('created_at', datetime.min))
    ordered_docs.extend(remaining)

    highlights = []
    for h in ordered_docs:
        if 'created_at' in h:
            h['created_at'] = make_aware(h['created_at'])
        h_doc = serialize_doc(h)
        h_doc['id'] = str(h['_id'])
        highlights.append(h_doc)
    user_data['highlights'] = highlights
    
    stories = []
    for s in stories_cursor:
        # Filter Close Friends stories
        if s.get('visibility') == 'close_friends':
            if not (requester_id and (str(requester_id) == str(user['_id']) or is_close_friend)):
                continue

        if 'created_at' in s:
            s['created_at'] = make_aware(s['created_at'])
        s_doc = serialize_doc(s)
        # Only show viewers info if owner
        if requester_id and str(user['_id']) == requester_id:
            s_doc['views_count'] = len(s.get('viewers', []))
        else:
            # Remove viewers list for others
            s_doc.pop('viewers', None)
        s_doc['id'] = str(s['_id'])
        stories.append(s_doc)
        
    user_data['stories'] = stories

    return jsonify(user_data), 200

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

    # Check blocking
    if requester:
        if profile['_id'] in requester.get('blocked', []) or requester['_id'] in profile.get('blocked', []):
            return jsonify({"error": "Usuario no encontrado"}), 404

    # Base query filter to exclude stories
    base_filter = {"type": {"$ne": "story"}}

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

    # Merge base_filter
    query.update(base_filter)
    
    saved_ids = set()
    if requester:
        saved_ids = set(str(pid) for pid in (requester.get('saved_posts', []) or []))

    cursor = posts_collection.find(query).sort('created_at', -1).limit(50)
    out = []
    now = datetime.now(timezone.utc)
    for post in cursor:
        comments_count = get_comments_collection().count_documents({'post_id': post['_id']}) if get_comments_collection() is not None else 0
        
        liked = False
        if requester and 'liked_by' in post and requester.get('_id') in post.get('liked_by', []):
            liked = True
        saved = str(post['_id']) in saved_ids
        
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
            "author": post.get('username', username),
            "video": post.get('video_url', ''),
            "desc": post.get('content', ''),
            "likes": post.get('likes', 0),
            "comments": comments_count,
            "liked": liked,
            "tags": post.get('tags', []),
            "locked": locked,
            "reveal_progress": reveal_progress,
            "revealed_indices": revealed_indices,
            "saved": saved
        })

    return jsonify(out), 200

@posts_bp.route('/profile/<username>/followers', methods=['GET'])
def profile_followers(username):
    """Get profile followers"""
    from flask import current_app
    
    users_collection = get_users_collection()
    profile = users_collection.find_one({"username": {"$regex": f"^{username}$", "$options": "i"}})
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

@posts_bp.route('/profile/update', methods=['PUT'])
@require_auth
def update_profile():
    users_collection = get_users_collection()
    data = request.get_json() or {}
    
    update_fields = {}
    
    # Validar y actualizar username si se proporciona
    if 'username' in data:
        new_username = data['username'].strip()
        if new_username != g.current_user.get('username'):
            # Validar que no esté vacío
            if not new_username or len(new_username) == 0:
                return jsonify({'error': 'El nombre de usuario no puede estar vacío'}), 400
            # Validar formato
            if len(new_username) < 3:
                return jsonify({'error': 'El nombre de usuario debe tener al menos 3 caracteres'}), 400
            if not new_username.replace('_', '').isalnum():
                return jsonify({'error': 'El nombre de usuario solo puede contener letras, números y guiones bajos'}), 400
            
            # Verificar si ya existe
            existing = users_collection.find_one({'username': new_username})
            if existing and str(existing['_id']) != str(g.current_user['_id']):
                return jsonify({'error': 'Este nombre de usuario ya está en uso'}), 409
            
            update_fields['username'] = new_username
    
    if 'bio' in data: update_fields['bio'] = data['bio']
    if 'website' in data: update_fields['website'] = data['website']
    if 'location' in data: update_fields['location'] = data['location']
    
    if not update_fields:
        return jsonify({'message': 'No changes'}), 200
        
    users_collection.update_one({'_id': g.current_user['_id']}, {'$set': update_fields})
    return jsonify({'message': 'Profile updated'}), 200

@posts_bp.route('/profile/avatar', methods=['POST'])
@require_auth
def upload_avatar():
    users_collection = get_users_collection()
    if 'avatar' not in request.files:
        return jsonify({'error': 'No file part'}), 400
    file = request.files['avatar']
    if file.filename == '':
        return jsonify({'error': 'No selected file'}), 400
    
    if file and allowed_image_file(file.filename):
        filename = secure_filename(f"avatar_{g.current_user['_id']}_{int(datetime.now().timestamp())}.{file.filename.rsplit('.', 1)[1].lower()}")
        os.makedirs(UPLOAD_FOLDER, exist_ok=True)
        filepath = os.path.join(UPLOAD_FOLDER, filename)
        file.save(filepath)
        
        url = f"/static/uploads/{filename}"
        users_collection.update_one({'_id': g.current_user['_id']}, {'$set': {'avatar': url}})
        return jsonify({'message': 'Avatar updated', 'url': url}), 200
    return jsonify({'error': 'Invalid file type'}), 400

@posts_bp.route('/profile/cover', methods=['POST'])
@require_auth
def upload_cover():
    users_collection = get_users_collection()
    if 'cover' not in request.files:
        return jsonify({'error': 'No file part'}), 400
    file = request.files['cover']
    if file.filename == '':
        return jsonify({'error': 'No selected file'}), 400
    
    if file and allowed_image_file(file.filename):
        filename = secure_filename(f"cover_{g.current_user['_id']}_{int(datetime.now().timestamp())}.{file.filename.rsplit('.', 1)[1].lower()}")
        os.makedirs(UPLOAD_FOLDER, exist_ok=True)
        filepath = os.path.join(UPLOAD_FOLDER, filename)
        file.save(filepath)
        
        url = f"/static/uploads/{filename}"
        users_collection.update_one({'_id': g.current_user['_id']}, {'$set': {'cover_photo': url}})
        return jsonify({'message': 'Cover updated', 'url': url}), 200
    return jsonify({'error': 'Invalid file type'}), 400

@posts_bp.route('/profile/<username>/following', methods=['GET'])
def profile_following(username):
    users_collection = get_users_collection()
    profile = users_collection.find_one({"username": {"$regex": f"^{username}$", "$options": "i"}})
    if not profile:
        return jsonify({"error": "Usuario no encontrado"}), 404

    following = profile.get('following', []) or []
    out = []
    for fid in following:
        fdoc = users_collection.find_one({"_id": fid}, {"username": 1, "avatar": 1})
        if fdoc:
            out.append({
                "id": str(fid), 
                "username": fdoc.get('username'),
                "avatar": fdoc.get('avatar')
            })

    return jsonify(out), 200

@posts_bp.route('/stories', methods=['POST'])
@require_auth
def create_story():
    # Usamos posts collection con type='story'
    posts_collection = get_posts_collection()
    
    if 'file' not in request.files:
        return jsonify({'error': 'No file'}), 400
    file = request.files['file']
    text = request.form.get('text', '')
    visibility = request.form.get('visibility', 'public')
    
    if file and (allowed_file(file.filename) or allowed_image_file(file.filename)):
        filename = secure_filename(f"story_{g.current_user['_id']}_{int(datetime.now().timestamp())}.{file.filename.rsplit('.', 1)[1].lower()}")
        os.makedirs(UPLOAD_FOLDER, exist_ok=True)
        filepath = os.path.join(UPLOAD_FOLDER, filename)
        file.save(filepath)
        
        url = f"/static/uploads/{filename}"
        
        new_story = {
            "user_id": g.current_user['_id'],
            "author": g.current_user['username'],
            "media_url": url,
            "text": text,
            "visibility": visibility,
            "type": "story",
            "created_at": datetime.now(timezone.utc),
            "expires_at": datetime.now(timezone.utc) + timedelta(hours=24),
            "viewers": []
        }
        
        posts_collection.insert_one(new_story)
        return jsonify({'message': 'Story created'}), 201
        
    return jsonify({'error': 'Invalid file'}), 400

@posts_bp.route('/chat/<target_id>', methods=['GET'])
@require_auth
def get_messages(target_id):
    msgs_col = get_messages_collection()
    user_id = g.current_user['_id']
    try:
        tid = ObjectId(target_id)
    except:
        return jsonify([]), 400
        
    # Obtener últimos 50 mensajes entre los dos usuarios
    cursor = msgs_col.find({
        "$or": [
            {"sender": user_id, "receiver": tid},
            {"sender": tid, "receiver": user_id}
        ]
    }).sort("created_at", 1).limit(50)
    
    out = []
    for m in cursor:
        out.append({
            "id": str(m['_id']),
            "sender": str(m['sender']),
            "text": m.get('text', ''),
            "created_at": m.get('created_at').isoformat()
        })
    return jsonify(out), 200

@posts_bp.route('/chat/<target_id>', methods=['POST'])
@require_auth
def send_chat_message(target_id):
    users_col = get_users_collection()
    msgs_col = get_messages_collection()
    user = g.current_user
    
    try:
        tid = ObjectId(target_id)
    except:
        return jsonify({"error": "Invalid ID"}), 400
        
    target = users_col.find_one({"_id": tid})
    if not target:
        return jsonify({"error": "User not found"}), 404
        
    # Verificar seguimiento mutuo
    if tid not in user.get('following', []) or user['_id'] not in target.get('following', []):
        return jsonify({"error": "Deben seguirse mutuamente para chatear"}), 403
        
    data = request.get_json()
    text = data.get('text', '').strip()
    if not text:
        return jsonify({"error": "Mensaje vacío"}), 400
        
    msg = {
        "sender": user['_id'],
        "receiver": tid,
        "text": text,
        "created_at": datetime.now(timezone.utc),
        "read": False
    }
    
    msgs_col.insert_one(msg)
    return jsonify({"message": "Sent", "created_at": msg['created_at'].isoformat()}), 201

@posts_bp.route('/stories/<story_id>/view', methods=['POST'])
@require_auth
def view_story(story_id):
    posts_collection = get_posts_collection()
    try:
        oid = ObjectId(story_id)
    except:
        return jsonify({'error': 'invalid id'}), 400
    
    # Add user to viewers if not exists
    posts_collection.update_one(
        {'_id': oid, 'type': 'story'},
        {'$addToSet': {'viewers': g.current_user['_id']}}
    )
    return jsonify({'message': 'viewed'}), 200

@posts_bp.route('/stories/<story_id>', methods=['DELETE'])
@require_auth
def delete_story(story_id):
    """Delete a story (even before 24h)"""
    posts_collection = get_posts_collection()
    try:
        oid = ObjectId(story_id)
    except:
        return jsonify({'error': 'invalid id'}), 400
    
    story = posts_collection.find_one({'_id': oid, 'type': 'story'})
    if not story:
        return jsonify({'error': 'story not found'}), 404
        
    if story['user_id'] != g.current_user['_id']:
        return jsonify({'error': 'forbidden'}), 403
    
    # Delete the story file if exists
    media_path = story.get('media_path')
    if media_path:
        full_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'static', media_path.lstrip('/static/'))
        if os.path.exists(full_path):
            try:
                os.remove(full_path)
                print(f"✅ Deleted story file: {full_path}")
            except Exception as e:
                print(f"⚠️ Could not delete story file: {e}")
        
    posts_collection.delete_one({'_id': oid})
    return jsonify({'message': 'story deleted'}), 200

@posts_bp.route('/stories/<story_id>/highlight', methods=['POST'])
@require_auth
def toggle_story_highlight(story_id):
    posts_collection = get_posts_collection()
    try:
        oid = ObjectId(story_id)
    except:
        return jsonify({'error': 'invalid id'}), 400
    
    story = posts_collection.find_one({'_id': oid, 'type': 'story'})
    if not story:
        return jsonify({'error': 'story not found'}), 404
        
    if story['user_id'] != g.current_user['_id']:
        return jsonify({'error': 'forbidden'}), 403
        
    new_val = not story.get('highlighted', False)
    posts_collection.update_one({'_id': oid}, {'$set': {'highlighted': new_val}})
    
    return jsonify({'message': 'updated', 'highlighted': new_val}), 200

@posts_bp.route('/stories/<story_id>/highlight/title', methods=['PUT'])
@require_auth
def update_story_highlight_title(story_id):
    posts_collection = get_posts_collection()
    try:
        oid = ObjectId(story_id)
    except:
        return jsonify({'error': 'invalid id'}), 400
    
    story = posts_collection.find_one({'_id': oid, 'type': 'story'})
    if not story:
        return jsonify({'error': 'story not found'}), 404
        
    if story['user_id'] != g.current_user['_id']:
        return jsonify({'error': 'forbidden'}), 403
        
    data = request.get_json() or {}
    title = data.get('title', 'Destacada')
    
    posts_collection.update_one({'_id': oid}, {'$set': {'highlight_title': title}})
    
    return jsonify({'message': 'updated', 'title': title}), 200

@posts_bp.route('/profile/highlights/reorder', methods=['POST'])
@require_auth
def reorder_highlights():
    users_collection = get_users_collection()
    data = request.get_json() or {}
    new_order = data.get('order', [])
    
    if not isinstance(new_order, list):
        return jsonify({'error': 'Invalid data'}), 400
        
    users_collection.update_one({'_id': g.current_user['_id']}, {'$set': {'highlights_order': [str(x) for x in new_order]}})
    
    return jsonify({'message': 'Order updated'}), 200

@posts_bp.route('/profile/highlights/<story_id>', methods=['DELETE'])
@require_auth
def delete_highlight(story_id):
    """Delete a highlight (remove highlighted flag but keep story)"""
    posts_collection = get_posts_collection()
    
    try:
        oid = ObjectId(story_id)
    except:
        return jsonify({'error': 'Invalid ID'}), 400
    
    story = posts_collection.find_one({'_id': oid, 'type': 'story', 'user_id': g.current_user['_id']})
    
    if not story:
        return jsonify({'error': 'Story not found'}), 404
    
    # Remove highlight
    posts_collection.update_one(
        {'_id': oid},
        {
            '$set': {'highlighted': False},
            '$unset': {'highlight_title': '', 'is_highlighted': ''}
        }
    )
    
    return jsonify({'message': 'Highlight removed'}), 200

@posts_bp.route('/profile/highlights/<story_id>/title', methods=['PUT'])
@require_auth
def update_highlight_title(story_id):
    """Update highlight title/label"""
    posts_collection = get_posts_collection()
    data = request.get_json() or {}
    title = data.get('title', '').strip()
    
    if not title or len(title) > 50:
        return jsonify({'error': 'Title must be 1-50 characters'}), 400
    
    try:
        oid = ObjectId(story_id)
    except:
        return jsonify({'error': 'Invalid ID'}), 400
    
    story = posts_collection.find_one({'_id': oid, 'type': 'story', 'user_id': g.current_user['_id']})
    
    if not story:
        return jsonify({'error': 'Story not found'}), 404
    
    posts_collection.update_one(
        {'_id': oid},
        {'$set': {'highlight_title': title}}
    )
    
    return jsonify({'message': 'Title updated', 'title': title}), 200

@posts_bp.route('/report', methods=['POST'])
@require_auth
def report_content():
    users_collection = get_users_collection()
    reports_collection = users_collection.database.reports
    
    data = request.get_json()
    target_type = data.get('target_type') # 'post' or 'user'
    target_id = data.get('target_id')
    reason = data.get('reason')
    
    if target_type not in ['post', 'user']:
        return jsonify({'error': 'Invalid target type'}), 400
        
    report = {
        'reporter_id': g.current_user['_id'],
        'target_type': target_type,
        'target_id': target_id,
        'reason': reason,
        'created_at': datetime.now(timezone.utc),
        'status': 'pending'
    }
    
    reports_collection.insert_one(report)
    return jsonify({'message': 'Report submitted'}), 201

@posts_bp.route('/block', methods=['POST'])
@require_auth
def block_user():
    users_collection = get_users_collection()
    data = request.get_json()
    target_id = data.get('target_id')
    
    try:
        tid = ObjectId(target_id)
    except:
        return jsonify({'error': 'Invalid ID'}), 400
        
    if tid == g.current_user['_id']:
        return jsonify({'error': 'Cannot block self'}), 400
        
    # Add to blocked list
    users_collection.update_one(
        {'_id': g.current_user['_id']},
        {'$addToSet': {'blocked': tid}}
    )
    
    # Sever relationships
    users_collection.update_one(
        {'_id': g.current_user['_id']},
        {'$pull': {'following': tid, 'followers': tid, 'friends': tid, 'friend_requests': tid}}
    )
    users_collection.update_one(
        {'_id': tid},
        {'$pull': {'following': g.current_user['_id'], 'followers': g.current_user['_id'], 'friends': g.current_user['_id'], 'friend_requests': g.current_user['_id']}}
    )
    
    return jsonify({'message': 'User blocked'}), 200

@posts_bp.route('/block', methods=['DELETE'])
@require_auth
def unblock_user():
    users_collection = get_users_collection()
    data = request.get_json()
    target_id = data.get('target_id')
    
    try:
        tid = ObjectId(target_id)
    except:
        return jsonify({'error': 'Invalid ID'}), 400
        
    users_collection.update_one(
        {'_id': g.current_user['_id']},
        {'$pull': {'blocked': tid}}
    )
    return jsonify({'message': 'User unblocked'}), 200

@posts_bp.route('/close_friends/<target_id>', methods=['POST'])
@require_auth
def toggle_close_friend(target_id):
    users_collection = get_users_collection()
    try:
        tid = ObjectId(target_id)
    except:
        return jsonify({'error': 'Invalid ID'}), 400
        
    user = g.current_user
    if tid in user.get('close_friends', []):
        users_collection.update_one(
            {'_id': user['_id']},
            {'$pull': {'close_friends': tid}}
        )
        return jsonify({'message': 'Removed from close friends', 'is_close_friend': False}), 200
    else:
        users_collection.update_one(
            {'_id': user['_id']},
            {'$addToSet': {'close_friends': tid}}
        )
        return jsonify({'message': 'Added to close friends', 'is_close_friend': True}), 200

# --- ADMIN PANEL ---

@posts_bp.route('/admin-panel')
def admin_panel_view():
    return render_template('admin.html')

@posts_bp.route('/api/admin/reports', methods=['GET'])
@require_auth
def get_admin_reports():
    if g.current_user.get('role') != 'admin':
        return jsonify({'error': 'Unauthorized'}), 403
    
    users_collection = get_users_collection()
    reports_collection = users_collection.database.reports
    
    # Pending reports first
    cursor = reports_collection.find({'status': 'pending'}).sort('created_at', -1)
    reports = []
    for r in cursor:
        reports.append({
            'id': str(r['_id']),
            'reporter': str(r.get('reporter_id')),
            'target_type': r.get('target_type'),
            'target_id': str(r.get('target_id')),
            'reason': r.get('reason'),
            'created_at': r.get('created_at').isoformat() if r.get('created_at') else '',
            'status': r.get('status')
        })
    return jsonify(reports), 200

@posts_bp.route('/api/admin/reports/<report_id>/action', methods=['POST'])
@require_auth
def admin_report_action(report_id):
    if g.current_user.get('role') != 'admin':
        return jsonify({'error': 'Unauthorized'}), 403
        
    users_collection = get_users_collection()
    reports_collection = users_collection.database.reports
    posts_collection = get_posts_collection()
    
    try:
        rid = ObjectId(report_id)
    except:
        return jsonify({'error': 'Invalid ID'}), 400
        
    data = request.get_json()
    action = data.get('action')
    
    if action == 'dismiss':
        reports_collection.update_one({'_id': rid}, {'$set': {'status': 'dismissed'}})
        return jsonify({'message': 'Report dismissed'}), 200
        
    if action == 'delete_content':
        report = reports_collection.find_one({'_id': rid})
        if report and report.get('target_type') == 'post':
            try:
                pid = ObjectId(report.get('target_id'))
                posts_collection.delete_one({'_id': pid})
                reports_collection.update_one({'_id': rid}, {'$set': {'status': 'resolved', 'resolution': 'deleted'}})
                return jsonify({'message': 'Content deleted'}), 200
            except:
                return jsonify({'error': 'Failed to delete'}), 500
    
    if action == 'ban_user':
        report = reports_collection.find_one({'_id': rid})
        if report:
            target_id = report.get('target_id')
            # If target is post, find author
            if report.get('target_type') == 'post':
                try:
                    pid = ObjectId(target_id)
                    post = posts_collection.find_one({'_id': pid})
                    if post:
                        target_id = post.get('user_id')
                except:
                    pass
            
            try:
                uid = ObjectId(target_id)
                users_collection.update_one({'_id': uid}, {'$set': {'role': 'banned'}})
                reports_collection.update_one({'_id': rid}, {'$set': {'status': 'resolved', 'resolution': 'banned'}})
                return jsonify({'message': 'User banned'}), 200
            except:
                pass

    return jsonify({'error': 'Invalid action'}), 400

@posts_bp.route('/posts/<post_id>/save', methods=['POST'])
@require_auth
def save_post(post_id):
    users_collection = get_users_collection()
    try:
        oid = ObjectId(post_id)
    except:
        return jsonify({'error': 'invalid id'}), 400
    
    users_collection.update_one(
        {'_id': g.current_user['_id']},
        {'$addToSet': {'saved_posts': oid}}
    )
    return jsonify({'message': 'saved'}), 200

@posts_bp.route('/posts/<post_id>/save', methods=['DELETE'])
@require_auth
def unsave_post(post_id):
    users_collection = get_users_collection()
    try:
        oid = ObjectId(post_id)
    except:
        return jsonify({'error': 'invalid id'}), 400
    
    users_collection.update_one(
        {'_id': g.current_user['_id']},
        {'$pull': {'saved_posts': oid}}
    )
    return jsonify({'message': 'unsaved'}), 200

@posts_bp.route('/posts/<post_id>/report', methods=['POST'])
@require_auth
def report_post(post_id):
    """Report a post for inappropriate content"""
    users_collection = get_users_collection()
    posts_collection = get_posts_collection()
    reports_collection = users_collection.database.reports
    
    try:
        oid = ObjectId(post_id)
    except:
        return jsonify({'error': 'invalid id'}), 400
    
    # Verify post exists
    post = posts_collection.find_one({'_id': oid})
    if not post:
        return jsonify({'error': 'post not found'}), 404
    
    # Get report data
    data = request.get_json() or {}
    reason = data.get('reason', 'No reason provided')
    details = data.get('details', '')
    
    # Check if user already reported this post
    existing_report = reports_collection.find_one({
        'reporter_id': g.current_user['_id'],
        'target_type': 'post',
        'target_id': str(post_id)
    })
    
    if existing_report:
        return jsonify({'message': 'Ya reportaste este post anteriormente'}), 200
    
    # Create report
    report = {
        'reporter_id': g.current_user['_id'],
        'reporter_username': g.current_user.get('username', 'unknown'),
        'target_type': 'post',
        'target_id': str(post_id),
        'post_author': post.get('author', 'unknown'),
        'reason': reason,
        'details': details,
        'created_at': datetime.now(timezone.utc),
        'status': 'pending'
    }
    
    reports_collection.insert_one(report)
    
    return jsonify({'message': 'Reporte enviado exitosamente'}), 201

@posts_bp.route('/search', methods=['GET'])
def search_content():
    query = request.args.get('q', '').strip()
    if not query:
        return jsonify({'users': [], 'posts': []}), 200
    
    users_col = get_users_collection()
    posts_col = get_posts_collection()
    
    # Search Users
    users_cursor = users_col.find({
        "username": {"$regex": query, "$options": "i"}
    }, {"username": 1, "avatar": 1}).limit(10)
    
    users = []
    for u in users_cursor:
        users.append({
            "username": u['username'],
            "avatar": u.get('avatar')
        })
        
    # Search Posts (Tags or Content)
    posts_cursor = posts_col.find({
        "$or": [
            {"tags": {"$in": [query.lower().replace('#', '')]}},
            {"content": {"$regex": query, "$options": "i"}}
        ],
        "visibility": "public"
    }).sort("likes", -1).limit(15)
    
    posts = []
    for p in posts_cursor:
        posts.append({
            "id": str(p['_id']),
            "video": p.get('video_url'),
            "likes": p.get('likes', 0)
        })
        
    return jsonify({'users': users, 'posts': posts}), 200

@posts_bp.route('/users/suggestions', methods=['GET'])
@require_auth
def user_suggestions():
    users_col = get_users_collection()
    user = g.current_user
    
    friends = set(user.get('friends', []) or [])
    following = set(user.get('following', []) or [])
    
    # Encontrar amigos de amigos
    # Limitamos a una muestra de amigos para rendimiento
    sample_friends = list(friends)[:20]
    
    candidates = {}
    
    for friend_id in sample_friends:
        friend = users_col.find_one({"_id": friend_id}, {"friends": 1})
        if friend:
            for fof_id in friend.get('friends', []):
                # Excluir al usuario mismo, amigos actuales y gente que ya sigue
                if fof_id != user['_id'] and fof_id not in friends and fof_id not in following:
                    candidates[fof_id] = candidates.get(fof_id, 0) + 1
    
    # Ordenar por cantidad de amigos en común
    sorted_candidates = sorted(candidates.items(), key=lambda x: x[1], reverse=True)[:10]
    
    suggestions = []
    for uid, count in sorted_candidates:
        u = users_col.find_one({"_id": uid}, {"username": 1, "avatar": 1})
        if u:
            suggestions.append({
                "username": u['username'],
                "avatar": u.get('avatar'),
                "mutual_friends": count
            })
            
    return jsonify(suggestions), 200

@posts_bp.route('/notifications', methods=['GET'])
@require_auth
def get_notifications():
    notif_col = get_notifications_collection()
    users_col = get_users_collection()
    
    cursor = notif_col.find({"receiver_id": g.current_user['_id']}).sort("created_at", -1).limit(20)
    out = []
    for n in cursor:
        sender = users_col.find_one({"_id": n['sender_id']}, {"username": 1, "avatar": 1})
        out.append({
            "id": str(n['_id']),
            "type": n['type'],
            "sender": sender.get('username') if sender else "Alguien",
            "sender_avatar": sender.get('avatar') if sender else None,
            "post_id": str(n['post_id']),
            "text": n.get('text'),
            "read": n.get('read', False),
            "created_at": n['created_at'].isoformat()
        })
    return jsonify(out), 200

@posts_bp.route('/notifications/read', methods=['POST'])
@require_auth
def mark_notifications_read():
    notif_col = get_notifications_collection()
    notif_col.update_many(
        {"receiver_id": g.current_user['_id'], "read": False},
        {"$set": {"read": True}}
    )
    return jsonify({"message": "marked"}), 200

@posts_bp.route('/profile/<username>/saved', methods=['GET'])
@require_auth
def get_saved_posts_endpoint(username):
    if g.current_user['username'] != username:
        return jsonify({"error": "forbidden"}), 403
        
    users_col = get_users_collection()
    posts_col = get_posts_collection()
    
    user = users_col.find_one({"username": username})
    saved_ids = user.get('saved_posts', [])
    
    if not saved_ids:
        return jsonify([]), 200
        
    # Fetch posts
    cursor = posts_col.find({"_id": {"$in": saved_ids}}).sort("created_at", -1)
    
    out = []
    now = datetime.now(timezone.utc)
    requester = g.current_user
    
    for post in cursor:
        comments_count = get_comments_collection().count_documents({'post_id': post['_id']}) if get_comments_collection() is not None else 0
        
        liked = False
        if 'liked_by' in post and requester['_id'] in post.get('liked_by', []):
            liked = True
        
        saved = True
        
        locked = False
        reveal_progress = 0
        revealed_indices = []
        unlock_at = make_aware(post.get('unlock_at'))
        if unlock_at and unlock_at > now:
            locked = True
            rev_map = post.get('tap_reveals', {}) or {}
            user_key = str(requester['_id'])
            revealed = get_user_revealed_pixels(rev_map, user_key)
            revealed_indices = revealed
            pieces = post.get('pieces', 100)
            reveal_progress = int(len(revealed) / max(1, pieces) * 100)
            
        out.append({
            "id": str(post['_id']),
            "video": post.get('video_url', ''),
            "desc": post.get('content', ''),
            "likes": post.get('likes', 0),
            "comments": comments_count,
            "liked": liked,
            "tags": post.get('tags', []),
            "locked": locked,
            "reveal_progress": reveal_progress,
            "revealed_indices": revealed_indices,
            "saved": saved,
            "author": post.get('author')
        })
        
    return jsonify(out), 200


@posts_bp.route('/profile/<username>/tagged', methods=['GET'])
@require_auth
def get_tagged_posts(username):
    """Get posts where the user is tagged/mentioned"""
    users_col = get_users_collection()
    posts_col = get_posts_collection()
    
    # Find the target user
    target_user = users_col.find_one({"username": username})
    if not target_user:
        return jsonify({"error": "User not found"}), 404
    
    # Find posts that mention this user in content or tagged_users field
    # We'll search for @username in the content
    cursor = posts_col.find({
        "$or": [
            {"content": {"$regex": f"@{username}", "$options": "i"}},
            {"tagged_users": username}
        ]
    }).sort("created_at", -1)
    
    out = []
    now = datetime.now(timezone.utc)
    requester = g.current_user
    
    for post in cursor:
        # Check visibility
        if post.get('visibility') == 'private' and post['user_id'] != requester['_id']:
            continue
        if post.get('visibility') == 'friends':
            # Check if requester is friend with post author
            author_user = users_col.find_one({"_id": post['user_id']})
            if not author_user:
                continue
            if requester['_id'] not in author_user.get('friends', []) and post['user_id'] != requester['_id']:
                continue
        
        comments_count = get_comments_collection().count_documents({'post_id': post['_id']}) if get_comments_collection() is not None else 0
        
        liked = False
        if 'liked_by' in post and requester['_id'] in post.get('liked_by', []):
            liked = True
        
        saved = requester['_id'] in post.get('saved_by', [])
        
        locked = False
        reveal_progress = 0
        revealed_indices = []
        unlock_at = make_aware(post.get('unlock_at'))
        if unlock_at and unlock_at > now:
            locked = True
            rev_map = post.get('tap_reveals', {}) or {}
            user_key = str(requester['_id'])
            revealed = get_user_revealed_pixels(rev_map, user_key)
            revealed_indices = revealed
            pieces = post.get('pieces', 100)
            reveal_progress = int(len(revealed) / max(1, pieces) * 100)
            
        out.append({
            "id": str(post['_id']),
            "video": post.get('video_url', ''),
            "desc": post.get('content', ''),
            "likes": post.get('likes', 0),
            "comments": comments_count,
            "liked": liked,
            "tags": post.get('tags', []),
            "locked": locked,
            "reveal_progress": reveal_progress,
            "revealed_indices": revealed_indices,
            "saved": saved,
            "author": post.get('author'),
            "author_avatar": None  # TODO: fetch author avatar
        })
        
    return jsonify(out), 200
