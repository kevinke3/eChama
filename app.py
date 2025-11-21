from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify
import sqlite3
import os
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timedelta
from contextlib import contextmanager

app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key-change-in-production'
app.config['INSTANCE_PATH'] = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'instance')

# Database helper functions
def get_db_path():
    return os.path.join(app.config['INSTANCE_PATH'], 'echama.db')

@contextmanager
def get_db_connection():
    """Get database connection with context manager"""
    conn = sqlite3.connect(get_db_path())
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()

def init_db():
    """Initialize the database with required tables"""
    os.makedirs(app.config['INSTANCE_PATH'], exist_ok=True)
    
    with get_db_connection() as conn:
        # Users table
        conn.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL,
                role TEXT DEFAULT 'member',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Contributions table
        conn.execute('''
            CREATE TABLE IF NOT EXISTS contributions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                amount REAL NOT NULL,
                date_paid TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                month TEXT NOT NULL,
                status TEXT DEFAULT 'paid',
                FOREIGN KEY (user_id) REFERENCES users (id)
            )
        ''')
        
        # Loans table
        conn.execute('''
            CREATE TABLE IF NOT EXISTS loans (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                amount REAL NOT NULL,
                interest_rate REAL DEFAULT 10.0,
                status TEXT DEFAULT 'pending',
                date_applied TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                date_approved TIMESTAMP,
                date_due TIMESTAMP,
                amount_paid REAL DEFAULT 0,
                FOREIGN KEY (user_id) REFERENCES users (id)
            )
        ''')
        
        # Meetings table
        conn.execute('''
            CREATE TABLE IF NOT EXISTS meetings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                date TIMESTAMP NOT NULL,
                location TEXT,
                agenda TEXT,
                minutes TEXT,
                created_by INTEGER,
                FOREIGN KEY (created_by) REFERENCES users (id)
            )
        ''')
        
        # Announcements table
        conn.execute('''
            CREATE TABLE IF NOT EXISTS announcements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                created_by INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (created_by) REFERENCES users (id)
            )
        ''')
        
        # Investments table
        conn.execute('''
            CREATE TABLE IF NOT EXISTS investments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                description TEXT,
                amount REAL NOT NULL,
                date_invested TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                expected_return REAL,
                status TEXT DEFAULT 'active',
                created_by INTEGER,
                FOREIGN KEY (created_by) REFERENCES users (id)
            )
        ''')
        
        conn.commit()

# Initialize database on startup
init_db()

# Helper functions
def is_admin():
    """Check if current user is admin"""
    return session.get('role') in ['chairperson', 'treasurer', 'secretary']

def is_treasurer():
    """Check if current user is treasurer"""
    return session.get('role') == 'treasurer'

def is_chairperson():
    """Check if current user is chairperson"""
    return session.get('role') == 'chairperson'

# Security: Ensure no role manipulation in session
@app.before_request
def security_checks():
    if 'user_id' in session:
        # Verify user role against database on each request
        with get_db_connection() as conn:
            user = conn.execute(
                'SELECT role FROM users WHERE id = ?', 
                (session['user_id'],)
            ).fetchone()
            
            if user and user['role'] != session.get('role'):
                # Session role doesn't match database - fix it
                session['role'] = user['role']
                flash('Security session updated', 'info')

# Routes
@app.route('/')
def index():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    return render_template('index.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        email = request.form['email']
        password = request.form['password']
        
        # SECURITY: Prevent any role parameter from being accepted
        if 'role' in request.form:
            flash('Invalid registration attempt', 'error')
            return redirect(url_for('register'))
        
        with get_db_connection() as conn:
            # Check if user exists
            existing_user = conn.execute(
                'SELECT id FROM users WHERE username = ? OR email = ?', 
                (username, email)
            ).fetchone()
            
            if existing_user:
                flash('Username or email already exists', 'error')
                return render_template('register.html')
            
            # SECURITY: Force 'member' role for all new registrations
            hashed_password = generate_password_hash(password)
            conn.execute(
                'INSERT INTO users (username, email, password, role) VALUES (?, ?, ?, ?)',
                (username, email, hashed_password, 'member')  # Always 'member'
            )
            conn.commit()
        
        flash('Registration successful! Please login.', 'success')
        return redirect(url_for('login'))
    
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        with get_db_connection() as conn:
            user = conn.execute(
                'SELECT * FROM users WHERE username = ?', (username,)
            ).fetchone()
        
        if user and check_password_hash(user['password'], password):
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['role'] = user['role']
            flash('Login successful!', 'success')
            return redirect(url_for('dashboard'))
        else:
            flash('Invalid credentials', 'error')
    
    return render_template('login.html')

@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    with get_db_connection() as conn:
        # Get user contributions
        contributions = conn.execute('''
            SELECT SUM(amount) as total, month 
            FROM contributions 
            WHERE user_id = ? 
            GROUP BY month 
            ORDER BY month DESC LIMIT 6
        ''', (session['user_id'],)).fetchall()
        
        # Get user loans
        loans = conn.execute('''
            SELECT * FROM loans 
            WHERE user_id = ? 
            ORDER BY date_applied DESC LIMIT 3
        ''', (session['user_id'],)).fetchall()
        
        # Get total funds
        total_funds = conn.execute('SELECT SUM(amount) as total FROM contributions').fetchone()['total'] or 0
        
        # Get active loans
        active_loans = conn.execute('''
            SELECT COUNT(*) as count FROM loans WHERE status = "approved"
        ''').fetchone()['count']
        
        # Get upcoming meetings
        upcoming_meetings = conn.execute('''
            SELECT * FROM meetings 
            WHERE date > datetime('now') 
            ORDER BY date ASC LIMIT 3
        ''').fetchall()
        
        # Get recent announcements
        announcements = conn.execute('''
            SELECT a.*, u.username 
            FROM announcements a 
            JOIN users u ON a.created_by = u.id 
            ORDER BY a.created_at DESC LIMIT 5
        ''').fetchall()
    
    return render_template('dashboard.html', 
                         contributions=contributions,
                         loans=loans,
                         total_funds=total_funds,
                         active_loans=active_loans,
                         upcoming_meetings=upcoming_meetings,
                         announcements=announcements)

@app.route('/contributions')
def contributions():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    with get_db_connection() as conn:
        if is_treasurer():
            # Treasurer sees all contributions
            all_contributions = conn.execute('''
                SELECT c.*, u.username 
                FROM contributions c 
                JOIN users u ON c.user_id = u.id 
                ORDER BY c.date_paid DESC
            ''').fetchall()
            # Get all users for treasurer
            users = conn.execute('SELECT id, username FROM users').fetchall()
        else:
            # Regular members see only their contributions
            all_contributions = conn.execute('''
                SELECT * FROM contributions 
                WHERE user_id = ? 
                ORDER BY date_paid DESC
            ''', (session['user_id'],)).fetchall()
            users = []
    
    return render_template('contributions.html', 
                         contributions=all_contributions, 
                         users=users,
                         is_treasurer=is_treasurer())

@app.route('/add_contribution', methods=['POST'])
def add_contribution():
    if 'user_id' not in session or not is_treasurer():
        flash('Unauthorized access', 'error')
        return redirect(url_for('contributions'))
    
    user_id = request.form['user_id']
    amount = request.form['amount']
    month = request.form['month']
    
    with get_db_connection() as conn:
        conn.execute(
            'INSERT INTO contributions (user_id, amount, month) VALUES (?, ?, ?)',
            (user_id, amount, month)
        )
        conn.commit()
    
    flash('Contribution added successfully', 'success')
    return redirect(url_for('contributions'))

@app.route('/loans')
def loans():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    with get_db_connection() as conn:
        if is_admin():
            # Admins see all loans
            all_loans = conn.execute('''
                SELECT l.*, u.username 
                FROM loans l 
                JOIN users u ON l.user_id = u.id 
                ORDER BY l.date_applied DESC
            ''').fetchall()
        else:
            # Regular members see only their loans
            all_loans = conn.execute('''
                SELECT * FROM loans 
                WHERE user_id = ? 
                ORDER BY date_applied DESC
            ''', (session['user_id'],)).fetchall()
    
    return render_template('loans.html', loans=all_loans, is_admin=is_admin())

@app.route('/apply_loan', methods=['POST'])
def apply_loan():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    amount = request.form['amount']
    interest_rate = 10.0  # Default interest rate
    
    with get_db_connection() as conn:
        conn.execute(
            'INSERT INTO loans (user_id, amount, interest_rate) VALUES (?, ?, ?)',
            (session['user_id'], amount, interest_rate)
        )
        conn.commit()
    
    flash('Loan application submitted successfully', 'success')
    return redirect(url_for('loans'))

@app.route('/update_loan_status', methods=['POST'])
def update_loan_status():
    if 'user_id' not in session or not is_admin():
        flash('Unauthorized access', 'error')
        return redirect(url_for('loans'))
    
    loan_id = request.form['loan_id']
    status = request.form['status']
    
    with get_db_connection() as conn:
        if status == 'approved':
            conn.execute('''
                UPDATE loans 
                SET status = ?, date_approved = datetime('now'),
                    date_due = datetime('now', '+3 months')
                WHERE id = ?
            ''', (status, loan_id))
        else:
            conn.execute('''
                UPDATE loans SET status = ? WHERE id = ?
            ''', (status, loan_id))
        conn.commit()
    
    flash(f'Loan {status} successfully', 'success')
    return redirect(url_for('loans'))

@app.route('/meetings')
def meetings():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    with get_db_connection() as conn:
        meetings = conn.execute('''
            SELECT m.*, u.username as created_by_name 
            FROM meetings m 
            JOIN users u ON m.created_by = u.id 
            ORDER BY m.date DESC
        ''').fetchall()
    
    return render_template('meetings.html', meetings=meetings, is_admin=is_admin())

@app.route('/add_meeting', methods=['POST'])
def add_meeting():
    if 'user_id' not in session or not is_admin():
        flash('Unauthorized access', 'error')
        return redirect(url_for('meetings'))
    
    title = request.form['title']
    date = request.form['date']
    location = request.form['location']
    agenda = request.form['agenda']
    
    with get_db_connection() as conn:
        conn.execute(
            'INSERT INTO meetings (title, date, location, agenda, created_by) VALUES (?, ?, ?, ?, ?)',
            (title, date, location, agenda, session['user_id'])
        )
        conn.commit()
    
    flash('Meeting scheduled successfully', 'success')
    return redirect(url_for('meetings'))

@app.route('/admin')
def admin():
    if 'user_id' not in session or not is_admin():
        flash('Unauthorized access', 'error')
        return redirect(url_for('dashboard'))
    
    with get_db_connection() as conn:
        # Get statistics for admin dashboard
        total_members = conn.execute('SELECT COUNT(*) as count FROM users').fetchone()['count']
        total_contributions = conn.execute('SELECT SUM(amount) as total FROM contributions').fetchone()['total'] or 0
        pending_loans = conn.execute('SELECT COUNT(*) as count FROM loans WHERE status = "pending"').fetchone()['count']
        active_investments = conn.execute('SELECT COUNT(*) as count FROM investments WHERE status = "active"').fetchone()['count']
        
        # Get all users for management (only chairperson can see this)
        users = []
        if is_chairperson():
            users = conn.execute('SELECT id, username, email, role, created_at FROM users ORDER BY created_at DESC').fetchall()
        
        # Get recent activity
        recent_contributions = conn.execute('''
            SELECT c.*, u.username 
            FROM contributions c 
            JOIN users u ON c.user_id = u.id 
            ORDER BY c.date_paid DESC LIMIT 5
        ''').fetchall()
        
        recent_loans = conn.execute('''
            SELECT l.*, u.username 
            FROM loans l 
            JOIN users u ON l.user_id = u.id 
            ORDER BY l.date_applied DESC LIMIT 5
        ''').fetchall()
    
    return render_template('admin.html',
                         total_members=total_members,
                         total_contributions=total_contributions,
                         pending_loans=pending_loans,
                         active_investments=active_investments,
                         recent_contributions=recent_contributions,
                         recent_loans=recent_loans,
                         users=users,
                         is_chairperson=is_chairperson())

@app.route('/update_user_role', methods=['POST'])
def update_user_role():
    """Update user role - only accessible to chairperson"""
    if 'user_id' not in session or not is_chairperson():
        flash('Unauthorized access', 'error')
        return redirect(url_for('admin'))
    
    user_id = request.form['user_id']
    new_role = request.form['role']
    
    # Validate role
    valid_roles = ['member', 'treasurer', 'secretary']
    if new_role not in valid_roles:
        flash('Invalid role specified', 'error')
        return redirect(url_for('admin'))
    
    # Prevent self-demotion
    if int(user_id) == session['user_id']:
        flash('Cannot change your own role', 'error')
        return redirect(url_for('admin'))
    
    with get_db_connection() as conn:
        conn.execute(
            'UPDATE users SET role = ? WHERE id = ?',
            (new_role, user_id)
        )
        conn.commit()
    
    flash('User role updated successfully', 'success')
    return redirect(url_for('admin'))

@app.route('/add_announcement', methods=['POST'])
def add_announcement():
    if 'user_id' not in session or not is_admin():
        flash('Unauthorized access', 'error')
        return redirect(url_for('admin'))
    
    title = request.form['title']
    content = request.form['content']
    
    with get_db_connection() as conn:
        conn.execute(
            'INSERT INTO announcements (title, content, created_by) VALUES (?, ?, ?)',
            (title, content, session['user_id'])
        )
        conn.commit()
    
    flash('Announcement posted successfully', 'success')
    return redirect(url_for('admin'))

@app.route('/logout')
def logout():
    session.clear()
    flash('You have been logged out', 'info')
    return redirect(url_for('index'))

if __name__ == '__main__':
    app.run(debug=True)