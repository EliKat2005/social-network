from pymongo import MongoClient
from bson import json_util
import json

MONGO_URI = "mongodb://root:passwordV11@db:27017/social_network?authSource=admin"

def main():
    try:
        client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
        client.admin.command('ping')
        db = client.social_network
        users = list(db.users.find())
        print(json.dumps(json.loads(json_util.dumps(users)), indent=2, ensure_ascii=False))
    except Exception as e:
        print(f"ERROR: {e}")

if __name__ == '__main__':
    main()
