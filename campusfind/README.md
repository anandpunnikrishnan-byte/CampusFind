# CampusFind

A lost-and-found website for college students. Students sign up, post items they
**lost** or **found** (with a photo), search the listings, and contact each other
to get things back to their owners.

## Features
- Email + password signup and login (required to post or contact)
- Post a lost or found item with title, description, category, location, date and photo
- Browse, search and filter by lost/found and category
- Item page with a contact button (only for logged-in users)
- "My posts" page: edit, delete, and mark as recovered

## Tech stack
- Python 3 + Flask
- SQLite (built into Python, no setup)
- HTML, CSS, Jinja2 templates (no JavaScript framework)

## Security basics included
- Passwords hashed with Werkzeug (never stored in plain text)
- Only the owner of a post can edit, delete or mark it recovered
- Uploads: 5 MB limit, allowed extensions, real image-header check, random filenames
- Parameterised SQL queries (protects against SQL injection)
- Jinja auto-escaping (protects against XSS)
- Open-redirect protection on login

## Run it locally
```bash
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
python app.py
```
Open http://127.0.0.1:5000

### Optional settings (environment variables)
| Variable | Purpose |
|---|---|
| `SECRET_KEY` | Signs login cookies. Set a long random value in production. |
| `ALLOWED_EMAIL_DOMAIN` | e.g. `yourcollege.edu` to accept only college emails. |

## Project structure
```
app.py            all routes and database code
templates/        HTML pages (Jinja2)
static/style.css  styling
static/uploads/   uploaded photos
campusfind.db     SQLite database (created automatically)
```

## Ideas for next steps
- Email verification and password reset
- Claim-verification questions
- Auto-match suggestions between lost and found posts
- Admin page to remove spam
- Deploy with Gunicorn on Render or Railway (use Cloudinary for photos there, since free hosts erase local files)
