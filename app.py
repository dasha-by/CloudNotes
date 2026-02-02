import os
import sqlite3
from flask import Flask, render_template, request, redirect, url_for, session, jsonify, abort
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__,
            template_folder='pages')

app.secret_key = 'EQCLfvbkTrdUJ1wfyNI9uOdcK30z1wbWWX060mrXBNwp2Tse'


def get_db_connection():
    conn = sqlite3.connect('database.db')
    conn.row_factory = sqlite3.Row
    return conn
#Эта функция — подготавливает данные чтоб можно было обрщаться как user['username'], а не user[1]

def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()
    #Тут создается таблица в дата бэйзе для пользователей
    cursor.execute('''CREATE TABLE IF NOT EXISTS users 
                      (id INTEGER PRIMARY KEY AUTOINCREMENT, 
                       username TEXT UNIQUE, 
                       password TEXT, 
                       role TEXT DEFAULT 'user')''')
    # тут заметки создаются
    cursor.execute('''CREATE TABLE IF NOT EXISTS notes 
                      (id INTEGER PRIMARY KEY AUTOINCREMENT, 
                       user_id INTEGER,
                       title TEXT, 
                       content TEXT,
                       is_favorite INTEGER DEFAULT 0,
                       FOREIGN KEY(user_id) REFERENCES users(id))''')
    conn.commit()
    conn.close()


init_db()


# это чтоб запонить что человек зарегистрирован
def get_current_user():
    return session.get('user_id')


@app.route('/login')
def login_page():
    return render_template('login.html')

# маршрут чтоб человек заходил сначала на логин
@app.route('/')
def index():
    if not session.get('user_id'):
        return redirect(url_for('login_page'))
    return render_template('index.html')

# POST /api/register
@app.route('/api/register', methods=['POST'])
def register():
    data = request.get_json()
    if not data or not data.get('username') or not data.get('password'):
        return jsonify({"error": "Bad Request"}), 400

    hashed_pw = generate_password_hash(data['password'])
    conn = get_db_connection()
    try:
        conn.execute('INSERT INTO users (username, password) VALUES (?, ?)',
                     (data['username'], hashed_pw))
        conn.commit()
    except sqlite3.IntegrityError:
        return jsonify({"error": "User already exists"}), 409
    finally:
        conn.close()
    return jsonify({"message": "User created"}), 201


# POST /api/login
@app.route('/api/login', methods=['POST'])
def login():
    data = request.get_json()
    conn = get_db_connection()
    user = conn.execute('SELECT * FROM users WHERE username = ?', (data['username'],)).fetchone()
    conn.close()

    if user and check_password_hash(user['password'], data['password']):
        session['user_id'] = user['id']
        session['role'] = user['role']
        return jsonify({"message": "Welcome"}), 200
    return jsonify({"error": "Unauthorized"}), 401


# GET /api/notes
@app.route('/api/notes', methods=['GET'])
def get_notes():
    uid = get_current_user()
    if not uid: return jsonify({"error": "Login first"}), 401

    conn = get_db_connection()
    notes = conn.execute('SELECT * FROM notes WHERE user_id = ?', (uid,)).fetchall()
    conn.close()
    return jsonify([dict(n) for n in notes]), 200


# POST /api/notes
@app.route('/api/notes', methods=['POST'])
def create_note():
    uid = get_current_user()
    data = request.get_json()
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('INSERT INTO notes (user_id, title, content) VALUES (?, ?, ?)',
                   (uid, data['title'], data['content']))
    new_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return jsonify({"id": new_id}), 201


# GET /api/notes/<id>
@app.route('/api/notes/<int:note_id>', methods=['GET'])
def get_note(note_id):
    uid = get_current_user()
    conn = get_db_connection()
    note = conn.execute('SELECT * FROM notes WHERE id = ? AND user_id = ?', (note_id, uid)).fetchone()
    conn.close()
    if not note: return jsonify({"error": "Not Found"}), 404
    return jsonify(dict(note)), 200


# PUT /api/notes/<id>
@app.route('/api/notes/<int:note_id>', methods=['PUT'])
def update_note(note_id):
    uid = get_current_user()
    data = request.get_json()
    conn = get_db_connection()
    # Проверка прав (403 Forbidden если не твоя)
    note = conn.execute('SELECT * FROM notes WHERE id = ?', (note_id,)).fetchone()
    if note and note['user_id'] != uid: return jsonify({"error": "Forbidden"}), 403

    conn.execute('UPDATE notes SET title = ?, content = ? WHERE id = ?',
                 (data['title'], data['content'], note_id))
    conn.commit()
    conn.close()
    return jsonify({"message": "Updated"}), 200


# DELETE /api/notes/<id>
@app.route('/api/notes/<int:note_id>', methods=['DELETE'])
def delete_note(note_id):
    uid = get_current_user()
    conn = get_db_connection()
    res = conn.execute('DELETE FROM notes WHERE id = ? AND user_id = ?', (note_id, uid))
    conn.commit()
    if res.rowcount == 0: return jsonify({"error": "Not Found"}), 404
    return jsonify({"message": "Deleted"}), 200


# PATCH /api/notes/<id>/favorit
@app.route('/api/notes/<int:note_id>/favorite', methods=['PATCH'])
def toggle_favorite(note_id):
    uid = get_current_user()
    conn = get_db_connection()
    conn.execute('UPDATE notes SET is_favorite = 1 - is_favorite WHERE id = ? AND user_id = ?', (note_id, uid))
    conn.commit()
    conn.close()
    return jsonify({"message": "Status toggled"}), 200


# GET /api/user/me
@app.route('/api/user/me', methods=['GET'])
def get_me():
    uid = get_current_user()
    if not uid: return jsonify({"error": "Unauthorized"}), 401
    conn = get_db_connection()
    user = conn.execute('SELECT id, username, role FROM users WHERE id = ?', (uid,)).fetchone()
    conn.close()
    session['role'] = user['role']
    return jsonify(dict(user)), 200


# POST /api/logout
@app.route('/api/logout', methods=['POST'])
def logout():
    session.clear()
    return jsonify({"message": "Logged out"}), 200


# GET /api/admin/users
@app.route('/api/admin/users', methods=['GET'])
def admin_list_users():
    if session.get('role') != 'admin':
        return jsonify({"error": "Forbidden"}), 403
    conn = get_db_connection()
    users = conn.execute('SELECT id, username, role FROM users').fetchall()
    conn.close()
    return jsonify([dict(u) for u in users]), 200


# PATCH /api/admin/users/<id>/role
@app.route('/api/admin/users/<int:target_uid>/role', methods=['PATCH'])
def change_user_role(target_uid):
    if session.get('role') != 'admin':
        return jsonify({"error": "Forbidden"}), 403
    data = request.get_json()
    new_role = data.get('role')
    if new_role not in ['user', 'admin']:
        return jsonify({"error": "Invalid role"}), 400
    conn = get_db_connection()
    conn.execute('UPDATE users SET role = ? WHERE id = ?', (new_role, target_uid))
    conn.commit()
    conn.close()
    return jsonify({"message": f"User role updated to {new_role}"}), 200


# DELETE /api/admin/users/<id> - Удаление пользователя (Только для админов)
@app.route('/api/admin/users/<int:target_uid>', methods=['DELETE'])
def admin_delete_user(target_uid):
    if session.get('role') != 'admin':
        return jsonify({"error": "Forbidden"}), 403
    if target_uid == session.get('user_id'):
        return jsonify({"error": "You cannot delete yourself!"}), 400

    conn = get_db_connection()
    conn.execute('DELETE FROM notes WHERE user_id = ?', (target_uid,))
    conn.execute('DELETE FROM users WHERE id = ?', (target_uid,))

    conn.commit()
    conn.close()
    return jsonify({"message": "User and their notes deleted"}), 200

if __name__ == '__main__':
    app.run(debug=True, port=1000)