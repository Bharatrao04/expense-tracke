import calendar  # noqa: F401  (kept for future month helpers)
import csv
import io
import os
import random
import secrets
from datetime import date, datetime, timedelta
from itertools import groupby

from flask import (Flask, Response, flash, redirect, render_template,
                   request, url_for)
from flask_login import (LoginManager, UserMixin, current_user, login_required,
                         login_user, logout_user)
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import func
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-secret-change-me")
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["REMEMBER_COOKIE_SAMESITE"] = "Lax"

# SQLite on your laptop, PostgreSQL on the server (set DATABASE_URL there)
db_url = os.environ.get("DATABASE_URL", "sqlite:///expenses.db")
if db_url.startswith("postgres://"):
    db_url = db_url.replace("postgres://", "postgresql+psycopg://", 1)
elif db_url.startswith("postgresql://"):
    db_url = db_url.replace("postgresql://", "postgresql+psycopg://", 1)
app.config["SQLALCHEMY_DATABASE_URI"] = db_url

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = "login"

# category -> colour used in chips, the spending ribbon and the list
CATEGORIES = {
    "Food": "#E8590C",
    "Travel": "#1C7ED6",
    "Rent": "#7048E8",
    "Shopping": "#D6336C",
    "Bills": "#0C8599",
    "Health": "#2F9E44",
    "Entertainment": "#F59F00",
    "Other": "#868E96",
}


# ---------- Models ----------
class User(UserMixin, db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    is_demo = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Expense(db.Model):
    __tablename__ = "expenses"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"),
                        index=True, nullable=False)
    title = db.Column(db.String(100), nullable=False)
    amount = db.Column(db.Numeric(10, 2), nullable=False)
    category = db.Column(db.String(30), nullable=False)
    spent_on = db.Column(db.Date, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


# ---------- Helpers ----------
def inr(value, decimals=None):
    """Format a number in Indian style: 123456 -> ₹1,23,456."""
    n = float(value or 0)
    negative = n < 0
    n = abs(n)
    if decimals is None:
        decimals = 0 if abs(n - round(n)) < 0.005 else 2
    whole, _, frac = f"{n:.{decimals}f}".partition(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        whole = ",".join(parts + [tail])
    text = "₹" + whole + ("." + frac if frac else "")
    return "-" + text if negative else text


app.jinja_env.filters["inr"] = inr


def month_range(month_str):
    """'2026-12' -> (2026-12-01, 2027-01-01). Falls back to the current month."""
    try:
        start = datetime.strptime(month_str, "%Y-%m").date()
    except (ValueError, TypeError):
        today = date.today()
        start = date(today.year, today.month, 1)
    if start.month == 12:
        end = date(start.year + 1, 1, 1)
    else:
        end = date(start.year, start.month + 1, 1)
    return start, end


def day_label(d, today):
    if d == today:
        return "Today"
    if d == today - timedelta(days=1):
        return "Yesterday"
    return d.strftime("%a, %d %b")


def csv_safe(text):
    """Stop spreadsheet apps from running a title like '=SUM(...)' as a formula."""
    return "'" + text if text[:1] in ("=", "+", "-", "@") else text


# ---------- Auth ----------
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if "@" not in email or len(email) > 120:
            flash("Enter a valid email address.", "error")
        elif len(password) < 6:
            flash("Use a password with at least 6 characters.", "error")
        elif User.query.filter_by(email=email).first():
            flash("That email already has an account. Try logging in.", "error")
        else:
            user = User(email=email,
                        password_hash=generate_password_hash(password))
            db.session.add(user)
            db.session.commit()
            login_user(user)
            return redirect(url_for("dashboard"))
    return render_template("auth.html", mode="register")


@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = User.query.filter_by(email=email).first()
        if user and check_password_hash(user.password_hash, password):
            login_user(user)
            return redirect(url_for("dashboard"))
        flash("That email and password don't match. Check them and try again.",
              "error")
    return render_template("auth.html", mode="login")


@app.route("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("login"))


# ---------- Demo account (so visitors can try it without signing up) ----------
SAMPLE = [
    ("Chai and samosa", 20, 60, "Food"),
    ("Canteen lunch", 60, 140, "Food"),
    ("Swiggy dinner", 180, 420, "Food"),
    ("Metro card recharge", 100, 300, "Travel"),
    ("Auto to college", 40, 120, "Travel"),
    ("Notebooks and pens", 80, 250, "Shopping"),
    ("T-shirt", 399, 899, "Shopping"),
    ("Mobile recharge", 199, 299, "Bills"),
    ("Pharmacy", 60, 350, "Health"),
    ("Movie tickets", 200, 450, "Entertainment"),
    ("Spotify", 59, 119, "Entertainment"),
]


@app.route("/demo", methods=["POST"])
def demo():
    # tidy up demo accounts older than 2 days
    cutoff = datetime.utcnow() - timedelta(days=2)
    for old in User.query.filter(User.is_demo.is_(True),
                                 User.created_at < cutoff).all():
        Expense.query.filter_by(user_id=old.id).delete()
        db.session.delete(old)

    user = User(email=f"demo-{secrets.token_hex(4)}@demo.local",
                password_hash=generate_password_hash(secrets.token_hex(8)),
                is_demo=True)
    db.session.add(user)
    db.session.flush()  # gives user.id

    rng = random.Random()
    today = date.today()
    first_of_this_month = date(today.year, today.month, 1)
    day = (first_of_this_month - timedelta(days=1)).replace(day=1)  # last month
    while day <= today:
        if day.day == 1:
            db.session.add(Expense(user_id=user.id, title="Hostel mess fee",
                                   amount=3500, category="Rent", spent_on=day))
        for _ in range(rng.choice([0, 1, 1, 2, 2, 3])):
            title, low, high, category = rng.choice(SAMPLE)
            amount = max(5, round(rng.uniform(low, high) / 5) * 5)
            db.session.add(Expense(user_id=user.id, title=title, amount=amount,
                                   category=category, spent_on=day))
        day += timedelta(days=1)

    db.session.commit()
    login_user(user)
    return redirect(url_for("dashboard"))


# ---------- Expenses ----------
@app.route("/")
@login_required
def dashboard():
    today = date.today()
    start, end = month_range(request.args.get("month"))
    uid = current_user.id
    in_month = [Expense.user_id == uid, Expense.spent_on >= start,
                Expense.spent_on < end]

    expenses = (Expense.query.filter(*in_month)
                .order_by(Expense.spent_on.desc(), Expense.id.desc()).all())

    # SQL: SELECT category, SUM(amount) ... GROUP BY category ORDER BY SUM DESC
    cat_rows = (db.session.query(Expense.category, func.sum(Expense.amount))
                .filter(*in_month).group_by(Expense.category)
                .order_by(func.sum(Expense.amount).desc()).all())
    # SQL: SELECT spent_on, SUM(amount) ... GROUP BY spent_on
    day_rows = (db.session.query(Expense.spent_on, func.sum(Expense.amount))
                .filter(*in_month).group_by(Expense.spent_on).all())

    total = sum(float(v) for _, v in cat_rows)
    cats = [{"name": name, "amount": float(v), "color": CATEGORIES.get(name, "#868E96"),
             "pct": float(v) / total * 100 if total else 0}
            for name, v in cat_rows]

    # one bar per day of the month
    by_day = {d: float(v) for d, v in day_rows}
    biggest_day = max(by_day.values(), default=0)
    bars = []
    for i in range((end - start).days):
        d = start + timedelta(days=i)
        amount = by_day.get(d, 0)
        bars.append({"day": d.day, "label": d.strftime("%d %b"), "amount": amount,
                     "pct": amount / biggest_day * 100 if biggest_day else 0,
                     "is_today": d == today})

    # expenses grouped under a heading per date
    groups = []
    for d, items in groupby(expenses, key=lambda e: e.spent_on):
        entries = list(items)
        groups.append({"label": day_label(d, today), "entries": entries,
                       "total": sum(float(e.amount) for e in entries)})

    # last month's total, for comparison
    prev_start, _ = month_range((start - timedelta(days=1)).strftime("%Y-%m"))
    prev_total = float(db.session.query(func.coalesce(func.sum(Expense.amount), 0))
                       .filter(Expense.user_id == uid, Expense.spent_on >= prev_start,
                               Expense.spent_on < start).scalar())

    is_current = start <= today < end
    days_counted = (today - start).days + 1 if is_current else (end - start).days

    return render_template(
        "dashboard.html",
        month=start.strftime("%Y-%m"), month_label=start.strftime("%B %Y"),
        prev_month=(start - timedelta(days=1)).strftime("%Y-%m"),
        next_month=end.strftime("%Y-%m"), has_next=end <= today,
        total=total, count=len(expenses), cats=cats, bars=bars, groups=groups,
        prev_total=prev_total, avg=total / days_counted if days_counted else 0,
        is_current=is_current, top=cats[0]["name"] if cats else "None yet",
        categories=CATEGORIES, colors=CATEGORIES,
        default_date=(today if is_current else start).isoformat(),
    )


@app.route("/add", methods=["POST"])
@login_required
def add():
    title = request.form.get("title", "").strip()
    category = request.form.get("category")
    try:
        amount = float(request.form.get("amount", ""))
        spent_on = datetime.strptime(request.form.get("spent_on", ""), "%Y-%m-%d").date()
    except ValueError:
        flash("Enter a valid amount and date.", "error")
        return redirect(url_for("dashboard"))

    if not title or len(title) > 100 or category not in CATEGORIES \
            or amount <= 0 or amount > 99999999:
        flash("Fill in every field. The amount must be more than 0.", "error")
        return redirect(url_for("dashboard"))

    db.session.add(Expense(user_id=current_user.id, title=title, amount=amount,
                           category=category, spent_on=spent_on))
    db.session.commit()
    flash("Expense added.", "ok")
    return redirect(url_for("dashboard", month=spent_on.strftime("%Y-%m")))


@app.route("/delete/<int:expense_id>", methods=["POST"])
@login_required
def delete(expense_id):
    # filtering by user_id means nobody can delete someone else's expense
    expense = Expense.query.filter_by(id=expense_id,
                                      user_id=current_user.id).first_or_404()
    month = expense.spent_on.strftime("%Y-%m")
    db.session.delete(expense)
    db.session.commit()
    flash("Expense deleted.", "ok")
    return redirect(url_for("dashboard", month=month))


@app.route("/export")
@login_required
def export():
    start, end = month_range(request.args.get("month"))
    rows = (Expense.query.filter(Expense.user_id == current_user.id,
                                 Expense.spent_on >= start, Expense.spent_on < end)
            .order_by(Expense.spent_on).all())
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["Date", "Title", "Category", "Amount (INR)"])
    for e in rows:
        writer.writerow([e.spent_on.isoformat(), csv_safe(e.title), e.category,
                         f"{float(e.amount):.2f}"])
    return Response(buffer.getvalue(), mimetype="text/csv", headers={
        "Content-Disposition": f"attachment; filename=kharcha-{start:%Y-%m}.csv"})


with app.app_context():
    db.create_all()

if __name__ == "__main__":
    app.run(debug=True)
