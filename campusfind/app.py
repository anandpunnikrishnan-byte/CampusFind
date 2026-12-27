"""
CampusFind - a lost & found website for college students.
Built with Flask + SQLite. Run with:  python app.py
"""
import os
import re
import sqlite3
import uuid
from datetime import date
from functools import wraps

from flask import (Flask, abort, flash, g, redirect, render_template,
                   request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

# ---------------------------------------------------------------- settings
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DATABASE = os.path.join(BASE_DIR, "campusfind.db")
UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "uploads")
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}

CATEGORIES = ["Phone & electronics", "Wallet & cards", "ID card", "Keys",
              "Bag", "Books & notes", "Clothing", "Bottle & lunch box",
              "Jewellery & watch", "Other"]

# Optional: only allow one college's emails, e.g. set ALLOWED_EMAIL_DOMAIN=yourcollege.edu
ALLOWED_EMAIL_DOMAIN = os.environ.get("ALLOWED_EMAIL_DOMAIN", "").strip().lower()

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-only-change-me")
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024  # 5 MB upload limit
os.makedirs(UPLOAD_FOLDER, exist_ok=True)


# ---------------------------------------------------------------- database
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(_error):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = sqlite3.connect(DATABASE)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            name          TEXT NOT NULL,
            email         TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            created_at    TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS items (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     INTEGER NOT NULL REFERENCES users(id),
            type        TEXT NOT NULL CHECK (type IN ('lost', 'found')),
            title       TEXT NOT NULL,
            description TEXT NOT NULL,
            category    TEXT NOT NULL,
            location    TEXT NOT NULL,
            item_date   TEXT NOT NULL,
            image       TEXT,
            status      TEXT NOT NULL DEFAULT 'open'
                        CHECK (status IN ('open', 'recovered')),
            created_at  TEXT DEFAULT CURRENT_TIMESTAMP
        );
    """)
    db.commit()
    db.close()


# ---------------------------------------------------------------- helpers
@app.before_request
def load_user():
    user_id = session.get("user_id")
    g.user = None
    if user_id is not None:
        g.user = get_db().execute(
            "SELECT id, name, email FROM users WHERE id = ?", (user_id,)
        ).fetchone()


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            flash("Please log in to continue.", "info")
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


def looks_like_image(file_storage):
    """Check the first bytes of the file, not just its name."""
    head = file_storage.stream.read(12)
    file_storage.stream.seek(0)
    return (head.startswith(b"\xff\xd8\xff")            # jpg
            or head.startswith(b"\x89PNG\r\n\x1a\n")    # png
            or head.startswith(b"GIF8")                 # gif
            or (head[:4] == b"RIFF" and head[8:12] == b"WEBP"))  # webp


def save_image(file_storage):
    """Validate and save an uploaded photo. Returns filename, None, or raises ValueError."""
    if not file_storage or not file_storage.filename:
        return None
    ext = file_storage.filename.rsplit(".", 1)[-1].lower()
    if "." not in file_storage.filename or ext not in ALLOWED_EXTENSIONS:
        raise ValueError("Photo must be a PNG, JPG, GIF or WEBP file.")
    if not looks_like_image(file_storage):
        raise ValueError("That file doesn't look like a real image.")
    filename = f"{uuid.uuid4().hex}.{ext}"
    file_storage.save(os.path.join(UPLOAD_FOLDER, filename))
    return filename


def delete_image(filename):
    if filename:
        path = os.path.join(UPLOAD_FOLDER, filename)
        if os.path.exists(path):
            os.remove(path)


def read_item_form():
    """Read and validate the post/edit form. Returns (data, error)."""
    data = {
        "type": request.form.get("type", ""),
        "title": request.form.get("title", "").strip(),
        "description": request.form.get("description", "").strip(),
        "category": request.form.get("category", ""),
        "location": request.form.get("location", "").strip(),
        "item_date": request.form.get("item_date", ""),
    }
    if data["type"] not in ("lost", "found"):
        return data, "Choose whether you lost or found the item."
    if not (3 <= len(data["title"]) <= 80):
        return data, "Title must be 3 to 80 characters."
    if not (10 <= len(data["description"]) <= 1000):
        return data, "Description must be 10 to 1000 characters."
    if data["category"] not in CATEGORIES:
        return data, "Pick a category."
    if not data["location"] or len(data["location"]) > 100:
        return data, "Tell us where it was lost or found (up to 100 characters)."
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", data["item_date"]):
        return data, "Pick a valid date."
    if data["item_date"] > date.today().isoformat():
        return data, "The date can't be in the future."
    return data, None


def get_own_item_or_404(item_id):
    item = get_db().execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
    if item is None:
        abort(404)
    if item["user_id"] != g.user["id"]:
        abort(403)
    return item


# ---------------------------------------------------------------- auth routes
@app.route("/register", methods=["GET", "POST"])
def register():
    if g.user:
        return redirect(url_for("index"))
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        error = None
        if not (2 <= len(name) <= 60):
            error = "Enter your name (2 to 60 characters)."
        elif not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            error = "Enter a valid email address."
        elif ALLOWED_EMAIL_DOMAIN and not email.endswith("@" + ALLOWED_EMAIL_DOMAIN):
            error = f"Use your college email (@{ALLOWED_EMAIL_DOMAIN})."
        elif len(password) < 8:
            error = "Password must be at least 8 characters."
        if error is None:
            try:
                db = get_db()
                db.execute(
                    "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
                    (name, email, generate_password_hash(password)))
                db.commit()
            except sqlite3.IntegrityError:
                error = "An account with this email already exists. Try logging in."
        if error is None:
            flash("Account created. Please log in.", "success")
            return redirect(url_for("login"))
        flash(error, "error")
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect(url_for("index"))
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = get_db().execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if user is None or not check_password_hash(user["password_hash"], password):
            flash("Email or password is incorrect.", "error")
        else:
            session.clear()
            session["user_id"] = user["id"]
            nxt = request.args.get("next", "")
            # only allow redirects inside our own site
            if nxt.startswith("/") and not nxt.startswith("//"):
                return redirect(nxt)
            return redirect(url_for("index"))
    return render_template("login.html")


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("index"))


# ---------------------------------------------------------------- item routes
@app.route("/")
def index():
    q = request.args.get("q", "").strip()
    kind = request.args.get("type", "")
    category = request.args.get("category", "")
    show_recovered = request.args.get("recovered") == "1"

    sql = ["SELECT items.*, users.name AS poster FROM items "
           "JOIN users ON users.id = items.user_id WHERE 1=1"]
    params = []
    if q:
        sql.append("AND (title LIKE ? OR description LIKE ? OR location LIKE ?)")
        params += [f"%{q}%"] * 3
    if kind in ("lost", "found"):
        sql.append("AND type = ?")
        params.append(kind)
    if category in CATEGORIES:
        sql.append("AND category = ?")
        params.append(category)
    if not show_recovered:
        sql.append("AND status = 'open'")
    sql.append("ORDER BY created_at DESC, id DESC")
    items = get_db().execute(" ".join(sql), params).fetchall()
    return render_template("index.html", items=items, q=q, kind=kind,
                           category=category, show_recovered=show_recovered,
                           categories=CATEGORIES)


@app.route("/post", methods=["GET", "POST"])
@login_required
def post_item():
    form = {"type": request.args.get("type", "lost")}
    if request.method == "POST":
        form, error = read_item_form()
        image = None
        if error is None:
            try:
                image = save_image(request.files.get("image"))
            except ValueError as e:
                error = str(e)
        if error is None:
            db = get_db()
            db.execute(
                """INSERT INTO items (user_id, type, title, description, category,
                                      location, item_date, image)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (g.user["id"], form["type"], form["title"], form["description"],
                 form["category"], form["location"], form["item_date"], image))
            db.commit()
            flash("Your post is live.", "success")
            return redirect(url_for("my_posts"))
        flash(error, "error")
    return render_template("post.html", form=form, categories=CATEGORIES,
                           today=date.today().isoformat(), editing=False)


@app.route("/item/<int:item_id>")
def item_detail(item_id):
    item = get_db().execute(
        """SELECT items.*, users.name AS poster, users.email AS poster_email
           FROM items JOIN users ON users.id = items.user_id WHERE items.id = ?""",
        (item_id,)).fetchone()
    if item is None:
        abort(404)
    return render_template("item.html", item=item)


@app.route("/item/<int:item_id>/edit", methods=["GET", "POST"])
@login_required
def edit_item(item_id):
    item = get_own_item_or_404(item_id)
    form = dict(item)
    if request.method == "POST":
        form, error = read_item_form()
        new_image = None
        if error is None:
            try:
                new_image = save_image(request.files.get("image"))
            except ValueError as e:
                error = str(e)
        if error is None:
            db = get_db()
            image = new_image or item["image"]
            db.execute(
                """UPDATE items SET type=?, title=?, description=?, category=?,
                                    location=?, item_date=?, image=? WHERE id=?""",
                (form["type"], form["title"], form["description"], form["category"],
                 form["location"], form["item_date"], image, item_id))
            db.commit()
            if new_image:
                delete_image(item["image"])
            flash("Changes saved.", "success")
            return redirect(url_for("my_posts"))
        flash(error, "error")
    return render_template("post.html", form=form, categories=CATEGORIES,
                           today=date.today().isoformat(), editing=True, item=item)


@app.route("/item/<int:item_id>/recovered", methods=["POST"])
@login_required
def mark_recovered(item_id):
    item = get_own_item_or_404(item_id)
    new_status = "open" if item["status"] == "recovered" else "recovered"
    db = get_db()
    db.execute("UPDATE items SET status = ? WHERE id = ?", (new_status, item_id))
    db.commit()
    flash("Marked as recovered. Glad it found its way back." if new_status == "recovered"
          else "Post reopened.", "success")
    return redirect(url_for("my_posts"))


@app.route("/item/<int:item_id>/delete", methods=["POST"])
@login_required
def delete_item(item_id):
    item = get_own_item_or_404(item_id)
    db = get_db()
    db.execute("DELETE FROM items WHERE id = ?", (item_id,))
    db.commit()
    delete_image(item["image"])
    flash("Post deleted.", "info")
    return redirect(url_for("my_posts"))


@app.route("/my-posts")
@login_required
def my_posts():
    items = get_db().execute(
        "SELECT * FROM items WHERE user_id = ? ORDER BY created_at DESC, id DESC",
        (g.user["id"],)).fetchall()
    return render_template("my_posts.html", items=items)


# ---------------------------------------------------------------- errors
@app.errorhandler(403)
def forbidden(_e):
    return render_template("error.html", code=403,
                           message="That post belongs to someone else."), 403


@app.errorhandler(404)
def not_found(_e):
    return render_template("error.html", code=404,
                           message="We couldn't find that page."), 404


@app.errorhandler(413)
def too_large(_e):
    flash("That photo is too large. The limit is 5 MB.", "error")
    return redirect(request.referrer or url_for("index"))


init_db()

if __name__ == "__main__":
    app.run(debug=True)
