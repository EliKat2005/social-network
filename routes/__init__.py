"""
Routes package - Flask Blueprints
"""
from flask import Blueprint

def register_blueprints(app):
    """Register all blueprints with the app"""
    from routes.auth import auth_bp
    from routes.posts import posts_bp
    from routes.social import social_bp
    from routes.gamification import gamification_bp
    from routes.views import views_bp
    from routes.messages import messages_bp
    
    app.register_blueprint(auth_bp)
    app.register_blueprint(posts_bp, url_prefix='/api')
    app.register_blueprint(social_bp, url_prefix='/api/social')
    app.register_blueprint(gamification_bp, url_prefix='/api/gamification')
    app.register_blueprint(messages_bp, url_prefix='/api')
    app.register_blueprint(views_bp)
