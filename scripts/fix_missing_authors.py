#!/usr/bin/env python3
"""
Script para corregir posts sin el campo 'author' en la base de datos
"""
import sys
import os

# Agregar el directorio raíz al path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database import get_posts_collection, get_users_collection
from bson import ObjectId

def fix_missing_authors():
    """Corrige posts que no tienen el campo author"""
    posts_col = get_posts_collection()
    users_col = get_users_collection()
    
    print("🔍 Buscando posts sin author...")
    
    # Encontrar posts sin author o con author null/vacío
    posts_without_author = list(posts_col.find({
        "$or": [
            {"author": {"$exists": False}},
            {"author": None},
            {"author": ""}
        ]
    }))
    
    print(f"📊 Encontrados {len(posts_without_author)} posts sin author")
    
    if len(posts_without_author) == 0:
        print("✅ Todos los posts tienen author correctamente asignado")
        return
    
    fixed_count = 0
    failed_count = 0
    
    for post in posts_without_author:
        post_id = post['_id']
        user_id = post.get('user_id')
        
        if not user_id:
            print(f"❌ Post {post_id}: No tiene user_id")
            failed_count += 1
            continue
        
        # Buscar el usuario
        user = users_col.find_one({"_id": user_id}, {"username": 1})
        
        if not user:
            print(f"❌ Post {post_id}: Usuario {user_id} no encontrado")
            failed_count += 1
            continue
        
        username = user.get('username')
        if not username:
            print(f"❌ Post {post_id}: Usuario {user_id} sin username")
            failed_count += 1
            continue
        
        # Actualizar el post con el author
        result = posts_col.update_one(
            {"_id": post_id},
            {"$set": {"author": username}}
        )
        
        if result.modified_count > 0:
            print(f"✅ Post {post_id}: author actualizado a '{username}'")
            fixed_count += 1
        else:
            print(f"⚠️  Post {post_id}: No se pudo actualizar")
            failed_count += 1
    
    print("\n" + "="*50)
    print(f"✅ Posts corregidos: {fixed_count}")
    print(f"❌ Posts fallidos: {failed_count}")
    print(f"📊 Total procesados: {len(posts_without_author)}")
    print("="*50)

if __name__ == '__main__':
    print("🔧 Script de corrección de authors")
    print("="*50)
    
    try:
        fix_missing_authors()
    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
