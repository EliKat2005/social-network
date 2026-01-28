"""
Database configuration and connection management
"""
from pymongo import MongoClient
import os

# MongoDB URI from environment
MONGO_URI = os.getenv('MONGO_URI', 'mongodb://root:passwordV11@localhost:27017/social_network?authSource=admin')

client = None
db = None
users_collection = None
posts_collection = None
comments_collection = None

def init_db():
    """Initialize database connection and create indexes"""
    global client, db, users_collection, posts_collection, comments_collection
    
    try:
        client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
        # Verify connection
        client.admin.command('ping')
        db = client.social_network
        users_collection = db.users
        posts_collection = db.posts
        comments_collection = db.comments

        # Create indexes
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

def get_db():
    """Get database instance"""
    return db

def get_users_collection():
    """Get users collection"""
    return users_collection

def get_posts_collection():
    """Get posts collection"""
    return posts_collection

def get_comments_collection():
    """Get comments collection"""
    return comments_collection

def get_notifications_collection():
    """Get notifications collection"""
    return db.notifications if db is not None else None

def get_messages_collection():
    """Get messages collection"""
    return db.messages if db is not None else None
