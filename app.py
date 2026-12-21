import os
import cloudinary
import cloudinary.uploader
import psycopg2
from psycopg2.extras import RealDictCursor
from flask import Flask, jsonify, request
from flask_cors import CORS

app = Flask(__name__)
CORS(app)

cloudinary.config(
    cloud_name=os.environ.get('CLOUDINARY_CLOUD_NAME'),
    api_key=os.environ.get('CLOUDINARY_API_KEY'),
    api_secret=os.environ.get('CLOUDINARY_API_SECRET')
)

DATABASE_URL = os.environ.get('DATABASE_URL')


def get_db():
    return psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor)


def init_db():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS businesses (
            id                      SERIAL PRIMARY KEY,
            name                    TEXT NOT NULL,
            category                TEXT NOT NULL,
            location                TEXT NOT NULL,
            description             TEXT,
            whatsapp                TEXT,
            image_url               TEXT,
            public_id               TEXT,
            trial_started_at        TIMESTAMP DEFAULT NOW(),
            subscription_status     TEXT DEFAULT 'trial',
            subscription_expires_at TIMESTAMP DEFAULT (NOW() + INTERVAL '30 days'),
            views                   INTEGER DEFAULT 0,
            whatsapp_taps           INTEGER DEFAULT 0,
            role                    TEXT DEFAULT 'business',
            is_billboard            BOOLEAN DEFAULT false,
            media_type              TEXT DEFAULT 'image',
            owner_email             TEXT,
            audio_url               TEXT
        )
    """)
    cur.execute("ALTER TABLE businesses ADD COLUMN IF NOT EXISTS audio_url TEXT")
    cur.execute("ALTER TABLE businesses ADD COLUMN IF NOT EXISTS whatsapp_taps INTEGER DEFAULT 0")
    conn.commit()
    cur.close()
    conn.close()


@app.route("/")
def home():
    return "Bantaba API is running"


@app.route("/businesses")
def get_businesses():
    limit = request.args.get('limit', default=50, type=int)
    offset = request.args.get('offset', default=0, type=int)

    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        SELECT * FROM businesses
        WHERE subscription_status IN ('trial', 'active')
        ORDER BY is_billboard DESC, id DESC
        LIMIT %s OFFSET %s
    """, (limit, offset))
    businesses = cur.fetchall()
    cur.close()
    conn.close()
    return jsonify([dict(b) for b in businesses])


@app.route("/add-business", methods=["POST"])
def add_business():
    name        = request.form.get('name')
    category    = request.form.get('category')
    location    = request.form.get('location')
    description = request.form.get('description', '')
    whatsapp    = request.form.get('whatsapp', '')
    role        = request.form.get('role', 'business')
    owner_email = request.form.get('owner_email', '')
    files       = request.files.getlist('file')
    audio_file  = request.files.get('audio')

    if not name or not category or not location:
        return jsonify({"error": "Name, category and location required"}), 400

    image_urls = []
    public_ids = []
    media_type = 'image'

    for file in files:
        if file:
            filename = file.filename.lower()
            is_video = filename.endswith(('.mp4', '.mov', '.avi', '.mkv', '.webm'))
            resource_type = 'video' if is_video else 'image'
            media_type = resource_type

            upload_params = {
                "folder": "bantaba",
                "resource_type": resource_type,
            }
            if is_video:
                upload_params["transformation"] = [{"width": 720, "crop": "limit"}]

            result = cloudinary.uploader.upload(file, **upload_params)
            image_urls.append(result.get('secure_url'))
            public_ids.append(result.get('public_id'))

    audio_url = None
    if audio_file and audio_file.filename:
        audio_result = cloudinary.uploader.upload(
            audio_file,
            folder="bantaba/audio",
            resource_type="video",
        )
        audio_url = audio_result.get('secure_url')

    final_image_url = ",".join(image_urls) if image_urls else None
    final_public_id = ",".join(public_ids) if public_ids else None

    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """INSERT INTO businesses
           (name, category, location, description, whatsapp, image_url, public_id,
            role, media_type, owner_email, audio_url)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
        (name, category, location, description, whatsapp, final_image_url, final_public_id,
         role, media_type, owner_email, audio_url)
    )
    conn.commit()
    cur.close()
    conn.close()

    return jsonify({"message": "Business added"}), 201


@app.route("/upload-avatar", methods=["POST"])
def upload_avatar():
    file = request.files.get('file')
    if not file:
        return jsonify({"error": "No file provided"}), 400
    result = cloudinary.uploader.upload(
        file, folder="bantaba/avatars", resource_type="image"
    )
    return jsonify({
        "url": result.get('secure_url'),
        "public_id": result.get('public_id'),
    }), 200


@app.route("/view/<int:business_id>", methods=["POST"])
def increment_view(business_id):
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "UPDATE businesses SET views = COALESCE(views, 0) + 1 WHERE id = %s",
        (business_id,)
    )
    conn.commit()
    cur.close()
    conn.close()
    return jsonify({"message": "ok"}), 200


@app.route("/tap-whatsapp/<int:business_id>", methods=["POST"])
def tap_whatsapp(business_id):
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "UPDATE businesses SET whatsapp_taps = COALESCE(whatsapp_taps, 0) + 1 WHERE id = %s",
        (business_id,)
    )
    conn.commit()
    cur.close()
    conn.close()
    return jsonify({"message": "ok"}), 200


init_db()

if __name__ == "__main__":
    app.run(debug=True)
