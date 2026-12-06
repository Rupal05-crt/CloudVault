import os
import sqlite3
import mimetypes
from dotenv import load_dotenv
from supabase import create_client
from flask import Flask , render_template, request, send_from_directory, redirect, url_for, flash,send_file
from werkzeug.security import generate_password_hash, check_password_hash
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.utils import secure_filename
from io import BytesIO

load_dotenv("supabase.env")

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")

supabase = create_client(SUPABASE_URL, SUPABASE_KEY)



app = Flask(__name__, template_folder="Templates")
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024

#error handler (large files)
@app.errorhandler(413)
def file_too_large(error):
    return "File too large! Maximum upload size is 16 MB.", 413

#datetime
from datetime import datetime

@app.template_filter("datetimeformat")
def datetimeformat(timestamp):
    return datetime.fromtimestamp(timestamp).strftime("%d-%m-%Y %I:%M %p")


app.config["SECRET_KEY"] = os.getenv("SECRET_KEY")

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "login"

def init_db():
    connection = sqlite3.connect("users.db")
    connection.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL
        )
    """)
    connection.commit()
    connection.close()

init_db()


def get_db_connection():
    connection = sqlite3.connect("users.db")
    connection.row_factory = sqlite3.Row
    return connection


class User(UserMixin):
    def __init__(self, id, username):
        self.id = id
        self.username = username

@login_manager.user_loader
def load_user(user_id):
    connection = get_db_connection()

    user_data = connection.execute(
        "SELECT * FROM users WHERE id = ?", (user_id,)
    ).fetchone()

    connection.close()

    if user_data:
        return User(user_data["id"], user_data["username"])

    return None


# Homepage: Display uploaded files
@app.route("/")
@login_required
def home():
    
    user_folder = f"user_{current_user.id}"
    files = []

    storage = supabase.storage.from_("cloudvault-files")
    cloud_files = storage.list(user_folder)

    for item in cloud_files:
        filename = item["name"]
        extension = os.path.splitext(filename)[1].lower()

        if extension == ".pdf":
            icon = "📕"
        elif extension in [".png", ".jpg", ".jpeg", ".gif", ".webp"]:
            icon = "🖼️"
        elif extension in [".doc", ".docx"]:
            icon = "📘"
        elif extension in [".xls", ".xlsx", ".csv"]:
            icon = "📗"
        elif extension in [".zip", ".rar"]:
            icon = "📦"
        else:
            icon = "📄"

        metadata = item.get("metadata") or {}
        file_size = metadata.get("size", 0)

        modified_time = item.get("updated_at") or item.get("created_at")
        modified_timestamp = datetime.fromisoformat(
            modified_time.replace("Z", "+00:00")
        ).timestamp() if modified_time else 0

        files.append({
            "name": filename,
            "size": round(file_size / 1024, 2),
            "date": modified_timestamp,
            "icon": icon
        })


    search_query = request.args.get("q", "").strip().lower()
    category = request.args.get("category", "all").lower()
    sort_by = request.args.get("sort", "newest")
    total_files = len(files)

    total_size_kb = sum(file["size"] for file in files)

    total_size_mb = round(total_size_kb / 1024, 2)

    storage_limit_mb = 1024

    storage_percentage = round(
        (total_size_mb / storage_limit_mb) * 100, 2
    )
    if search_query:
        files = [
            file for file in files
            if search_query in file["name"].lower()
    ]
# Filter files by category

    if category == "documents":
        files = [
            file for file in files
            if os.path.splitext(file["name"])[1].lower()
            in [".pdf", ".doc", ".docx", ".txt", ".xls", ".xlsx", ".csv", ".ppt", ".pptx"]
    ]

    elif category == "images":
        files = [
            file for file in files
            if os.path.splitext(file["name"])[1].lower()
            in [".png", ".jpg", ".jpeg", ".gif", ".webp"]
    ]

    elif category == "archives":
        files = [
            file for file in files
            if os.path.splitext(file["name"])[1].lower()
            in [".zip", ".rar", ".7z", ".tar"]
    ]

# Sort files

    if sort_by == "name_asc":
        files.sort(key=lambda file: file["name"].lower())

    elif sort_by == "name_desc":
        files.sort(key=lambda file: file["name"].lower(), reverse=True)

    elif sort_by == "oldest":
        files.sort(key=lambda file: file["date"])

    elif sort_by == "largest":
        files.sort(key=lambda file: file["size"], reverse=True)

    elif sort_by == "smallest":
        files.sort(key=lambda file: file["size"])

    else:
        files.sort(key=lambda file: file["date"], reverse=True)


    return render_template(
        "index.html",
        files=files,
        total_files=total_files,
        total_size_mb=total_size_mb,
        storage_limit_mb=storage_limit_mb,
        storage_percentage=storage_percentage,
        search_query=search_query,
        category=category,
        sort_by=sort_by
    )



#Registratiion route
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]

        hashed_password = generate_password_hash(password)

        connection = get_db_connection()

        try:
            connection.execute(
                "INSERT INTO users (username, password) VALUES (?, ?)",
                (username, hashed_password)
            )
            connection.commit()
            return "Registration successful!"

        except sqlite3.IntegrityError:
            return "Username already exists!"

        finally:
            connection.close()

    return render_template("register.html")

# Login route
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]

        connection = get_db_connection()

        user_data = connection.execute(
            "SELECT * FROM users WHERE username = ?",
            (username,)
        ).fetchone()

        connection.close()

        if user_data and check_password_hash(user_data["password"], password):
            user = User(user_data["id"], user_data["username"])
            login_user(user)

            return redirect(url_for("home"))

        return "Invalid username or password!"

    return render_template("login.html")


# Logout route
@app.route("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("login"))


# Upload files
@app.route("/upload", methods=["POST"])
@login_required
def upload():
    file = request.files.get("file")

    if not file or file.filename == "":
        flash("No file uploaded.", "error")
        return redirect(url_for("home"))

    filename = secure_filename(file.filename)

    if not filename:
        flash("Invalid filename!", "error")
        return redirect(url_for("home"))

    user_folder = f"user_{current_user.id}"

    # Get existing files from Supabase
    storage = supabase.storage.from_("cloudvault-files")
    existing_files = storage.list(user_folder)
    existing_names = [item["name"] for item in existing_files]

    # Handle duplicate filenames
    name, extension = os.path.splitext(filename)
    final_filename = filename
    counter = 1

    while final_filename in existing_names:
        final_filename = f"{name}_{counter}{extension}"
        counter += 1

    # Upload file to Supabase
    try:
        storage.upload(
            f"{user_folder}/{final_filename}",
            file.read(),
            file_options={
                "content-type": file.mimetype or "application/octet-stream"
            }
        )

        flash(f'"{final_filename}" uploaded successfully!', "success")

    except Exception as e:
        print("Supabase upload error:", e)
        flash("File upload failed. Please try again.", "error")

    return redirect(url_for("home"))


# Download files
@app.route("/download/<filename>")
@login_required
def download_file(filename):
    filename = secure_filename(filename)
    user_folder = f"user_{current_user.id}"

    try:
        storage = supabase.storage.from_("cloudvault-files")

        file_data = storage.download(
            f"{user_folder}/{filename}"
        )

        return send_file(
            BytesIO(file_data),
            as_attachment=True,
            download_name=filename
        )

    except Exception as e:
        print("Supabase download error:", e)
        flash("File could not be downloaded.", "error")
        return redirect(url_for("home"))




# Delete files
@app.route("/delete/<filename>", methods=["POST"])
@login_required
def delete_file(filename):
    filename = secure_filename(filename)
    user_folder = f"user_{current_user.id}"

    try:
        storage = supabase.storage.from_("cloudvault-files")

        storage.remove([f"{user_folder}/{filename}"])

        flash(f'"{filename}" deleted successfully!', "success")

    except Exception as e:
        print("Supabase delete error:", e)
        flash("File could not be deleted.", "error")

    return redirect(url_for("home"))



# Preview files
@app.route("/preview/<filename>")
@login_required
def preview_file(filename):
    filename = secure_filename(filename)
    user_folder = f"user_{current_user.id}"

    try:
        storage = supabase.storage.from_("cloudvault-files")

        file_data = storage.download(
            f"{user_folder}/{filename}"
        )

        return send_file(
            BytesIO(file_data),
            mimetype=mimetypes.guess_type(filename)[0] or "application/octet-stream",
            as_attachment=False,
            download_name=filename
        )

    except Exception as e:
        print("Supabase preview error:", e)
        flash("File preview unavailable.", "error")
        return redirect(url_for("home"))


# File details
@app.route("/details/<filename>")
@login_required
def file_details(filename):
    filename = secure_filename(filename)
    user_folder = f"user_{current_user.id}"

    try:
        storage = supabase.storage.from_("cloudvault-files")

        file_data = storage.download(
            f"{user_folder}/{filename}"
        )

        file_size = len(file_data)
        extension = os.path.splitext(filename)[1].lower()

        return render_template(
            "details.html",
            file_name=filename,
            file_type=extension if extension else "Unknown",
            file_size=round(file_size / 1024, 2),
            modified="Stored in Supabase"
        )

    except Exception as e:
        print("Supabase details error:", e)
        return "File not found!", 404

if __name__ == "__main__":
    app.run(debug=True)
