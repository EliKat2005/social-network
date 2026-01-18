from flask import Flask, jsonify
from pymongo import MongoClient
import os

app = Flask(__name__)

# ─────────────────────────────────────────────────────────────
#  ARQUITECTURA V11 - CONEXIÓN DOCKER
# ─────────────────────────────────────────────────────────────
#  Host: "db" -> Es el nombre del servicio en docker-compose.yml
#  Al estar en la misma red de Docker, se ven por nombre.
# ─────────────────────────────────────────────────────────────
MONGO_URI = "mongodb://root:passwordV11@db:27017/social_network?authSource=admin"

try:
    # Timeout corto (5s) para no esperar eternamente si falla
    client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
    db = client.social_network
    
    # El comando 'ping' fuerza una ida y vuelta a la BD
    client.admin.command('ping')
    status_db = "✅ CONECTADO (MongoDB 6.0 con AVX en Azure)"
    print(status_db)
    
except Exception as e:
    status_db = f"❌ ERROR: {str(e)}"
    print(status_db)

@app.route('/')
def home():
    return jsonify({
        "status": "online",
        "message": "Backend de Red Social V11",
        "database": status_db,
        "manager": "uv + python 3.12"
    })

if __name__ == '__main__':
    # host='0.0.0.0' es OBLIGATORIO en contenedores para que
    # Codespaces pueda redirigir el puerto al navegador.
    app.run(debug=True, host='0.0.0.0', port=5000)