from flask import Flask, request, jsonify, render_template, session, redirect, url_for, flash
import os
import csv
import sqlite3

app = Flask(__name__)
BASE_DIR = os.path.dirname(__file__)
DB_PATH = os.path.join(BASE_DIR, "data.db")
DATA_PATH = os.path.join(BASE_DIR, "data", "ai_job_market_insights.csv")
INTERNSHIP_DATA_PATH = os.path.join(BASE_DIR, "data", "internship.csv")
# Set secret and admin password at import time so sessions work with the reloader
app.config.setdefault("SECRET_KEY", os.environ.get("FLASK_SECRET", "devkey123"))
app.config.setdefault("ADMIN_PASSWORD", os.environ.get("ADMIN_PASSWORD", "ravi@123"))
app.secret_key = app.config.get("SECRET_KEY")

# -----------------------------------------------------
# DATABASE HELPER
# -----------------------------------------------------
def execute(query, params=(), fetch=False):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    cur.execute(query, params)
    rows = cur.fetchall() if fetch else None
    conn.commit()
    conn.close()
    return rows


# -----------------------------------------------------
# CSV LOADERS (kept for tests and fallback to DB)
# -----------------------------------------------------
def load_jobs():
    # Loads jobs from CSV as list[dict]
    if os.path.exists(DATA_PATH):
        out = []
        with open(DATA_PATH, newline='', encoding='utf-8') as fh:
            reader = csv.DictReader(fh)
            for row in reader:
                out.append(row)
        return out
    return []


def load_internships():
    if os.path.exists(INTERNSHIP_DATA_PATH):
        out = []
        with open(INTERNSHIP_DATA_PATH, newline='', encoding='utf-8') as fh:
            reader = csv.DictReader(fh)
            for row in reader:
                out.append(row)
        return out
    return []


def load_courses():
    # Look for courses CSV in a few likely locations
    candidates = [
        os.path.join(BASE_DIR, "data", "coursea_data.csv"),
        os.path.join(BASE_DIR, "data", "courses.csv"),
        os.path.join(BASE_DIR, "data", "courses_export.csv"),
        os.path.join(BASE_DIR, "courses_export.csv"),
        os.path.join(BASE_DIR, "..", "courses_export.csv"),
    ]
    for p in candidates:
        if os.path.exists(p):
            out = []
            with open(p, newline='', encoding='utf-8') as fh:
                reader = csv.DictReader(fh)
                for row in reader:
                    out.append(row)
            return out
    return []


# Safe flash wrapper: some environments may not have sessions available
def safe_flash(message, category=None):
    try:
        if category:
            flash(message, category)
        else:
            flash(message)
    except RuntimeError:
        # sessions/flash not available in this environment; ignore
        pass

# -----------------------------------------------------
# INIT DATABASE
# -----------------------------------------------------
def init_db():
    # Courses Table
    execute("""
    CREATE TABLE IF NOT EXISTS courses (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT,
        category TEXT,
        price TEXT,
        link TEXT,
        image_url TEXT
    )
    """)

    # Jobs Table
    execute("""
    CREATE TABLE IF NOT EXISTS jobs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT,
        company TEXT,
        city TEXT,
        salary TEXT,
        description TEXT,
        logo_url TEXT,
        apply_url TEXT
    )
    """)

    # Internships Table
    execute("""
    CREATE TABLE IF NOT EXISTS internships (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        company TEXT,
        role TEXT,
        stipend TEXT,
        logo_url TEXT
    )
    """)

    # Seed DB from CSVs if tables are empty
    try:
        jobs_count = execute("SELECT COUNT(*) as c FROM jobs", fetch=True)[0]["c"]
    except Exception:
        jobs_count = 0
    if jobs_count == 0:
        jobs = load_jobs()
        for job in jobs:
            execute("INSERT INTO jobs (title, company, city, salary, description) VALUES (?, ?, ?, ?, ?)",
                    (job.get("Job_Title"), job.get("Company", ""), job.get("Location"), job.get("Salary_USD", ""), job.get("Industry", "")))

    try:
        interns_count = execute("SELECT COUNT(*) as c FROM internships", fetch=True)[0]["c"]
    except Exception:
        interns_count = 0
    if interns_count == 0:
        interns = load_internships()
        for intern in interns:
            execute("INSERT INTO internships (company, role, stipend) VALUES (?, ?, ?)",
                    (intern.get("Company Name"), intern.get("Job Role"), intern.get("Stipend")))

    # Seed courses from CSV if empty
    try:
        courses_count = execute("SELECT COUNT(*) as c FROM courses", fetch=True)[0]["c"]
    except Exception:
        courses_count = 0
    if courses_count == 0:
        courses = load_courses()
        for c in courses:
            # CSV may include id column; map expected fields
            title = c.get("title") or c.get("Title") or c.get("name") or ""
            category = c.get("category") or c.get("Category") or ""
            price = c.get("price") or c.get("Price") or ""
            link = c.get("link") or c.get("Link") or ""
            image_url = c.get("image_url") or c.get("image") or c.get("image_url") or ""
            execute("INSERT INTO courses (title, category, price, link, image_url) VALUES (?, ?, ?, ?, ?)",
                    (title, category, price, link, image_url))


# -----------------------------------------------------
# COURSES API (Used by your Filters + Compare + Wishlist)
# -----------------------------------------------------

@app.route("/api/courses", methods=["GET"])
def api_courses():
    rows = execute("SELECT * FROM courses", fetch=True)
    return jsonify([dict(r) for r in rows])


@app.route("/api/courses", methods=["POST"])
def api_add_course():
    d = request.json
    execute("""
        INSERT INTO courses (title, category, price, link, image_url)
        VALUES (?, ?, ?, ?, ?)
    """, (d["title"], d["category"], d["price"], d["link"], d.get("image_url", "")))
    return jsonify({"message": "Course added"}), 201


@app.route("/api/courses/<int:id>", methods=["PUT"])
def api_update_course(id):
    d = request.json
    execute("""
        UPDATE courses
        SET title=?, category=?, price=?, link=?, image_url=?
        WHERE id=?
    """, (d["title"], d["category"], d["price"], d["link"], d.get("image_url", ""), id))
    return jsonify({"message": "Course updated"})


@app.route("/api/courses/<int:id>", methods=["DELETE"])
def api_delete_course(id):
    execute("DELETE FROM courses WHERE id=?", (id,))
    return jsonify({"message": "Course deleted"})


# -----------------------------------------------------
# FRONTEND ROUTES
# -----------------------------------------------------

@app.route("/")
def home():
    return render_template("index.html")

@app.route("/courses")
def courses():
    rows = execute("SELECT * FROM courses", fetch=True)
    return render_template("courses.html", courses=[dict(r) for r in rows])

@app.route("/jobs")
def jobs():
    rows = execute("SELECT * FROM jobs", fetch=True)
    return render_template("jobs.html", jobs=[dict(r) for r in rows])

@app.route("/internships")
def internships():
    rows = execute("SELECT * FROM internships", fetch=True)
    return render_template("internships.html", internships=[dict(r) for r in rows])

@app.route("/resume-analyzer")
def resume_analyzer():
    return render_template("resume-analyzer.html")

@app.route("/resume-builder")
def resume_builder():
    return render_template("resume-builder.html")

@app.route("/career-predictor")
def career_predictor():
    return render_template("career-predictor.html")


# -----------------------------------------------------
# ADMIN PANEL (very small, session protected)
# -----------------------------------------------------
def admin_required(f):
    from functools import wraps
    @wraps(f)
    def wrapper(*args, **kwargs):
        from flask import request
        if request.cookies.get("admin") != "1":
            return redirect(url_for("admin_login"))
        return f(*args, **kwargs)
    return wrapper


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        password = request.form.get("password", "")
        if password == app.config.get("ADMIN_PASSWORD"):
            from flask import make_response
            resp = make_response(redirect(url_for("admin_index")))
            # set a simple admin cookie (httponly)
            resp.set_cookie("admin", "1", httponly=True)
            safe_flash("Logged in as admin", "success")
            return resp
        flash("Wrong password", "error")
    return render_template("admin/login.html")


@app.route("/admin/logout")
def admin_logout():
    from flask import make_response
    resp = make_response(redirect(url_for("admin_login")))
    resp.set_cookie("admin", "", expires=0)
    safe_flash("Logged out", "info")
    return resp


@app.route("/admin")
@admin_required
def admin_index():
    counts = {
        "courses": execute("SELECT COUNT(*) as c FROM courses", fetch=True)[0]["c"],
        "jobs": execute("SELECT COUNT(*) as c FROM jobs", fetch=True)[0]["c"],
        "internships": execute("SELECT COUNT(*) as c FROM internships", fetch=True)[0]["c"]
    }
    return render_template("admin/index.html", counts=counts)


# Simple CRUD helpers for courses and others
@app.route("/admin/courses")
@admin_required
def admin_courses():
    rows = execute("SELECT * FROM courses", fetch=True)
    return render_template(
        "admin/list.html",
        title="Courses",
        rows=[dict(r) for r in rows],
        add_url="admin_add_course",
        edit_url_base="admin_edit_course",
        delete_url_base="admin_delete_course"
    )


@app.route('/admin/export/<string:which>')
@admin_required
def admin_export(which):
    # allow exporting courses, jobs, internships as CSV
    mapping = {
        'courses': ('courses', ['id','title','category','price','link','image_url']),
        'jobs': ('jobs', ['id','title','company','city','salary','description','logo_url','apply_url']),
        'internships': ('internships', ['id','company','role','stipend','logo_url'])
    }
    if which not in mapping:
        safe_flash('Unknown export type', 'error')
        return redirect(url_for('admin_index'))
    table, cols = mapping[which]
    rows = execute(f"SELECT {','.join(cols)} FROM {table}", fetch=True)
    # build CSV
    from io import StringIO
    si = StringIO()
    writer = csv.writer(si)
    writer.writerow(cols)
    for r in rows:
        writer.writerow([r[c] for c in cols])
    output = si.getvalue()
    from flask import Response
    return Response(output, mimetype='text/csv', headers={
        'Content-Disposition': f'attachment; filename="{which}.csv"'
    })


@app.route("/admin/jobs")
@admin_required
def admin_jobs():
    rows = execute("SELECT * FROM jobs", fetch=True)
    return render_template(
        "admin/list.html",
        title="Jobs",
        rows=[dict(r) for r in rows],
        add_url="admin_add_job",
        edit_url_base="admin_edit_job",
        delete_url_base="admin_delete_job"
    )


@app.route("/admin/internships")
@admin_required
def admin_internships():
    rows = execute("SELECT * FROM internships", fetch=True)
    return render_template(
        "admin/list.html",
        title="Internships",
        rows=[dict(r) for r in rows],
        add_url="admin_add_intern",
        edit_url_base="admin_edit_intern",
        delete_url_base="admin_delete_intern"
    )


@app.route("/admin/courses/add", methods=["GET", "POST"])
@admin_required
def admin_add_course():
    if request.method == "POST":
        d = request.form
        execute("INSERT INTO courses (title, category, price, link, image_url) VALUES (?, ?, ?, ?, ?)",
                (d["title"], d["category"], d["price"], d["link"], d.get("image_url", "")))
        safe_flash("Course added", "success")
        return redirect(url_for("admin_courses"))
    return render_template("admin/form_course.html", title="Add Course", data={})


@app.route("/admin/jobs/add", methods=["GET", "POST"])
@admin_required
def admin_add_job():
    if request.method == "POST":
        d = request.form
        execute("INSERT INTO jobs (title, company, city, salary, description, logo_url, apply_url) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (d["title"], d.get("company"), d.get("city"), d.get("salary"), d.get("description"), d.get("logo_url"), d.get("apply_url")))
        safe_flash("Job added", "success")
        return redirect(url_for("admin_jobs"))
    return render_template("admin/form_job.html", title="Add Job", data={})


@app.route("/admin/courses/edit/<int:id>", methods=["GET", "POST"])
@admin_required
def admin_edit_course(id):
    if request.method == "POST":
        d = request.form
        execute("UPDATE courses SET title=?, category=?, price=?, link=?, image_url=? WHERE id=?",
                (d["title"], d["category"], d["price"], d["link"], d.get("image_url", ""), id))
        safe_flash("Course updated", "success")
        return redirect(url_for("admin_courses"))
    rows = execute("SELECT * FROM courses WHERE id=?", (id,), fetch=True)
    data = dict(rows[0]) if rows else {}
    return render_template("admin/form_course.html", title="Edit Course", data=data)


@app.route("/admin/jobs/edit/<int:id>", methods=["GET", "POST"])
@admin_required
def admin_edit_job(id):
    if request.method == "POST":
        d = request.form
        execute("UPDATE jobs SET title=?, company=?, city=?, salary=?, description=?, logo_url=?, apply_url=? WHERE id=?",
                (d["title"], d.get("company"), d.get("city"), d.get("salary"), d.get("description"), d.get("logo_url"), d.get("apply_url"), id))
        safe_flash("Job updated", "success")
        return redirect(url_for("admin_jobs"))
    rows = execute("SELECT * FROM jobs WHERE id=?", (id,), fetch=True)
    data = dict(rows[0]) if rows else {}
    return render_template("admin/form_job.html", title="Edit Job", data=data)


@app.route("/admin/courses/delete/<int:id>")
@admin_required
def admin_delete_course(id):
    execute("DELETE FROM courses WHERE id=?", (id,))
    safe_flash("Course removed", "info")
    return redirect(url_for("admin_courses"))


@app.route("/admin/jobs/delete/<int:id>")
@admin_required
def admin_delete_job(id):
    execute("DELETE FROM jobs WHERE id=?", (id,))
    safe_flash("Job removed", "info")
    return redirect(url_for("admin_jobs"))


@app.route("/admin/internships/add", methods=["GET", "POST"])
@admin_required
def admin_add_intern():
    if request.method == "POST":
        d = request.form
        execute("INSERT INTO internships (company, role, stipend, logo_url) VALUES (?, ?, ?, ?)",
                (d.get("company"), d.get("role"), d.get("stipend"), d.get("logo_url")))
        safe_flash("Internship added", "success")
        return redirect(url_for("admin_internships"))
    return render_template("admin/form_intern.html", title="Add Internship", data={})


@app.route("/admin/internships/edit/<int:id>", methods=["GET", "POST"])
@admin_required
def admin_edit_intern(id):
    if request.method == "POST":
        d = request.form
        execute("UPDATE internships SET company=?, role=?, stipend=?, logo_url=? WHERE id=?",
                (d.get("company"), d.get("role"), d.get("stipend"), d.get("logo_url"), id))
        safe_flash("Internship updated", "success")
        return redirect(url_for("admin_internships"))
    rows = execute("SELECT * FROM internships WHERE id=?", (id,), fetch=True)
    data = dict(rows[0]) if rows else {}
    return render_template("admin/form_intern.html", title="Edit Internship", data=data)


@app.route("/admin/internships/delete/<int:id>")
@admin_required
def admin_delete_intern(id):
    execute("DELETE FROM internships WHERE id=?", (id,))
    safe_flash("Internship removed", "info")
    return redirect(url_for("admin_internships"))



# -----------------------------------------------------
# START APP
# -----------------------------------------------------
if __name__ == "__main__":
    # init DB and set a secret key for the admin session
    init_db()
    app.config.setdefault("SECRET_KEY", os.environ.get("FLASK_SECRET", "devkey123"))
    # admin password environment variable is optional; default = ravi@123
    # To override, set the ADMIN_PASSWORD environment variable before starting the app.
    app.config.setdefault("ADMIN_PASSWORD", os.environ.get("ADMIN_PASSWORD", "ravi@123"))
    # Run without Flask debug reloader so module-level config is consistent
    app.run(host='127.0.0.1', debug=False)
