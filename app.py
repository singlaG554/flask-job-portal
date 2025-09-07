from flask import Flask, render_template, request, redirect, url_for, flash
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash 
# werkzeug.security is used for password hashing

app = Flask(__name__)
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///job_portal.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SECRET_KEY"] = "dev" #used to sessions and flash messages

db = SQLAlchemy(app)
login_manager = LoginManager(app) # ties flask login into my app
login_manager.login_view = "login" # if user isn't logged in, flask login redirects them to login-view


# ---------------- MODELS ----------------
# UserMixin adds helper properties & methods used by Flask-Login such as:
# is_authenticated, is_active, is_anonymous, get_id() (get_id returns id by default).
class User(UserMixin, db.Model): # stores users(job seekers, employees, admins)
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(128), nullable=False)
    role = db.Column(db.String(20), nullable=False)  # seeker, employer, admin

    def set_password(self, password):
        self.password_hash = generate_password_hash(password) #stores passwords in hash form, rather than plain text

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Job(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(120), nullable=False)
    description = db.Column(db.Text, nullable=False)
    salary = db.Column(db.String(50))
    location = db.Column(db.String(120))
    company = db.Column(db.String(120))
    category = db.Column(db.String(80))
    posted_by = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False) # foreign key refers to the id of user(employer) that posts the job
    employer = db.relationship("User", backref="jobs", foreign_keys=[posted_by])


class Application(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    job_id = db.Column(db.Integer, db.ForeignKey("job.id")) # foreign key refers to job id for which user(seeker) is applying
    seeker_id = db.Column(db.Integer, db.ForeignKey("user.id")) # foreign key refers to the id given to particular user(seeker) by the database
    status = db.Column(db.String(20), default="applied")
    job = db.relationship("Job", backref="applications")
    seeker = db.relationship("User", backref="applications", foreign_keys=[seeker_id])


@login_manager.user_loader
def load_user(user_id): # loads user from db using their session id
    return User.query.get(int(user_id))


with app.app_context():
    db.create_all()


# ---------------- ROUTES ----------------
@app.route("/")# home page
def index():
    # "request.args.get()"reads query string parameter q (e.g. / ?q=python), location, company, category;
    # default "" if missing; 
    # .strip() removes leading/trailing whitespace.
    q = request.args.get("q", "").strip()
    location = request.args.get("location", "").strip()
    company = request.args.get("company", "").strip()
    category = request.args.get("category", "").strip()

    jobs_query = Job.query # db request to "Jobs" model
    if q:
        like = f"%{q}%"
        jobs_query = jobs_query.filter((Job.title.ilike(like)) | (Job.description.ilike(like)))
        # ilike is the case-insensitive filter
    if location:
        jobs_query = jobs_query.filter(Job.location.ilike(f"%{location}%"))
    if company:
        jobs_query = jobs_query.filter(Job.company.ilike(f"%{company}%"))
    if category:
        jobs_query = jobs_query.filter(Job.category.ilike(f"%{category}%"))

    # listing jobs as per rquirements specified by user(in descending order ie newest first)
    jobs = jobs_query.order_by(Job.id.desc()).all()
    return render_template("index.html", jobs=jobs, q=q, location=location, company=company, category=category)


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form["username"]
        email = request.form["email"]
        password = request.form["password"]
        role = request.form["role"]
        # checks whether email is already registered or not
        if User.query.filter_by(email=email).first():
            flash("Email already registered.", "error")
            return redirect(url_for("register"))
        user = User(username=username, email=email, role=role)
        user.set_password(password) # hashes the password entered by user
        db.session.add(user) # adds new user to the databse
        db.session.commit()
        flash("Registered successfully. Please login.", "success")
        return redirect(url_for("login"))
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]
        user = User.query.filter_by(email=email).first() # looks for user with given mail : .first() returns first matching user
        if user and user.check_password(password): # checks for valid user email and pswd
            login_user(user)
            flash("Logged in!", "success")
            return redirect(url_for("index"))
        flash("Invalid credentials", "error")
    return render_template("login.html")


@app.route("/logout")
@login_required # decorator from flask_login : Ensures that only logged in users can access this route
def logout():
    logout_user() # flask_login function it ...
    # clears the session for the current user (removes their authentication info).
    # After this, Flask no longer knows the user is logged in.
    flash("Logged out.", "info") # flash message
    return redirect(url_for("index")) # url for index.html


def employer_required():
    return current_user.is_authenticated and current_user.role == "employer"


@app.route("/jobs/new", methods=["GET", "POST"])
@login_required
def new_job():
    if not employer_required():
        flash("Only employers can post jobs.", "error")
        return redirect(url_for("index"))

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        salary = request.form.get("salary", "").strip()
        location = request.form.get("location", "").strip()
        company = request.form.get("company", "").strip()
        category = request.form.get("category", "").strip()

        if not title or not description:
            flash("Title and description required.", "error")
            return redirect(url_for("new_job"))

        job = Job(title=title, description=description, salary=salary,
                  location=location, company=company, category=category, posted_by=current_user.id)
        db.session.add(job)
        db.session.commit()
        flash("Job posted!", "success")
        return redirect(url_for("index"))

    return render_template("new_job.html")


@app.route("/jobs/my")
@login_required
def my_jobs():
    if not employer_required():
        flash("Employers only.", "error")
        return redirect(url_for("index"))
    jobs = Job.query.filter_by(posted_by=current_user.id).all() # fetches all jobs popsted by the user(employer) logged in
    return render_template("my_jobs.html", jobs=jobs)


@app.route("/jobs/<int:job_id>")
def job_detail(job_id):
    job = Job.query.get_or_404(job_id)  #"get_or_404()" fetches job by id or shows error 404 if not found
    return render_template("job_detail.html", job=job)


@app.route("/jobs/<int:job_id>/apply", methods=["POST"])
@login_required
# only job seekers can apply
# prevents duplicate applications
# saves application and flashes success message
def apply_job(job_id):
    job = Job.query.get_or_404(job_id)
    if current_user.role != "seeker":
        flash("Only job seekers can apply.", "error")
        return redirect(url_for("job_detail", job_id=job.id))

    existing = Application.query.filter_by(job_id=job.id, seeker_id=current_user.id).first()
    if existing: # checks whether already applied or not
        flash("Already applied.", "info")
    else:
        appn = Application(job=job, seeker=current_user)
        db.session.add(appn)
        db.session.commit()
        flash("Application submitted!", "success")
    return redirect(url_for("job_detail", job_id=job.id))


@app.route("/admin/applications")
@login_required
def admin_applications():
    if current_user.role != "admin":
        flash("Admins only.", "error")
        return redirect(url_for("index"))
    applications = Application.query.order_by(Application.id.desc()).all()
    return render_template("admin_applications.html", applications=applications)


if __name__ == "__main__":
    app.run(debug=True)
