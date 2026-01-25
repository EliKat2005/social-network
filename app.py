"""
Social Network EK - Main Application
Refactored with Flask Blueprints for clean architecture
"""
from flask import Flask, jsonify
from flask_bcrypt import Bcrypt
from pydantic import ValidationError
from werkzeug.exceptions import HTTPException
import os

# Initialize Flask app
app = Flask(__name__)

# Configuration
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'dev-secret')

# Initialize Bcrypt
bcrypt = Bcrypt(app)

# Initialize database
from database import init_db
init_db()

# Register blueprints
from routes import register_blueprints
register_blueprints(app)

# Error handlers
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

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
