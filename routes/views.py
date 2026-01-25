"""
View routes: HTML pages
"""
from flask import Blueprint, render_template

views_bp = Blueprint('views', __name__)

@views_bp.route('/')
def home():
    return render_template('feed.html')

@views_bp.route('/login-page')
def login_page():
    return render_template('login.html')

@views_bp.route('/register-page')
def register_page():
    return render_template('register.html')

@views_bp.route('/profile')
def my_profile_page():
    return render_template('profile.html')

@views_bp.route('/profile/<username>')
def view_profile(username):
    """View another user's profile"""
    return render_template('profile_view.html', username=username)

@views_bp.route('/health', methods=['GET'])
def health():
    """Health endpoint"""
    from flask import jsonify
    from database import client
    from datetime import datetime, timezone
    
    result = {"app": "ok"}
    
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
