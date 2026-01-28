"""
Authentication routes: register and login
"""
from flask import Blueprint, request, jsonify
from flask_bcrypt import Bcrypt
from datetime import datetime, timezone, timedelta
import jwt
import os
from pydantic import ValidationError

from database import get_users_collection, get_posts_collection, get_comments_collection, get_messages_collection
from utils.validation import RegisterModel

auth_bp = Blueprint('auth', __name__)
bcrypt = Bcrypt()

# Configs
STREAK_DAILY_REP = int(os.getenv('STREAK_DAILY_REP', '3'))
CHEST_EVERY_DAYS = int(os.getenv('CHEST_EVERY_DAYS', '7'))

@auth_bp.route('/register', methods=['POST'])
def register():
    """Register a new user"""
    data = request.get_json() or {}
    users_collection = get_users_collection()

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

    new_user = {
        "username": username,
        "email": email,
        "password": hashed_password,
        "role": "user",
        "created_at": datetime.now(timezone.utc),
        "is_private": False,
        "followers": [],
        "following": [],
        "friends": [],
        "friend_requests": [],
        "reputation": 100,
        "streak": {"days": 0, "last_active": None, "frozen": False},
        "inventory": {"chests": 0, "skins": ["default"]},
        "tags_interest": {}
    }

    users_collection.insert_one(new_user)
    return jsonify({"message": "Cuenta creada", "username": username}), 201

@auth_bp.route('/login', methods=['POST'])
def login():
    """Login user and return JWT token"""
    from flask import current_app
    
    data = request.get_json()
    email = data.get('email')
    password = data.get('password')
    
    users_collection = get_users_collection()
    user = users_collection.find_one({"email": email})

    if not user or not bcrypt.check_password_hash(user['password'], password):
        return jsonify({"error": "Credenciales inválidas"}), 401

    # Gamification: streak handling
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

    if delta_days is None:
        days = 1
        rep_gain += STREAK_DAILY_REP
    elif delta_days == 0:
        pass
    elif delta_days == 1 or (delta_days > 1 and frozen):
        days = days + 1
        rep_gain += STREAK_DAILY_REP
        frozen = False
    else:
        days = 1

    if days and days % CHEST_EVERY_DAYS == 0:
        chest_gain = 1

    update_ops = {}
    set_ops = {"streak.last_active": now, "streak.days": days, "streak.frozen": frozen}
    inc_ops = {}
    if rep_gain > 0:
        inc_ops['reputation'] = rep_gain
    if chest_gain > 0:
        inc_ops['inventory.chests'] = chest_gain
        inc_ops['inventory.lifesavers'] = 1

    ops = {}
    if set_ops:
        ops['$set'] = set_ops
    if inc_ops:
        ops['$inc'] = inc_ops
    if ops:
        users_collection.update_one({"_id": user['_id']}, ops)

    # Generate JWT
    secret = current_app.config['SECRET_KEY']
    payload = {
        'sub': str(user['_id']),
        'email': user['email'],
        'exp': datetime.now(timezone.utc) + timedelta(hours=2)
    }
    token = jwt.encode(payload, secret, algorithm='HS256')

    def fire_color(day_count: int):
        if day_count >= 10:
            return 'violet'
        if day_count >= 4:
            return 'blue'
        return 'orange'

    user = users_collection.find_one({"_id": user['_id']}, {'password': 0})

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


@auth_bp.route('/change-password', methods=['POST'])
def change_password():
    """Change user password"""
    from utils.auth import require_auth
    from flask import g
    from database import get_users_collection
    
    auth_result = require_auth()
    if auth_result:
        return auth_result
    
    data = request.get_json() or {}
    current_password = data.get('current_password')
    new_password = data.get('new_password')
    
    if not current_password or not new_password:
        return jsonify({'error': 'Faltan datos requeridos'}), 400
    
    if len(new_password) < 6:
        return jsonify({'error': 'La contraseña debe tener al menos 6 caracteres'}), 400
    
    users_collection = get_users_collection()
    user = users_collection.find_one({'_id': g.current_user['_id']})
    
    if not user:
        return jsonify({'error': 'Usuario no encontrado'}), 404
    
    # Verify current password
    if not bcrypt.check_password_hash(user['password'], current_password):
        return jsonify({'error': 'Contraseña actual incorrecta'}), 401
    
    # Hash new password
    new_hashed = bcrypt.generate_password_hash(new_password).decode('utf-8')
    
    # Update password
    users_collection.update_one(
        {'_id': g.current_user['_id']},
        {'$set': {'password': new_hashed}}
    )
    
    return jsonify({'message': 'Contraseña actualizada correctamente'}), 200


@auth_bp.route('/delete-account', methods=['DELETE'])
def delete_account():
    """Delete user account and all associated data"""
    from utils.auth import require_auth
    from flask import g
    from database import get_users_collection, get_posts_collection, get_comments_collection
    from bson import ObjectId
    
    auth_result = require_auth()
    if auth_result:
        return auth_result
    
    data = request.get_json() or {}
    password = data.get('password')
    
    if not password:
        return jsonify({'error': 'Contraseña requerida'}), 400
    
    users_collection = get_users_collection()
    posts_collection = get_posts_collection()
    comments_collection = get_comments_collection()
    
    user = users_collection.find_one({'_id': g.current_user['_id']})
    
    if not user:
        return jsonify({'error': 'Usuario no encontrado'}), 404
    
    # Verify password
    if not bcrypt.check_password_hash(user['password'], password):
        return jsonify({'error': 'Contraseña incorrecta'}), 401
    
    user_id = g.current_user['_id']
    
    # Delete all user's posts (including stories)
    posts_collection.delete_many({'user_id': user_id})
    
    # Delete all user's comments
    comments_collection.delete_many({'user_id': user_id})
    
    # Delete all messages involving this user
    messages_collection = get_messages_collection()
    if messages_collection is not None:
        messages_collection.delete_many({
            '$or': [
                {'from_id': user_id},
                {'to_id': user_id}
            ]
        })
    
    # Remove user from followers/following lists
    users_collection.update_many(
        {},
        {
            '$pull': {
                'followers': user_id,
                'following': user_id,
                'friends': user_id
            }
        }
    )
    
    # Delete the user account
    users_collection.delete_one({'_id': user_id})
    
    return jsonify({'message': 'Cuenta eliminada exitosamente'}), 200
