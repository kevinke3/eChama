import sqlite3
from werkzeug.security import generate_password_hash
import os
import sys

def create_admin_user():
    """Create admin users directly in database - RUN THIS ONLY ONCE"""
    
    # Check if instance directory exists
    if not os.path.exists('instance'):
        print("Error: Instance directory not found. Please run the main app first to initialize database.")
        return
    
    db_path = os.path.join('instance', 'echama.db')
    
    if not os.path.exists(db_path):
        print("Error: Database not found. Please run the main app first to initialize database.")
        return
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    print("=== E-Chama Admin Setup ===")
    print("This script will create admin users directly in the database.")
    print()
    
    # List of admin users to create
    admin_users = [
        {
            'username': 'chairperson',
            'email': 'chairperson@echama.com',
            'password': 'chair123',
            'role': 'chairperson'
        },
        {
            'username': 'treasurer', 
            'email': 'treasurer@echama.com',
            'password': 'treasurer123',
            'role': 'treasurer'
        },
        {
            'username': 'secretary',
            'email': 'secretary@echama.com', 
            'password': 'secretary123',
            'role': 'secretary'
        }
    ]
    
    for user in admin_users:
        # Check if user already exists
        cursor.execute('SELECT id FROM users WHERE username = ?', (user['username'],))
        existing_user = cursor.fetchone()
        
        if existing_user:
            print(f"User '{user['username']}' already exists. Skipping...")
            continue
        
        # Create admin user
        hashed_password = generate_password_hash(user['password'])
        cursor.execute(
            'INSERT INTO users (username, email, password, role) VALUES (?, ?, ?, ?)',
            (user['username'], user['email'], hashed_password, user['role'])
        )
        print(f"✅ Created {user['role']} user:")
        print(f"   Username: {user['username']}")
        print(f"   Password: {user['password']}")
        print(f"   Role: {user['role']}")
        print()
    
    conn.commit()
    conn.close()
    
    print("=== IMPORTANT SECURITY NOTES ===")
    print("1. Change these passwords immediately after first login!")
    print("2. Delete this script after use in production!")
    print("3. Never commit this script to version control!")
    print("4. Regular users can only register as 'member' role")

if __name__ == '__main__':
    # Safety confirmation
    response = input("This will create admin users in the database. Continue? (y/N): ")
    if response.lower() in ['y', 'yes']:
        create_admin_user()
    else:
        print("Operation cancelled.")