import json
import os
import sys
from datetime import datetime

def main():
    try:
        # Asegurar que el workspace root esté en sys.path
        sys.path.insert(0, os.getcwd())
        # Import app from project (this requires running in uv-managed env)
        from app import app
        client = app.test_client()
        resp = client.get('/health')
        print(f'status_code: {resp.status_code}')
        try:
            print(json.dumps(resp.get_json(), indent=2, ensure_ascii=False))
        except Exception:
            print(resp.data.decode())
    except Exception as e:
        print(f'ERROR: {e}')

if __name__ == '__main__':
    main()
