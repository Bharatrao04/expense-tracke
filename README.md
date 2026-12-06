# Kharcha: Expense Tracker

A multi-user expense tracker that shows you where your money goes. Log a spend in seconds, see your month as a colour-coded spending ribbon, and export it to CSV.

**Live demo:** https://expense-tracke-3wyk.onrender.com
Click **Try it with sample data** on the login page to explore without signing up.
(Hosted on a free plan, so the first load can take up to 50 seconds.)

## Features
- Sign up and log in with hashed passwords and secure sessions
- Add and delete expenses with category, date and amount
- Monthly view with a category ribbon, day-by-day chart and last-month comparison
- Indian currency formatting (₹1,23,456)
- Export any month to CSV
- One-click demo account with realistic sample data (auto-deleted after 2 days)
- Each user can only see and delete their own data
- Responsive layout, keyboard-friendly, respects reduced-motion settings

## Tech stack
Python, Flask, Flask-Login, SQLAlchemy, PostgreSQL (Neon), Render. The charts are plain HTML and CSS, so no JavaScript chart library is needed.

## How it works
- **Database:** two tables, `users` and `expenses`, linked by a foreign key, with an index on `expenses.user_id`.
- **Reports:** the dashboard runs SQL aggregations (`SUM` with `GROUP BY` on category and on date) filtered to one month and one user.
- **Security:** passwords are hashed with Werkzeug, every query is filtered by the logged-in user's id, and CSV exports neutralise spreadsheet formulas.

## Run it locally
```bash
git clone https://github.com/Bharatrao04/expense-tracke.git
cd expense-tracker
python -m venv venv
venv\Scripts\activate        # Mac/Linux: source venv/bin/activate
pip install -r requirements.txt
python app.py
```
Open http://127.0.0.1:5000. Without a `DATABASE_URL` it uses a local SQLite file.

## Environment variables (production)
| Name | Purpose |
|---|---|
| `DATABASE_URL` | PostgreSQL connection string |
| `SECRET_KEY` | Long random text that signs login sessions |
| `PYTHON_VERSION` | `3.12.3` on Render |

## What I'd add next
- Edit an expense
- Monthly budgets with alerts
- CSRF tokens on forms
