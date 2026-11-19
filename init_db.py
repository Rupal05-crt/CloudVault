
import sqlite3

# Connect to the database
connection = sqlite3.connect("users.db")

# Create a cursor
cursor = connection.cursor()

# Create users table
cursor.execute("""
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    password TEXT NOT NULL
)
""")

# Save changes
connection.commit()

# Close connection
connection.close()

print("Database and users table created successfully!")
