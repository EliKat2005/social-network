import os, sys, json
sys.path.insert(0, os.getcwd())
from app import app

client = app.test_client()

print('Testing register validation (missing fields)')
resp = client.post('/register', json={})
print(resp.status_code, resp.get_json())

print('\nTesting register valid')
resp = client.post('/register', json={'username': 'testuser', 'email': 'test@example.com', 'password': 'secret123'})
print(resp.status_code, resp.get_json())

print('\nTesting create_post validation (missing fields)')
resp = client.post('/api/posts', json={})
print(resp.status_code, resp.get_json())

print('\nTesting create_post valid (user email must exist)')
# Use the user created above
resp = client.post('/api/posts', json={'email': 'test@example.com', 'video_url': 'http://example.com/video.mp4', 'content': 'hola', 'tags': ['tech'], 'visibility': 'public'})
print(resp.status_code, resp.get_json())
