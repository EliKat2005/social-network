from flask import Flask, jsonify, request, render_template
from pymongo import MongoClient
from flask_bcrypt import Bcrypt
from datetime import datetime, timezone
from bson import ObjectId # Para manejar IDs de Mongo
import os

app = Flask(__name__)
bcrypt = Bcrypt(app)

# --- CONEXIÓN MONGODB ---
MONGO_URI = "mongodb://root:passwordV11@db:27017/social_network?authSource=admin"

try:
    client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
    db = client.social_network
    users_collection = db.users
    posts_collection = db.posts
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
    data = request.get_json()
    username = data.get('username')
    email = data.get('email')
    password = data.get('password')

    if not username or not email or not password:
        return jsonify({"error": "Faltan datos"}), 400

    if users_collection.find_one({"email": email}):
        return jsonify({"error": "El email ya está registrado"}), 409

    hashed_password = bcrypt.generate_password_hash(password).decode('utf-8')

    # --- SCHEMA V2: EL USUARIO MODERNO ---
    new_user = {
        "username": username,
        "email": email,
        "password": hashed_password,
        "role": "user",
        "created_at": datetime.now(timezone.utc),
        
        # Privacidad y Social
        "is_private": False, # Por defecto público
        "followers": [],     # Lista de IDs
        "following": [],     # Lista de IDs
        "friends": [],       # Amigos confirmados (Mutuo)
        "friend_requests": [], # Solicitudes pendientes

        # Gamificación y Rachas
        "reputation": 100, # Empiezas con 100 puntos
        "streak": {
            "days": 0,
            "last_active": None, # Fecha último login
            "frozen": False      # Si usó salvavidas
        },
        "inventory": {
            "chests": 0,        # Cofres sin abrir
            "skins": ["default"]
        },
        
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
    data = request.get_json()
    email = data.get('email')
    content = data.get('content') # Descripción
    video_url = data.get('video_url') # Link del video (mp4)
    tags = data.get('tags', []) # Lista de tags ej: ["tech", "humor"]
    visibility = data.get('visibility', 'public') # public | friends | private
    
    if not email or not video_url:
        return jsonify({"error": "Faltan datos"}), 400

    user = users_collection.find_one({"email": email})
    if not user:
        return jsonify({"error": "Usuario no encontrado"}), 404

    # CREAR POST V11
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

    # --- GAMIFICACIÓN: PREMIO POR PUBLICAR ---
    # +5 Puntos de Reputación por subir contenido
    users_collection.update_one(
        {"_id": user['_id']},
        {"$inc": {"reputation": 5}}
    )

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

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)