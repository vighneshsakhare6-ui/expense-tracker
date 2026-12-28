import os
from datetime import datetime
from dotenv import load_dotenv
from flask import Flask, render_template, redirect, url_for, flash, request
from flask_migrate import Migrate
from flask_login import (
    LoginManager,
    login_user,
    logout_user,
    login_required,
    current_user,
)
from itsdangerous import URLSafeTimedSerializer, SignatureExpired, BadSignature
from werkzeug.security import generate_password_hash, check_password_hash
from models import db, User, Expense
from forms import (
    RegisterForm,
    LoginForm,
    ExpenseForm,
    ForgotPasswordForm,
    ResetPasswordForm,
)
from analytics import get_expense_summary

load_dotenv()

app = Flask(__name__)

# Secret key & database config (reads from environment in production)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-secret-key-change-in-production")
database_url = os.environ.get("DATABASE_URL", "sqlite:///expenses.db")
if database_url.startswith("postgres://"):
    database_url = database_url.replace("postgres://", "postgresql://", 1)
app.config["SQLALCHEMY_DATABASE_URI"] = database_url
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

# Connect database, migrations, and Flask-Login
db.init_app(app)
migrate = Migrate(app, db)

serializer = URLSafeTimedSerializer(app.config["SECRET_KEY"])

login_manager = LoginManager(app)
login_manager.login_view = "login"
login_manager.login_message_category = "info"

@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))

# Ensure tables exist automatically on fresh deployments
with app.app_context():
    db.create_all()

@app.route("/")
def home():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))
    return (
        '<h1>Personal Expense Tracker</h1>'
        '<p><a href="/login">Log In</a> | <a href="/register">Create an account</a></p>'
    )

@app.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    form = RegisterForm()
    if form.validate_on_submit():
        existing_user = User.query.filter(
            (User.username == form.username.data) | (User.email == form.email.data)
        ).first()

        if existing_user:
            flash("Username or email already exists. Please choose another.", "danger")
            return redirect(url_for("register"))

        try:
            hashed_password = generate_password_hash(form.password.data)
            new_user = User(
                username=form.username.data,
                email=form.email.data,
                password_hash=hashed_password,
            )
            db.session.add(new_user)
            db.session.commit()
            flash("Account created successfully! Please log in.", "success")
            return redirect(url_for("login"))
        except Exception:
            db.session.rollback()
            flash("Could not create account. Please try again.", "danger")

    return render_template("register.html", form=form)

@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data).first()
        if user and check_password_hash(user.password_hash, form.password.data):
            login_user(user)
            flash("Logged in successfully!", "success")
            return redirect(url_for("dashboard"))
        else:
            flash("Invalid email or password.", "danger")

    return render_template("login.html", form=form)

@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    form = ForgotPasswordForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data).first()
        if user:
            token = serializer.dumps(user.email, salt="password-reset")
            reset_url = url_for("reset_password", token=token, _external=True)
            print("\n" + "=" * 50)
            print("PASSWORD RESET LINK (valid 30 min):")
            print(reset_url)
            print("=" * 50 + "\n")

        flash("If an account with that email exists, a reset link has been generated (check server logs in demo mode).", "info")
        return redirect(url_for("login"))

    return render_template("forgot_password.html", form=form)

@app.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token):
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    try:
        email = serializer.loads(token, salt="password-reset", max_age=1800)
    except SignatureExpired:
        flash("That reset link has expired. Please request a new one.", "warning")
        return redirect(url_for("forgot_password"))
    except BadSignature:
        flash("Invalid reset link.", "danger")
        return redirect(url_for("forgot_password"))

    user = User.query.filter_by(email=email).first_or_404()
    form = ResetPasswordForm()
    if form.validate_on_submit():
        try:
            user.password_hash = generate_password_hash(form.password.data)
            db.session.commit()
            flash("Your password has been updated! You can now log in.", "success")
            return redirect(url_for("login"))
        except Exception:
            db.session.rollback()
            flash("Could not reset password. Please try again.", "danger")

    return render_template("reset_password.html", form=form)

@app.route("/logout")
@login_required
def logout():
    logout_user()
    flash("You have been logged out.", "info")
    return redirect(url_for("login"))

@app.route("/dashboard", methods=["GET", "POST"])
@login_required
def dashboard():
    form = ExpenseForm()
    if form.validate_on_submit():
        try:
            new_expense = Expense(
                title=form.title.data,
                amount=form.amount.data,
                category=form.category.data,
                date=form.date.data,
                user_id=current_user.id,
            )
            db.session.add(new_expense)
            db.session.commit()
            flash("Expense added!", "success")
            return redirect(url_for("dashboard"))
        except Exception:
            db.session.rollback()
            flash("Could not save expense. Please try again.", "danger")

    all_expenses = Expense.query.filter_by(user_id=current_user.id).all()
    summary = get_expense_summary(all_expenses)

    return render_template("dashboard.html", form=form, summary=summary)

@app.route("/expenses")
@login_required
def expenses():
    selected_category = request.args.get("category", "")
    start_date = request.args.get("start_date", "")
    end_date = request.args.get("end_date", "")
    sort_by = request.args.get("sort", "date_desc")

    query = Expense.query.filter_by(user_id=current_user.id)

    if selected_category:
        query = query.filter_by(category=selected_category)

    if start_date:
        try:
            start_obj = datetime.strptime(start_date, "%Y-%m-%d").date()
            query = query.filter(Expense.date >= start_obj)
        except ValueError:
            pass

    if end_date:
        try:
            end_obj = datetime.strptime(end_date, "%Y-%m-%d").date()
            query = query.filter(Expense.date <= end_obj)
        except ValueError:
            pass

    if sort_by == "date_asc":
        query = query.order_by(Expense.date.asc(), Expense.id.asc())
    elif sort_by == "amount_desc":
        query = query.order_by(Expense.amount.desc())
    elif sort_by == "amount_asc":
        query = query.order_by(Expense.amount.asc())
    else:
        query = query.order_by(Expense.date.desc(), Expense.id.desc())

    expense_list = query.all()

    return render_template(
        "expenses.html",
        expenses=expense_list,
        selected_category=selected_category,
        start_date=start_date,
        end_date=end_date,
        sort_by=sort_by,
    )

@app.route("/edit/<int:expense_id>", methods=["GET", "POST"])
@login_required
def edit_expense(expense_id):
    expense = Expense.query.filter_by(
        id=expense_id, user_id=current_user.id
    ).first_or_404()

    form = ExpenseForm(obj=expense)
    if form.validate_on_submit():
        try:
            expense.title = form.title.data
            expense.amount = form.amount.data
            expense.category = form.category.data
            expense.date = form.date.data
            db.session.commit()
            flash("Expense updated!", "success")
            return redirect(url_for("expenses"))
        except Exception:
            db.session.rollback()
            flash("Could not update expense. Please try again.", "danger")

    return render_template("edit_expense.html", form=form, expense=expense)

@app.route("/delete/<int:expense_id>", methods=["POST"])
@login_required
def delete_expense(expense_id):
    expense = Expense.query.filter_by(
        id=expense_id, user_id=current_user.id
    ).first_or_404()

    try:
        db.session.delete(expense)
        db.session.commit()
        flash("Expense deleted.", "info")
    except Exception:
        db.session.rollback()
        flash("Could not delete expense. Please try again.", "danger")

    return redirect(url_for("expenses"))

@app.errorhandler(404)
def not_found(error):
    return (
        '<h2>404 - Page Not Found</h2><p><a href="/dashboard">Back to Dashboard</a></p>',
        404,
    )

@app.errorhandler(500)
def server_error(error):
    db.session.rollback()
    return (
        '<h2>500 - Something went wrong</h2><p><a href="/dashboard">Back to Dashboard</a></p>',
        500,
    )

if __name__ == "__main__":
    debug_mode = os.environ.get("FLASK_DEBUG", "0") == "1"
    app.run(debug=debug_mode)