import os, sys, json, random, string
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.getcwd())
from app import app
from app import users_collection, posts_collection

client = app.test_client()

def rand(size=6):
    return ''.join(random.choices(string.ascii_lowercase+string.digits, k=size))

username = f"e2e_{rand()}"
email = f"{username}@example.com"
password = "password123"

print('User:', username, email)

# Register
resp = client.post('/register', json={'username': username, 'email': email, 'password': password})
print('REGISTER', resp.status_code, resp.get_json())
if resp.status_code not in (201, 409):
    print('Register failed -> abort')
    sys.exit(1)

# Login
resp = client.post('/login', json={'email': email, 'password': password})
print('LOGIN', resp.status_code, resp.get_json())
if resp.status_code != 200:
    print('Login failed -> abort')
    sys.exit(1)
token = resp.get_json().get('token')
auth_header = {'Authorization': f'Bearer {token}'}

# Profile
resp = client.get(f'/api/profile/{username}')
print('PROFILE', resp.status_code, resp.get_json())
if resp.status_code != 200:
    print('Profile fetch failed -> abort')
    sys.exit(1)

# Create post
post_payload = {'video_url': 'http://example.com/video.mp4', 'content': 'E2E test', 'tags': ['e2e'], 'visibility': 'public'}
resp = client.post('/api/posts', json=post_payload, headers=auth_header)
print('CREATE_POST', resp.status_code, resp.get_json())
if resp.status_code != 201:
    print('Create post failed -> abort')
    sys.exit(1)

# Get posts
resp = client.get('/api/posts')
print('GET_POSTS', resp.status_code)
posts = resp.get_json() or []
print('Found posts count:', len(posts))
found = any(p.get('author') == username for p in posts)
print('Post present in list:', found)

# Like the newly created post (find it)
post_id = None
for p in posts:
    if p.get('author') == username and p.get('desc') == 'E2E test':
        post_id = p.get('id')
        break
if not post_id:
    print('Could not find created post to like -> abort')
    sys.exit(1)

resp = client.post(f'/api/posts/{post_id}/like', headers=auth_header)
print('LIKE', resp.status_code, resp.get_json())
resp = client.post(f'/api/posts/{post_id}/like', headers=auth_header)
print('LIKE duplicate', resp.status_code, resp.get_json())

# Check profile posts endpoint
resp = client.get(f'/api/profile/{username}/posts', headers=auth_header)
print('PROFILE_POSTS', resp.status_code, resp.get_json())

# Health
resp = client.get('/health')
print('HEALTH', resp.status_code, resp.get_json())
if resp.status_code != 200:
    print('Health check failed -> abort')
    sys.exit(1)

print('\nE2E tests completed successfully')

# Comments: add a comment and list it
resp = client.post(f'/api/posts/{post_id}/comments', json={'text': 'Buen video!'}, headers=auth_header)
print('ADD_COMMENT', resp.status_code, resp.get_json())
resp = client.get(f'/api/posts/{post_id}/comments')
print('COMMENTS', resp.status_code, resp.get_json())


# --- PRIVACY FLOW E2E: solicitud, aceptar y ver contenido ---
print('\n-- PRIVACY FLOW E2E --')
owner = f"owner_{rand()}"
owner_email = f"{owner}@example.com"
owner_pwd = 'ownerpass'

resp = client.post('/register', json={'username': owner, 'email': owner_email, 'password': owner_pwd})
print('OWNER REGISTER', resp.status_code, resp.get_json())
resp = client.post('/login', json={'email': owner_email, 'password': owner_pwd})
print('OWNER LOGIN', resp.status_code)
owner_token = resp.get_json().get('token')
owner_auth = {'Authorization': f'Bearer {owner_token}'}

# Make owner profile private directly (test-only helper)
users_collection.update_one({'username': owner}, {'$set': {'is_private': True}})

# Owner creates a post
resp = client.post('/api/posts', json={'video_url': 'http://ex.com/v.mp4', 'content': 'Privado', 'visibility': 'public'}, headers=owner_auth)
print('OWNER CREATE POST', resp.status_code, resp.get_json())

requester = f"req_{rand()}"
req_email = f"{requester}@example.com"
req_pwd = 'reqpass'
resp = client.post('/register', json={'username': requester, 'email': req_email, 'password': req_pwd})
print('REQ REGISTER', resp.status_code)
resp = client.post('/login', json={'email': req_email, 'password': req_pwd})
req_token = resp.get_json().get('token')
req_auth = {'Authorization': f'Bearer {req_token}'}

# Requester attempts to follow owner -> should create friend request
resp = client.post('/api/follow', json={'target_username': owner}, headers=req_auth)
print('REQ FOLLOW (should request)', resp.status_code, resp.get_json())

# Requester tries to view owner's posts -> should be forbidden
resp = client.get(f'/api/profile/{owner}/posts', headers=req_auth)
print('REQ VIEW OWNER POSTS BEFORE ACCEPT', resp.status_code, resp.get_json())
if resp.status_code != 403:
    print('Privacy enforcement failed (expected 403)')
    sys.exit(1)

# Owner accepts friend request
resp = client.post('/api/friends/accept', json={'requester_username': requester}, headers=owner_auth)
print('OWNER ACCEPT', resp.status_code, resp.get_json())
if resp.status_code != 200:
    print('Accept failed -> abort')
    sys.exit(1)

# Now requester should see owner's posts
resp = client.get(f'/api/profile/{owner}/posts', headers=req_auth)
print('REQ VIEW OWNER POSTS AFTER ACCEPT', resp.status_code, resp.get_json())
if resp.status_code != 200:
    print('Post-accept visibility failed -> abort')
    sys.exit(1)

print('\nPrivacy flow E2E completed successfully')

# --- TIME CAPSULE / TAP TAP E2E
print('\n-- TIME CAPSULE / TAP TAP E2E --')
# Create a time-capsule post (locked) with multiple pieces
unlock_time = (datetime.now(timezone.utc) + timedelta(seconds=60)).isoformat()
tc_payload = {
    'video_url': 'http://example.com/timecapsule.mp4',
    'content': 'Time capsule test',
    'tags': ['timecapsule'],
    'visibility': 'public',
    'unlock_at': unlock_time,
    'pieces': 6
}
resp = client.post('/api/posts', json=tc_payload, headers=auth_header)
print('CREATE_TIME_CAPSULE', resp.status_code, resp.get_json())
if resp.status_code != 201:
    print('Time capsule creation failed -> abort')
    sys.exit(1)

# Fetch posts, find the new time-capsule post id
resp = client.get('/api/posts')
posts = resp.get_json() or []
tc_post = None
for p in posts:
    if p.get('author') == username and (p.get('desc') == 'Time capsule test' or p.get('content') == 'Time capsule test'):
        tc_post = p
        break
if not tc_post:
    print('Could not find time-capsule post -> abort')
    sys.exit(1)
post_id = tc_post.get('id')

print('Time capsule post id:', post_id)

# Repeatedly tap until reveal reaches 100% or until max attempts
max_attempts = 30
revealed = 0
for i in range(max_attempts):
    resp = client.post(f'/api/posts/{post_id}/tap', headers=auth_header)
    data = resp.get_json() or {}
    print(f'TAP {i+1}', resp.status_code, data)
    if resp.status_code != 200:
        print('Tap failed (non-200) -> abort')
        sys.exit(1)
    pct = data.get('percent') or data.get('reveal_percent') or data.get('reveal_progress') or 0
    if pct >= 100:
        print('Fully revealed after', i+1, 'taps')
        revealed = 1
        break

if not revealed:
    print('Did not fully reveal within max attempts — check randomness or backend limits')

# Verify profile posts show updated reveal_progress for the user
resp = client.get(f'/api/profile/{username}/posts', headers=auth_header)
print('PROFILE_POSTS_AFTER_TAPS', resp.status_code)
pp = resp.get_json() or []
for p in pp:
    if p.get('id') == post_id:
        print('Post reveal_progress:', p.get('reveal_progress'))
        break

print('\nTime Capsule / Tap Tap E2E completed')
