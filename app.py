from flask import Flask, jsonify, request, render_template 
from pymongo import MongoClient
from flask_bcrypt import Bcrypt
from datetime import datetime, timezone
import os

app = Flask(__name__)
bcrypt = Bcrypt(app)

# ─────────────────────────────────────────────────────────────
#  ARQUITECTURA V11 - BACKEND
# ─────────────────────────────────────────────────────────────

# --- CONEXIÓN MONGODB ---
MONGO_URI = "mongodb://root:passwordV11@db:27017/social_network?authSource=admin"

try:
    client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
    db = client.social_network
    users_collection = db.users
    client.admin.command('ping')
    print("✅ Base de Datos Conectada (MongoDB 6.0 AVX)")
except Exception as e:
    print(f"❌ Error BD: {e}")

@app.route('/')
def home():
    return render_template('index.html')
    #return jsonify({"status": "API Online", "version": "0.2.0 - Auth Complete"})

# --- REGISTRO DE USUARIOS ---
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

    # Encriptar password
    hashed_password = bcrypt.generate_password_hash(password).decode('utf-8')

    new_user = {
        "username": username,
        "email": email,
        "password": hashed_password,
        "role": "user",
        # Fix: Usar timezone aware datetime
        "created_at": datetime.now(timezone.utc)
    }

    result = users_collection.insert_one(new_user)

    return jsonify({
        "message": "Usuario creado exitosamente",
        "user_id": str(result.inserted_id),
        "username": username
    }), 201

# --- LOGIN (LA PARTE NUEVA) ---
@app.route('/login', methods=['POST'])
def login():
    data = request.get_json()
    email = data.get('email')
    password = data.get('password')

    if not email or not password:
        return jsonify({"error": "Faltan datos"}), 400

    # Buscar usuario
    user = users_collection.find_one({"email": email})

    # Verificar Hash
    if user and bcrypt.check_password_hash(user['password'], password):
        return jsonify({
            "message": "Login exitoso",
            "username": user['username'],
            "role": user['role']
        }), 200
    else:
        return jsonify({"error": "Credenciales inválidas"}), 401
    
# --- PUBLICACIONES (EL MURO) ---

# 1. Crear un Post
@app.route('/posts', methods=['POST'])
def create_post():
    data = request.get_json()
    email = data.get('email')   # En una app real, esto vendría de un Token/Sesión
    content = data.get('content')

    if not email or not content:
        return jsonify({"error": "Faltan datos"}), 400

    # Buscamos al autor para obtener su ID y Username real
    user = users_collection.find_one({"email": email})
    if not user:
        return jsonify({"error": "Usuario no encontrado"}), 404

    new_post = {
        "user_id": user['_id'],  # VINCULACIÓN: Guardamos la referencia al autor
        "author": user['username'],
        "content": content,
        "created_at": datetime.now(timezone.utc),
        "likes": 0  # Preparamos el terreno para los likes
    }

    db.posts.insert_one(new_post)

    return jsonify({"message": "Publicado en el muro exitosamente"}), 201

# 2. Leer el Feed (Ver todos los posts)
@app.route('/posts', methods=['GET'])
def get_posts():
    # Buscamos todos los posts y los ordenamos por fecha (el más nuevo primero)
    # -1 en MongoDB significa "Descendente"
    posts_cursor = db.posts.find().sort("created_at", -1)
    
    output = []
    for post in posts_cursor:
        output.append({
            "id": str(post['_id']),
            "author": post['author'],
            "content": post['content'],
            "date": post['created_at'].strftime("%Y-%m-%d %H:%M"),
            "likes": post['likes']
        })

    return jsonify(output), 200

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)