from flask import Flask, jsonify, request, render_template
from pymongo import MongoClient
from flask_bcrypt import Bcrypt
from datetime import datetime, timezone
from bson import ObjectId # Para manejar IDs de Mongo
import os

# Pydantic para validación de payloads
from pydantic import BaseModel, ValidationError, Field
from typing import List, Optional, Literal
from werkzeug.exceptions import HTTPException


app = Flask(__name__)

# Configuración sensible desde variables de entorno
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'dev-secret')
bcrypt = Bcrypt(app)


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
MONGO_URI = os.getenv('MONGO_URI', 'mongodb://root:passwordV11@db:27017/social_network?authSource=admin')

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
        # Aquí actualizaremos la racha en el futuro
        return jsonify({
            "message": "Login exitoso",
            "username": user['username'],
            "email": user['email'],
            "role": user['role'],
            "reputation": user.get('reputation', 0),
            "id": str(user['_id'])
        }), 200
    else:
        return jsonify({"error": "Credenciales inválidas"}), 401

# --- API: OBTENER PERFIL ---
@app.route('/api/profile/<username>', methods=['GET'])
def get_profile(username):
    user = users_collection.find_one({"username": username}, {"password": 0}) # Ocultamos password
    
    if not user:
        return jsonify({"error": "Usuario no encontrado"}), 404

    # Convertir ObjectId a string para que JSON no falle
    user['_id'] = str(user['_id'])
    return jsonify(user), 200

# --- LÓGICA DE POSTS V11 (CON TAGS Y PRIVACIDAD) ---

@app.route('/api/posts', methods=['POST'])
def create_post_v11():
    data = request.get_json() or {}

    class PostModel(BaseModel):
        email: str = Field(..., pattern=r"^\S+@\S+\.\S+$")
        content: Optional[str] = None
        video_url: str = Field(..., min_length=5)
        tags: List[str] = []
        visibility: Literal['public', 'friends', 'private'] = 'public'

    # Compatibilidad pydantic v2/v1 - dejar que ValidationError se propague al handler
    try:
        payload = PostModel.model_validate(data)
    except AttributeError:
        payload = PostModel(**data)

    email = payload.email
    content = payload.content
    video_url = payload.video_url
    tags = payload.tags
    visibility = payload.visibility

    user = users_collection.find_one({"email": email})
    if not user:
        return jsonify({"error": "Usuario no encontrado"}), 404

    new_post = {
        "user_id": user['_id'],
        "author": user['username'],
        "content": content,
        "video_url": video_url,
        "type": "video",
        "tags": tags,
        "visibility": visibility,
        "likes": 0,
        "created_at": datetime.now(timezone.utc)
    }

    posts_collection.insert_one(new_post)

    users_collection.update_one({"_id": user['_id']}, {"$inc": {"reputation": 5}})

    return jsonify({"message": "Publicado exitosamente (+5 Reputación)", "new_rep": user.get('reputation', 0) + 5}), 201

@app.route('/api/posts', methods=['GET'])
def get_posts_v11():
    # AQUÍ IMPLEMENTAREMOS LA LÓGICA DE FILTRADO (PRONTO)
    # Por ahora, devuelve todos los públicos ordenados por fecha
    cursor = posts_collection.find({"visibility": "public"}).sort("created_at", -1).limit(20)
    
    output = []
    for post in cursor:
        output.append({
            "id": str(post['_id']),
            "author": post['author'],
            "desc": post.get('content', ''),
            "video": post.get('video_url', ''),
            "likes": post.get('likes', 0),
            "tags": post.get('tags', [])
        })
    
    return jsonify(output), 200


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

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)