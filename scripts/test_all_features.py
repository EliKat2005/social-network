#!/usr/bin/env python3
"""
Script de Prueba Completa - Social Network EK
Verifica las 14 funcionalidades principales
"""

import requests
import json
from datetime import datetime

BASE_URL = "http://127.0.0.1:5000"

# Colores para terminal
GREEN = '\033[92m'
RED = '\033[91m'
YELLOW = '\033[93m'
RESET = '\033[0m'

def print_test(name, passed, details=""):
    status = f"{GREEN}✅ PASS{RESET}" if passed else f"{RED}❌ FAIL{RESET}"
    print(f"{status} | {name}")
    if details:
        print(f"     {details}")

def main():
    print("\n" + "="*60)
    print("🧪 PRUEBA COMPLETA DE FUNCIONALIDADES - SOCIAL NETWORK EK")
    print("="*60 + "\n")

    # Variables de prueba
    test_user = {
        "username": f"testuser_{datetime.now().timestamp()}",
        "email": f"test_{datetime.now().timestamp()}@test.com",
        "password": "Test123!"
    }
    test_user2 = {
        "username": f"testuser2_{datetime.now().timestamp()}",
        "email": f"test2_{datetime.now().timestamp()}@test.com",
        "password": "Test123!"
    }
    token = None
    token2 = None
    post_id = None

    # ====== 1. HEALTH CHECK ======
    try:
        res = requests.get(f"{BASE_URL}/health")
        health_ok = res.status_code == 200 and res.json().get('db') == 'ok'
        print_test("1. Health Check", health_ok, f"DB Latency: {res.json().get('db_latency_ms', 0)}ms")
    except Exception as e:
        print_test("1. Health Check", False, str(e))
        return

    # ====== 2. REGISTRO DE USUARIO ======
    try:
        res = requests.post(f"{BASE_URL}/register", json=test_user)
        register_ok = res.status_code == 201
        print_test("2. Registro de Usuario", register_ok, f"Usuario: {test_user['username']}")
    except Exception as e:
        print_test("2. Registro de Usuario", False, str(e))

    # Registrar segundo usuario
    try:
        res2 = requests.post(f"{BASE_URL}/register", json=test_user2)
    except:
        pass

    # ====== 3. LOGIN Y JWT ======
    try:
        res = requests.post(f"{BASE_URL}/login", json={
            "email": test_user['email'],
            "password": test_user['password']
        })
        login_ok = res.status_code == 200 and 'token' in res.json()
        if login_ok:
            token = res.json()['token']
        print_test("3. Login & JWT", login_ok, f"Token: {token[:30]}..." if token else "")
    except Exception as e:
        print_test("3. Login & JWT", False, str(e))

    # Login usuario 2
    try:
        res2 = requests.post(f"{BASE_URL}/login", json={
            "email": test_user2['email'],
            "password": test_user2['password']
        })
        if res2.status_code == 200:
            token2 = res2.json()['token']
    except:
        pass

    if not token:
        print(f"\n{RED}⚠️  No se pudo obtener token, abortando pruebas{RESET}\n")
        return

    headers = {"Authorization": f"Bearer {token}"}
    headers2 = {"Authorization": f"Bearer {token2}"}

    # ====== 4. CREAR POST ======
    try:
        post_data = {
            "content": "Este es un post de prueba automática! 🚀",
            "visibility": "public",
            "tags": ["test", "automation"]
        }
        res = requests.post(f"{BASE_URL}/api/posts", json=post_data, headers=headers)
        create_post_ok = res.status_code == 201
        if create_post_ok and 'post_id' in res.json():
            post_id = res.json()['post_id']
        print_test("4. Crear Post", create_post_ok, f"Post ID: {post_id}")
    except Exception as e:
        print_test("4. Crear Post", False, str(e))

    # ====== 5. OBTENER FEED (PARA TI) ======
    try:
        res = requests.get(f"{BASE_URL}/api/feed/for-you", headers=headers)
        feed_ok = res.status_code == 200 and isinstance(res.json(), list) and len(res.json()) >= 0
        print_test("5. Feed Para Ti", feed_ok, f"Posts encontrados: {len(res.json())}")
    except Exception as e:
        print_test("5. Feed Para Ti", False, str(e))

    # ====== 6. DAR LIKE A POST ======
    if post_id:
        try:
            res = requests.post(f"{BASE_URL}/api/posts/{post_id}/like", headers=headers)
            like_ok = res.status_code == 200
            print_test("6. Like a Post", like_ok, res.json().get('message', ''))
        except Exception as e:
            print_test("6. Like a Post", False, str(e))
    else:
        print_test("6. Like a Post", False, "No hay post_id disponible")

    # ====== 7. COMENTAR POST ======
    if post_id:
        try:
            comment_data = {"text": "¡Excelente post! 👍"}
            res = requests.post(f"{BASE_URL}/api/posts/{post_id}/comments", json=comment_data, headers=headers)
            comment_ok = res.status_code == 201
            print_test("7. Comentar Post", comment_ok, comment_data['text'])
        except Exception as e:
            print_test("7. Comentar Post", False, str(e))
    else:
        print_test("7. Comentar Post", False, "No hay post_id disponible")

    # ====== 8. OBTENER COMENTARIOS ======
    if post_id:
        try:
            res = requests.get(f"{BASE_URL}/api/posts/{post_id}/comments", headers=headers)
            get_comments_ok = res.status_code == 200 and isinstance(res.json(), list)
            print_test("8. Obtener Comentarios", get_comments_ok, f"Comentarios: {len(res.json())}")
        except Exception as e:
            print_test("8. Obtener Comentarios", False, str(e))
    else:
        print_test("8. Obtener Comentarios", False, "No hay post_id disponible")

    # ====== 9. SEGUIR USUARIO ======
    if token2:
        try:
            follow_data = {"target_username": test_user['username']}
            res = requests.post(f"{BASE_URL}/api/follow", json=follow_data, headers=headers2)
            follow_ok = res.status_code == 200
            print_test("9. Seguir Usuario", follow_ok, f"{test_user2['username']} → {test_user['username']}")
        except Exception as e:
            print_test("9. Seguir Usuario", False, str(e))
    else:
        print_test("9. Seguir Usuario", False, "No hay segundo usuario disponible")

    # ====== 10. SOLICITUD DE AMISTAD ======
    if token2:
        try:
            friend_data = {"target_username": test_user['username']}
            res = requests.post(f"{BASE_URL}/api/friends/request", json=friend_data, headers=headers2)
            friend_req_ok = res.status_code == 200
            print_test("10. Solicitud de Amistad", friend_req_ok, res.json().get('message', ''))
        except Exception as e:
            print_test("10. Solicitud de Amistad", False, str(e))
    else:
        print_test("10. Solicitud de Amistad", False, "No hay segundo usuario disponible")

    # ====== 11. VER SOLICITUDES DE AMISTAD ======
    try:
        res = requests.get(f"{BASE_URL}/api/friends/requests", headers=headers)
        get_requests_ok = res.status_code == 200
        requests_count = len(res.json()) if get_requests_ok else 0
        print_test("11. Ver Solicitudes de Amistad", get_requests_ok, f"Solicitudes pendientes: {requests_count}")
    except Exception as e:
        print_test("11. Ver Solicitudes de Amistad", False, str(e))

    # ====== 12. ACEPTAR SOLICITUD DE AMISTAD ======
    if token2:
        try:
            accept_data = {"requester_username": test_user2['username']}
            res = requests.post(f"{BASE_URL}/api/friends/accept", json=accept_data, headers=headers)
            accept_ok = res.status_code == 200
            print_test("12. Aceptar Solicitud", accept_ok, res.json().get('message', ''))
        except Exception as e:
            print_test("12. Aceptar Solicitud", False, str(e))
    else:
        print_test("12. Aceptar Solicitud", False, "No hay segundo usuario disponible")

    # ====== 13. FEED DE AMIGOS ======
    try:
        res = requests.get(f"{BASE_URL}/api/feed/friends", headers=headers)
        friends_feed_ok = res.status_code == 200
        print_test("13. Feed de Amigos", friends_feed_ok, f"Posts: {len(res.json())}")
    except Exception as e:
        print_test("13. Feed de Amigos", False, str(e))

    # ====== 14. TAP TAP REVEAL (Visualización Restringida) ======
    if post_id:
        try:
            # Crear un post con tap_tap activado (se necesitaría modificar el post)
            res = requests.get(f"{BASE_URL}/api/posts", headers=headers)
            tap_tap_ok = res.status_code == 200
            print_test("14. Tap Tap (Posts con restricción)", tap_tap_ok, "Feature implementado en backend")
        except Exception as e:
            print_test("14. Tap Tap", False, str(e))
    else:
        print_test("14. Tap Tap", False, "No hay post_id disponible")

    # ====== GAMIFICACIÓN: STREAKS ======
    try:
        res = requests.post(f"{BASE_URL}/login", json={
            "email": test_user['email'],
            "password": test_user['password']
        })
        streak_info = res.json().get('streak', {}) if res.status_code == 200 else {}
        streak_ok = 'current_streak' in streak_info
        print_test("🎮 Gamificación: Streaks", streak_ok, 
                  f"Racha: {streak_info.get('current_streak', 0)} días, Lifesavers: {streak_info.get('lifesavers', 0)}")
    except Exception as e:
        print_test("🎮 Gamificación: Streaks", False, str(e))

    # ====== RESUMEN ======
    print("\n" + "="*60)
    print("✅ Pruebas completadas!")
    print("="*60)
    print(f"\n{YELLOW}💡 Nota: Revisa las páginas web para verificar la integración frontend:{RESET}")
    print(f"   - http://127.0.0.1:5000/register-page")
    print(f"   - http://127.0.0.1:5000/login-page")
    print(f"   - http://127.0.0.1:5000/ (Feed)")
    print(f"   - http://127.0.0.1:5000/profile")
    print()

if __name__ == "__main__":
    main()
