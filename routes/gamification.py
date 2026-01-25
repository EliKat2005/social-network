"""
Gamification routes: streaks, inventory, lifesavers
"""
from flask import Blueprint, request, jsonify, g

from database import get_users_collection
from utils.auth import require_auth

gamification_bp = Blueprint('gamification', __name__)

@gamification_bp.route('/streak/use-lifesaver', methods=['POST'])
@require_auth
def use_lifesaver():
    """Use a lifesaver item to protect streak"""
    users_collection = get_users_collection()
    
    user = g.current_user
    inv = user.get('inventory', {}) or {}
    lifesavers = int(inv.get('lifesavers', 0) or 0)
    if lifesavers <= 0:
        return jsonify({'error': 'no_lifesavers'}), 400

    users_collection.update_one(
        {'_id': user['_id']},
        {
            '$inc': {'inventory.lifesavers': -1},
            '$set': {'streak.frozen': True}
        }
    )
    return jsonify({'message': 'lifesaver_used'}), 200
