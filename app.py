from flask import Flask, request, jsonify, send_from_directory
from flask_sqlalchemy import SQLAlchemy
from flask_cors import CORS
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
import os
import json

app = Flask(__name__)
app.config['SECRET_KEY'] = 'memehub-secret-key'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///memes.db'
app.config['UPLOAD_FOLDER'] = 'uploads'

db = SQLAlchemy(app)

# ВАЖНО: Разрешаем все домены для CORS
CORS(app, origins=[
    "http://localhost:5173",
    "http://127.0.0.1:5173", 
    "https://bf03d856bbcf46e0b4cb1f394a494f4e.serveo.net",
    "https://*.serveo.net",
    "http://*.serveo.net",
    "*"  # Разрешаем все домены
], supports_credentials=True)

# Модели
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(120), nullable=False)
    role = db.Column(db.String(20), default='user')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    is_active = db.Column(db.Boolean, default=True)
    
    memes = db.relationship('Meme', backref='author', lazy=True)
    likes = db.relationship('Like', backref='user', lazy=True)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def to_dict(self):
        return {
            'id': self.id,
            'username': self.username,
            'role': self.role,
            'created_at': self.created_at.isoformat(),
            'meme_count': len(self.memes),
            'like_count': sum(meme.like_count for meme in self.memes),
            'is_active': self.is_active
        }

class Meme(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    image_filename = db.Column(db.String(200), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    
    likes = db.relationship('Like', backref='meme', lazy=True)

    @property
    def like_count(self):
        return len(self.likes)

    def to_dict(self):
        return {
            'id': self.id,
            'title': self.title,
            'description': self.description,
            'image_url': f'/uploads/{self.image_filename}',
            'user': self.author.to_dict(),
            'like_count': self.like_count,
            'created_at': self.created_at.isoformat()
        }

class Like(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    meme_id = db.Column(db.Integer, db.ForeignKey('meme.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

# Создаем папку для загрузок
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# API Routes
@app.route('/api/register', methods=['POST'])
def register():
    data = request.json
    if User.query.filter_by(username=data['username']).first():
        return jsonify({'error': 'Username already exists'}), 400
    
    user = User(username=data['username'])
    user.set_password(data['password'])
    
    # Первый пользователь - админ
    if User.query.count() == 0:
        user.role = 'admin'
    
    db.session.add(user)
    db.session.commit()
    
    return jsonify(user.to_dict())

@app.route('/api/login', methods=['POST'])
def login():
    data = request.json
    user = User.query.filter_by(username=data['username']).first()
    
    if user and user.check_password(data['password']):
        return jsonify(user.to_dict())
    
    return jsonify({'error': 'Invalid credentials'}), 401

@app.route('/api/memes')
def get_memes():
    memes = Meme.query.order_by(Meme.created_at.desc()).all()
    return jsonify([meme.to_dict() for meme in memes])

@app.route('/api/memes', methods=['POST'])
def upload_meme():
    if 'image' not in request.files:
        return jsonify({'error': 'No image file'}), 400
    
    file = request.files['image']
    if file.filename == '':
        return jsonify({'error': 'No selected file'}), 400
    
    # Для теста - сохраняем как временный файл
    filename = f"temp_{datetime.now().timestamp()}.jpg"
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    file.save(filepath)
    
    # Получаем пользователя из заголовка (для теста)
    user = User.query.first()
    if not user:
        # Создаем тестового пользователя если нет
        user = User(username='testuser')
        user.set_password('test')
        db.session.add(user)
        db.session.commit()
    
    meme = Meme(
        title=request.form['title'],
        description=request.form.get('description', ''),
        image_filename=filename,
        user_id=user.id
    )
    
    db.session.add(meme)
    db.session.commit()
    
    return jsonify(meme.to_dict())

# Админские роуты
@app.route('/api/admin/users')
def admin_users():
    users = User.query.all()
    return jsonify([user.to_dict() for user in users])

@app.route('/api/admin/users/<int:user_id>/toggle', methods=['POST'])
def toggle_user(user_id):
    user = User.query.get_or_404(user_id)
    user.is_active = not user.is_active
    db.session.commit()
    return jsonify(user.to_dict())

@app.route('/api/admin/users/<int:user_id>', methods=['DELETE'])
def delete_user(user_id):
    user = User.query.get_or_404(user_id)
    db.session.delete(user)
    db.session.commit()
    return jsonify({'message': 'User deleted'})

@app.route('/api/admin/stats')
def admin_stats():
    total_users = User.query.count()
    total_memes = Meme.query.count()
    total_likes = Like.query.count()
    
    return jsonify({
        'total_users': total_users,
        'total_memes': total_memes,
        'total_likes': total_likes,
        'active_users': User.query.filter_by(is_active=True).count()
    })

@app.route('/uploads/<filename>')
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

@app.route('/')
def home():
    return "MemeHub API работает! ✅"

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    print("🚀 MemeHub API запущен на http://0.0.0.0:5000")
    print("📡 Доступен по сети! Друзья могут подключаться")
    app.run(debug=True, host='0.0.0.0', port=5000)