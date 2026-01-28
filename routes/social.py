"""
Social routes: follow, friends, requests
"""
from flask import Blueprint, request, jsonify, g
from bson import ObjectId
from datetime import datetime, timezone

from database import get_users_collection
from utils.auth import require_auth

social_bp = Blueprint('social', __name__)

@social_bp.route('/follow', methods=['POST'])
@require_auth
def follow_user():
    """Follow a user"""
    users_collection = get_users_collection()
    
    data = request.get_json() or {}
    target = data.get('target_username')
    if not target:
        return jsonify({"error": "target_required"}), 400

    if target == g.current_user.get('username'):
        return jsonify({"error": "cannot_follow_self"}), 400

    target_user = users_collection.find_one({"username": {"$regex": f"^{target}$", "$options": "i"}})
    if not target_user:
        return jsonify({"error": "target_not_found"}), 404

    if target_user.get('is_private'):
        if g.current_user.get('_id') in (target_user.get('friend_requests') or []):
            return jsonify({"message": "request_already_sent"}), 200
        users_collection.update_one(
            {"_id": target_user['_id']},
            {"$addToSet": {"friend_requests": g.current_user.get('_id')}}
        )
        return jsonify({"message": "friend_request_sent_instead_of_follow"}), 200

    users_collection.update_one(
        {"_id": target_user['_id']},
        {"$addToSet": {"followers": g.current_user.get('_id')}}
    )
    users_collection.update_one(
        {"_id": g.current_user.get('_id')},
        {"$addToSet": {"following": target_user['_id']}}
    )

    return jsonify({"message": "followed"}), 200

@social_bp.route('/follow', methods=['DELETE'])
@require_auth
def unfollow_user():
    """Unfollow a user"""
    users_collection = get_users_collection()
    
    data = request.get_json() or {}
    target = data.get('target_username')
    if not target:
        return jsonify({"error": "target_required"}), 400

    target_user = users_collection.find_one({"username": {"$regex": f"^{target}$", "$options": "i"}})
    if not target_user:
        return jsonify({"error": "target_not_found"}), 404

    users_collection.update_one(
        {"_id": target_user['_id']},
        {"$pull": {"followers": g.current_user.get('_id')}}
    )
    users_collection.update_one(
        {"_id": g.current_user.get('_id')},
        {"$pull": {"following": target_user['_id']}}
    )

    return jsonify({"message": "unfollowed"}), 200

@social_bp.route('/friends/request', methods=['POST'])
@require_auth
def send_friend_request():
    """Send friend request"""
    users_collection = get_users_collection()
    
    data = request.get_json() or {}
    target = data.get('target_username')
    if not target:
        return jsonify({"error": "target_required"}), 400

    if target == g.current_user.get('username'):
        return jsonify({"error": "cannot_request_self"}), 400

    target_user = users_collection.find_one({"username": {"$regex": f"^{target}$", "$options": "i"}})
    if not target_user:
        return jsonify({"error": "target_not_found"}), 404
    if g.current_user.get('_id') in target_user.get('friend_requests', []):
        return jsonify({"error": "already_requested"}), 400

    if g.current_user.get('_id') in target_user.get('friends', []):
        return jsonify({"error": "already_friends"}), 400

    users_collection.update_one(
        {"_id": target_user['_id']},
        {"$addToSet": {"friend_requests": g.current_user.get('_id')}}
    )
    return jsonify({"message": "friend_request_sent"}), 200

@social_bp.route('/friends/accept', methods=['POST'])
@require_auth
def accept_friend_request():
    """Accept friend request"""
    users_collection = get_users_collection()
    
    data = request.get_json() or {}
    requester = data.get('requester_username')
    if not requester:
        return jsonify({"error": "requester_required"}), 400

    requester_user = users_collection.find_one({"username": {"$regex": f"^{requester}$", "$options": "i"}})
    if not requester_user:
        return jsonify({"error": "requester_not_found"}), 404

    if requester_user.get('_id') not in g.current_user.get('friend_requests', []):
        return jsonify({"error": "no_such_request"}), 400

    users_collection.update_one(
        {"_id": g.current_user.get('_id')},
        {
            "$addToSet": {"friends": requester_user['_id']},
            "$pull": {"friend_requests": requester_user['_id']}
        }
    )
    users_collection.update_one(
        {"_id": requester_user['_id']},
        {"$addToSet": {"friends": g.current_user.get('_id')}}
    )

    return jsonify({"message": "friend_request_accepted"}), 200

@social_bp.route('/friends/reject', methods=['POST'])
@require_auth
def reject_friend_request():
    """Reject friend request"""
    users_collection = get_users_collection()
    
    data = request.get_json() or {}
    requester = data.get('requester_username')
    if not requester:
        return jsonify({"error": "requester_required"}), 400

    requester_user = users_collection.find_one({"username": {"$regex": f"^{requester}$", "$options": "i"}})
    if not requester_user:
        return jsonify({"error": "requester_not_found"}), 404

    users_collection.update_one(
        {"_id": g.current_user.get('_id')},
        {"$pull": {"friend_requests": requester_user['_id']}}
    )
    return jsonify({"message": "friend_request_rejected"}), 200

@social_bp.route('/friends/requests', methods=['GET'])
@require_auth
def get_friend_requests():
    """Get pending friend requests"""
    users_collection = get_users_collection()
    
    user = g.current_user
    request_ids = user.get('friend_requests', []) or []
    
    requests = []
    for req_id in request_ids:
        req_user = users_collection.find_one({"_id": req_id}, {"username": 1, "reputation": 1})
        if req_user:
            requests.append({
                "id": str(req_id),
                "username": req_user.get('username'),
                "reputation": req_user.get('reputation', 0)
            })
    
    return jsonify(requests), 200

@social_bp.route('/profile/<username>', methods=['GET'])
@require_auth
def get_user_profile(username):
    """Get public profile data for any user"""
    try:
        from database import get_posts_collection
        
        users_collection = get_users_collection()
        posts_collection = get_posts_collection()
        current_user = g.current_user
        
        # Find target user
        target_user = users_collection.find_one({"username": {"$regex": f"^{username}$", "$options": "i"}})
        if not target_user:
            return jsonify({"error": "user_not_found"}), 404
        
        # Safe list getters (handle None values from DB)
        followers = target_user.get('followers') or []
        friends = target_user.get('friends') or []
        friend_requests = target_user.get('friend_requests') or []
        following = target_user.get('following') or []
        
        # Check relationship status
        is_following = current_user.get('_id') in followers
        is_friend = current_user.get('_id') in friends
        has_requested = current_user.get('_id') in friend_requests
        is_private = target_user.get('is_private', False)
        is_own_profile = str(current_user.get('_id')) == str(target_user.get('_id'))
        
        # Build response
        # Base data always visible
        profile_data = {
            "_id": str(target_user.get('_id')),
            "username": target_user.get('username'),
            "reputation": target_user.get('reputation', 0),
            "avatar": target_user.get('avatar') or '/static/default-avatar.png',
            "cover_photo": target_user.get('cover_photo') or '',
            "is_private": is_private,
            "private_account": is_private,
            "is_own_profile": is_own_profile,
            "followers_count": len(followers),
            "following_count": len(following),
            "friends_count": len(friends),
            "relationship": {
                "is_following": is_following,
                "is_friend": is_friend,
                "has_requested": has_requested
            }
        }
        
        # Get user's posts (respecting privacy)
        if is_own_profile or not is_private or is_friend:
            # Full profile data
            profile_data.update({
                "email": target_user.get('email', ''),
                "bio": target_user.get('bio', ''),
                "website": target_user.get('website', ''),
                "location": target_user.get('location', ''),
                "followers": [str(f) for f in followers],
                "following": [str(f) for f in following],
                "friends": [str(f) for f in friends],
                "streak": target_user.get('streak') or {"days": 0, "last_post": None},
                "inventory": target_user.get('inventory') or {"lifesavers": 0},
            })

            # Can view posts
            posts = list(posts_collection.find(
                {"user_id": target_user['_id']},
                {"_id": 1, "video_url": 1, "likes": 1, "created_at": 1, "type": 1, "unlock_at": 1}
            ).sort("created_at", -1).limit(50))
            
            now = datetime.now(timezone.utc)
            posts_list = []
            for p in posts:
                is_locked = False
                unlock_at = p.get('unlock_at')
                if unlock_at:
                    # Ensure timezone awareness for comparison
                    if isinstance(unlock_at, datetime) and unlock_at.tzinfo is None:
                        unlock_at = unlock_at.replace(tzinfo=timezone.utc)
                    if isinstance(unlock_at, datetime) and unlock_at > now:
                        is_locked = True
                
                created_at = p.get('created_at')
                if isinstance(created_at, datetime):
                    created_at_iso = created_at.isoformat()
                else:
                    created_at_iso = str(created_at) if created_at else None

                posts_list.append({
                    "id": str(p['_id']),
                    "video_url": p.get('video_url', ''),
                    "likes": p.get('likes', 0),
                    "created_at": created_at_iso,
                    "type": p.get('type', 'video'),
                    "is_locked": is_locked
                })
            profile_data["posts"] = posts_list
            profile_data["posts_count"] = posts_collection.count_documents({"user_id": target_user['_id']})
        else:
            # Private profile, can't view posts
            profile_data.update({
                "bio": "Perfil Privado",
                "website": "",
                "location": "",
                "followers": [],
                "following": [],
                "friends": [],
                "streak": {"days": 0},
                "inventory": {},
            })
            profile_data["posts"] = []
            profile_data["posts_count"] = 0
            profile_data["private_message"] = "Este perfil es privado. Envía una solicitud de amistad para ver su contenido."
        
        return jsonify(profile_data), 200
    except Exception as e:
        print(f"Error al obtener el perfil del usuario: {e}")
        return jsonify({"error": "Error al cargar el perfil", "details": str(e)}), 500

@social_bp.route('/followers/<username>', methods=['GET'])
@require_auth
def get_followers(username):
    """
    Get followers list with privacy logic
    Regla: Si un perfil privado sigue a uno público, aparece como "Anónimo" 
    en la lista de seguidores del público (hasta que sean amigos)
    """
    users_collection = get_users_collection()
    current_user = g.current_user
    
    target_user = users_collection.find_one({"username": {"$regex": f"^{username}$", "$options": "i"}})
    if not target_user:
        return jsonify({"error": "user_not_found"}), 404
    
    is_own_profile = str(current_user.get('_id')) == str(target_user.get('_id'))
    
    follower_ids = target_user.get('followers', []) or []
    followers_list = []
    
    for follower_id in follower_ids:
        follower = users_collection.find_one({"_id": follower_id}, {
            "username": 1, "reputation": 1, "is_private": 1, "friends": 1
        })
        
        if not follower:
            continue
        
        # Check if follower and target are friends
        are_friends = current_user.get('_id') in follower.get('friends', [])
        
        # Privacy rule: Private follower appears as "Anónimo" unless they are friends
        if follower.get('is_private') and not are_friends and not is_own_profile:
            followers_list.append({
                "id": "anonymous",
                "username": "Anónimo",
                "reputation": 0,
                "is_anonymous": True
            })
        else:
            followers_list.append({
                "id": str(follower_id),
                "username": follower.get('username'),
                "reputation": follower.get('reputation', 0),
                "is_anonymous": False
            })
    
    return jsonify(followers_list), 200

@social_bp.route('/following/<username>', methods=['GET'])
@require_auth
def get_following(username):
    """Get following list"""
    users_collection = get_users_collection()

    target_user = users_collection.find_one({"username": {"$regex": f"^{username}$", "$options": "i"}})
    if not target_user:
        return jsonify({"error": "user_not_found"}), 404
    
    following_ids = target_user.get('following', []) or []
    following_list = []
    for following_id in following_ids:
        following_user = users_collection.find_one({"_id": following_id}, {
            "username": 1, "reputation": 1
        })
        
        if following_user:
            following_list.append({
                "id": str(following_id),
                "username": following_user.get('username'),
                "reputation": following_user.get('reputation', 0)
            })
    
    return jsonify(following_list), 200


@social_bp.route('/profile/update', methods=['PUT'])
@require_auth
def update_profile():
    """Update user profile information (bio, website, location)"""
    current_user = g.current_user
    users_collection = get_users_collection()
    data = request.json
    
    update_fields = {}
    if 'bio' in data:
        bio = data['bio'].strip()
        if len(bio) > 150:
            return jsonify({"error": "Bio demasiado larga (máximo 150 caracteres)"}), 400
        update_fields['bio'] = bio
    
    if 'website' in data:
        website = data['website'].strip()
        if website and not (website.startswith('http://') or website.startswith('https://')):
            return jsonify({"error": "El enlace debe empezar con http:// o https://"}), 400
        update_fields['website'] = website
    
    if 'location' in data:
        location = data['location'].strip()
        if len(location) > 100:
            return jsonify({"error": "Ubicación demasiado larga"}), 400
        update_fields['location'] = location
    
    if update_fields:
        users_collection.update_one(
            {"_id": current_user['_id']},
            {"$set": update_fields}
        )
    
    return jsonify({"success": True, "message": "Perfil actualizado"}), 200


@social_bp.route('/profile/avatar', methods=['POST'])
@require_auth
def upload_avatar():
    """Upload user avatar (placeholder - requires file storage setup)"""
    current_user = g.current_user
    users_collection = get_users_collection()
    
    # TODO: Implement file upload with storage service (S3, Cloudinary, etc.)
    # For now, just simulate success
    return jsonify({"success": True, "message": "Avatar guardado (función en desarrollo)"}), 200


@social_bp.route('/profile/cover', methods=['POST'])
@require_auth
def upload_cover():
    """Upload cover photo (placeholder - requires file storage setup)"""
    current_user = g.current_user
    users_collection = get_users_collection()
    
    # TODO: Implement file upload with storage service
    return jsonify({"success": True, "message": "Portada guardada (función en desarrollo)"}), 200


@social_bp.route('/search/users', methods=['GET'])
@require_auth
def search_users():
    """Search users by username or name (excluding private profiles)"""
    users_collection = get_users_collection()
    
    query = request.args.get('q', '').strip()
    if not query or len(query) < 2:
        return jsonify([]), 200
    
    # Buscar usuarios que NO sean privados y coincidan con username o nombre
    # Case insensitive search
    search_filter = {
        '$and': [
            {'$or': [
                {'is_private': {'$ne': True}},
                {'is_private': {'$exists': False}}
            ]},
            {'$or': [
                {'username': {'$regex': query, '$options': 'i'}},
                {'nombre': {'$regex': query, '$options': 'i'}}
            ]}
        ]
    }
    
    users = list(users_collection.find(
        search_filter,
        {
            'username': 1,
            'nombre': 1,
            'reputation': 1,
            'avatar': 1,
            'bio': 1
        }
    ).limit(20))
    
    # Convert ObjectId to string
    for user in users:
        user['_id'] = str(user['_id'])
    
    return jsonify(users), 200
