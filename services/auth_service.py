from werkzeug.security import check_password_hash, generate_password_hash

from database import db_cursor


def create_admin(username, password):
    username = username.strip()
    if not username or len(username) > 80:
        raise ValueError("Username must contain 1 to 80 characters.")
    if len(password) < 10:
        raise ValueError("Password must be at least 10 characters.")
    with db_cursor() as (connection, cursor):
        cursor.execute("SELECT user_id FROM users WHERE username=%s", (username,))
        if cursor.fetchone():
            raise ValueError("That username already exists.")
        cursor.execute(
            """INSERT INTO users (username, password_hash, role)
               VALUES (%s, %s, 'admin')""",
            (username, generate_password_hash(password)),
        )
        connection.commit()


def authenticate_admin(username, password):
    with db_cursor() as (_, cursor):
        cursor.execute(
            """SELECT user_id, username, password_hash
               FROM users WHERE username=%s AND role='admin' AND is_active=1""",
            (username.strip(),),
        )
        user = cursor.fetchone()
    if user is None or not check_password_hash(user["password_hash"], password):
        return None
    return {"user_id": user["user_id"], "username": user["username"]}
