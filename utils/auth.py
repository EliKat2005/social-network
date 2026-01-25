"""
Authentication utilities: JWT handling and decorators
"""
from flask import request, jsonify, g
from functools import wraps
import jwt
from bson import ObjectId
from database import get_users_collection

def require_auth(fn):
    """Decorator to require JWT authentication"""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        from flask import current_app
        
        auth = request.headers.get('Authorization', '')
        if not auth.startswith('Bearer '):
            return jsonify({"error": "missing_token"}), 401
        
        token = auth.split(' ', 1)[1]
        try:
            data = jwt.decode(token, current_app.config['SECRET_KEY'], algorithms=['HS256'])
            user_id = data.get('sub')
            users_collection = get_users_collection()
            user = users_collection.find_one({"_id": ObjectId(user_id)})
            if not user:
                return jsonify({"error": "invalid_token_user"}), 401
            g.current_user = user
        except jwt.ExpiredSignatureError:
            return jsonify({"error": "token_expired"}), 401
        except Exception as e:
            return jsonify({"error": "invalid_token", "message": str(e)}), 401
        return fn(*args, **kwargs)
    return wrapper
