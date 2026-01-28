"""
Messages Routes
Handles direct messages between users
"""
from flask import Blueprint, request, jsonify, g
from bson import ObjectId
from datetime import datetime, timezone
from database import get_db
from utils.auth import require_auth

messages_bp = Blueprint('messages', __name__)

def get_messages_collection():
    db = get_db()
    if db is not None:
        return db['messages']
    return None

def get_users_collection():
    db = get_db()
    if db is not None:
        return db['users']
    return None

def can_message_user(current_user, target_user):
    """Check if users can message each other (friends or mutual follow)"""
    current_id = current_user.get('_id')
    target_id = target_user.get('_id')
    
    # Check if they're friends
    if current_id in target_user.get('friends', []):
        return True
    
    # Check if they follow each other (mutual follow)
    current_following = current_user.get('following', [])
    target_following = target_user.get('following', [])
    
    if target_id in current_following and current_id in target_following:
        return True
    
    return False

@messages_bp.route('/messages/conversations', methods=['GET'])
@require_auth
def get_conversations():
    """Get list of conversations for current user"""
    try:
        print("🔵 Getting conversations...")
        messages_collection = get_messages_collection()
        users_collection = get_users_collection()
        
        if messages_collection is None:
            print("⚠️ Messages collection not found")
            return jsonify([]), 200
        
        user_id = g.current_user.get('_id')
        print(f"🔵 User ID: {user_id}")
        
        # Get all messages where user is sender or receiver
        pipeline = [
            {
                '$match': {
                    '$or': [
                        {'sender_id': user_id},
                        {'receiver_id': user_id}
                    ]
                }
            },
            {
                '$sort': {'created_at': -1}
            },
            {
                '$group': {
                    '_id': {
                        '$cond': [
                            {'$eq': ['$sender_id', user_id]},
                            '$receiver_id',
                            '$sender_id'
                        ]
                    },
                    'last_message': {'$first': '$$ROOT'},
                    'unread_count': {
                        '$sum': {
                            '$cond': [
                                {
                                    '$and': [
                                        {'$eq': ['$receiver_id', user_id]},
                                        {'$eq': ['$read', False]}
                                    ]
                                },
                                1,
                                0
                            ]
                        }
                    }
                }
            }
        ]
        
        conversations = list(messages_collection.aggregate(pipeline))
        print(f"🔵 Found {len(conversations)} conversations")
        
        result = []
        for conv in conversations:
            other_user_id = conv['_id']
            other_user = users_collection.find_one({'_id': other_user_id})
            
            if other_user:
                last_msg = conv['last_message']
                result.append({
                    'user_id': str(other_user_id),
                    'username': other_user.get('username'),
                    'avatar': other_user.get('avatar'),
                    'last_message': last_msg.get('text', ''),
                    'last_message_time': last_msg.get('created_at').isoformat() if last_msg.get('created_at') else None,
                    'unread_count': conv.get('unread_count', 0),
                    'is_sender': last_msg.get('sender_id') == user_id
                })
        
        print(f"🔵 Returning {len(result)} conversations")
        return jsonify(result), 200
    except Exception as e:
        print(f"❌ Error in get_conversations: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': 'internal_error', 'message': str(e)}), 500

@messages_bp.route('/messages/<username>', methods=['GET'])
@require_auth
def get_messages_with_user(username):
    """Get messages with a specific user"""
    try:
        print(f"🔵 Getting messages with {username}")
        messages_collection = get_messages_collection()
        users_collection = get_users_collection()
        
        if messages_collection is None:
            print("⚠️ Messages collection not found")
            return jsonify([]), 200
        
        target_user = users_collection.find_one({'username': username})
        if not target_user:
            print(f"❌ User {username} not found")
            return jsonify({'error': 'user_not_found'}), 404
        
        # Check if they can message each other
        if not can_message_user(g.current_user, target_user):
            print(f"❌ Cannot message {username}")
            return jsonify({'error': 'cannot_message_user'}), 403
        
        user_id = g.current_user.get('_id')
        target_id = target_user.get('_id')
        
        print(f"🔵 user_id: {user_id}, target_id: {target_id}")
        
        # Get all messages between these users
        messages = messages_collection.find({
            '$or': [
                {'sender_id': user_id, 'receiver_id': target_id},
                {'sender_id': target_id, 'receiver_id': user_id}
            ]
        }).sort('created_at', 1)
        
        result = []
        for msg in messages:
            result.append({
                'id': str(msg['_id']),
                'text': msg.get('text'),
                'sender_id': str(msg.get('sender_id')),
                'receiver_id': str(msg.get('receiver_id')),
                'is_mine': msg.get('sender_id') == user_id,
                'created_at': msg.get('created_at').isoformat() if msg.get('created_at') else None,
                'read': msg.get('read', False)
            })
        
        # Mark messages as read
        messages_collection.update_many(
            {
                'sender_id': target_id,
                'receiver_id': user_id,
                'read': False
            },
            {
                '$set': {'read': True}
            }
        )
        
        print(f"🔵 Returning {len(result)} messages")
        return jsonify(result), 200
    except Exception as e:
        print(f"❌ Error in get_messages_with_user: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': 'internal_error', 'message': str(e)}), 500

@messages_bp.route('/messages/<username>', methods=['POST'])
@require_auth
def send_message(username):
    """Send a message to a user"""
    try:
        print(f"🔵 Sending message to {username}")
        messages_collection = get_messages_collection()
        users_collection = get_users_collection()
        
        if messages_collection is None:
            print("❌ Messages collection not available")
            return jsonify({'error': 'messages_not_available'}), 500
        
        target_user = users_collection.find_one({'username': username})
        if not target_user:
            print(f"❌ User {username} not found")
            return jsonify({'error': 'user_not_found'}), 404
        
        # Check if they can message each other
        if not can_message_user(g.current_user, target_user):
            print(f"❌ Cannot message {username}")
            return jsonify({'error': 'cannot_message_user'}), 403
        
        data = request.get_json() or {}
        text = data.get('text', '').strip()
        
        if not text:
            print("❌ Empty message")
            return jsonify({'error': 'empty_message'}), 400
        
        user_id = g.current_user.get('_id')
        target_id = target_user.get('_id')
        
        # Create message
        message = {
            'sender_id': user_id,
            'receiver_id': target_id,
            'text': text,
            'read': False,
            'created_at': datetime.now(timezone.utc)
        }
        
        result = messages_collection.insert_one(message)
        print(f"✅ Message sent: {result.inserted_id}")
        
        # Send notification
        from database import get_notifications_collection
        notifications_collection = get_notifications_collection()
        if notifications_collection is not None:
            notification = {
                'user_id': target_id,
                'type': 'new_message',
                'from_user_id': user_id,
                'from_username': g.current_user.get('username'),
                'message': f"Te envió un mensaje: {text[:50]}{'...' if len(text) > 50 else ''}",
                'read': False,
                'created_at': datetime.now(timezone.utc)
            }
            notifications_collection.insert_one(notification)
        
        return jsonify({'id': str(result.inserted_id), 'message': 'message_sent'}), 201
    except Exception as e:
        print(f"❌ Error in send_message: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': 'internal_error', 'message': str(e)}), 500

@messages_bp.route('/messages/unread/count', methods=['GET'])
@require_auth
def get_unread_count():
    """Get count of unread messages"""
    messages_collection = get_messages_collection()
    
    if messages_collection is None:
        return jsonify({'count': 0}), 200
    
    count = messages_collection.count_documents({
        'receiver_id': g.current_user.get('_id'),
        'read': False
    })
    
    return jsonify({'count': count}), 200
