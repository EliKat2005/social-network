"""
Helper functions
"""
from datetime import timezone
from bson import ObjectId

def make_aware(dt):
    """Convert naive datetime to UTC-aware datetime if needed"""
    if dt is None:
        return None
    if hasattr(dt, 'tzinfo'):
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
    return dt

def serialize_doc(doc: dict):
    """Serialize MongoDB document (ObjectId, datetime)"""
    out = {}
    for k, v in doc.items():
        if isinstance(v, ObjectId):
            out[k] = str(v)
        elif isinstance(v, list):
            new_list = []
            for item in v:
                if isinstance(item, ObjectId):
                    new_list.append(str(item))
                else:
                    new_list.append(item)
            out[k] = new_list
        elif hasattr(v, 'isoformat') and not isinstance(v, str):
            try:
                out[k] = v.isoformat()
            except Exception:
                out[k] = str(v)
        else:
            out[k] = v
    return out

def can_view_post(user, post):
    """Check if user can view a post based on privacy settings"""
    from database import get_users_collection
    
    users_collection = get_users_collection()
    owner_id = post.get('user_id')
    
    # Check if profile owner has private profile
    owner = users_collection.find_one({"_id": owner_id})
    if owner and owner.get('is_private'):
        if not user:
            return False
        if user.get('_id') == owner_id or user.get('_id') in (owner.get('friends') or []):
            return True
        return False
    
    # Check post visibility
    vis = post.get('visibility', 'public')
    if vis == 'public':
        return True
    if not user:
        return False
    
    if vis == 'friends':
        return user.get('_id') in (owner.get('friends') or []) or user.get('_id') == owner_id
    if vis == 'private':
        return user.get('_id') == owner_id
    return False
