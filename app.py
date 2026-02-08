import os
import json
import csv
import shutil
import uuid
from datetime import datetime
from flask import Flask, render_template, request, jsonify, send_file, send_from_directory
from werkzeug.utils import secure_filename
from pathlib import Path

app = Flask(__name__)

# Конфигурация
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['OUTPUT_FOLDER'] = 'output'
app.config['MAX_CONTENT_LENGTH'] = 100 * 1024 * 1024  # 100MB максимум
app.config['ALLOWED_EXTENSIONS'] = {'png', 'jpg', 'jpeg', 'gif', 'bmp', 'webp'}

# Создаем папки если их нет
for folder in [app.config['UPLOAD_FOLDER'], app.config['OUTPUT_FOLDER']]:
    os.makedirs(folder, exist_ok=True)

def allowed_file(filename):
    """Проверяем допустимые расширения файлов"""
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in app.config['ALLOWED_EXTENSIONS']

@app.route('/')
def index():
    """Главная страница"""
    return render_template('index.html')

@app.route('/api/upload', methods=['POST'])
def upload_file():
    """Загрузка основной фотографии"""
    if 'file' not in request.files:
        return jsonify({'success': False, 'error': 'No file part'}), 400
    
    file = request.files['file']
    description = request.form.get('description', '')
    
    if file.filename == '':
        return jsonify({'success': False, 'error': 'No selected file'}), 400
    
    if file and allowed_file(file.filename):
        try:
            # Создаем уникальное имя файла
            unique_id = str(uuid.uuid4())[:8]
            original_filename = secure_filename(file.filename)
            filename = f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{unique_id}_{original_filename}"
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            
            # Сохраняем файл
            file.save(filepath)
            
            # Создаем запись о фото
            photo_data = {
                'id': unique_id,
                'filename': filename,
                'original_name': original_filename,
                'path': filepath,
                'description': description,
                'comments': [],
                'created_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            }
            
            # Сохраняем в файл
            save_photo_data(photo_data)
            
            return jsonify({
                'success': True,
                'photo': {
                    'id': photo_data['id'],
                    'filename': original_filename,
                    'description': description,
                    'url': f'/uploads/{filename}',
                    'comments': []
                }
            })
            
        except Exception as e:
            return jsonify({'success': False, 'error': str(e)}), 500
    
    return jsonify({'success': False, 'error': 'File type not allowed'}), 400

@app.route('/api/upload_comment/<photo_id>', methods=['POST'])
def upload_comment(photo_id):
    """Загрузка фото в комментарии"""
    # Поддерживаем множественную загрузку
    files = request.files.getlist('files[]') if 'files[]' in request.files else request.files.getlist('file')
    
    if not files or (len(files) == 1 and files[0].filename == ''):
        return jsonify({'success': False, 'error': 'No selected files'}), 400
    
    uploaded_comments = []
    
    for file in files:
        if file and allowed_file(file.filename):
            try:
                unique_id = str(uuid.uuid4())[:8]
                original_filename = secure_filename(file.filename)
                filename = f"comment_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{unique_id}_{original_filename}"
                filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                
                # Сохраняем файл
                file.save(filepath)
                
                # Добавляем комментарий к фото
                comment_data = {
                    'id': unique_id,
                    'filename': filename,
                    'original_name': original_filename,
                    'path': filepath,
                    'created_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                }
                
                result = add_comment_to_photo(photo_id, comment_data)
                
                if result:
                    uploaded_comments.append({
                        'id': comment_data['id'],
                        'filename': original_filename,
                        'url': f'/uploads/{filename}'
                    })
                    
            except Exception as e:
                continue
    
    if uploaded_comments:
        return jsonify({
            'success': True,
            'comments': uploaded_comments,
            'message': f'Загружено {len(uploaded_comments)} комментариев'
        })
    else:
        return jsonify({'success': False, 'error': 'No files uploaded'}), 400

@app.route('/api/update_description/<photo_id>', methods=['POST'])
def update_description(photo_id):
    """Обновление описания фотографии"""
    try:
        data = request.get_json()
        description = data.get('description', '')
        
        photos = load_photos_data()
        
        for photo in photos:
            if photo['id'] == photo_id:
                photo['description'] = description
                save_all_photos(photos)
                
                return jsonify({
                    'success': True,
                    'message': 'Description updated'
                })
        
        return jsonify({'success': False, 'error': 'Photo not found'}), 404
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/uploads/<filename>')
def uploaded_file(filename):
    """Отдача загруженных файлов"""
    try:
        return send_from_directory(app.config['UPLOAD_FOLDER'], filename)
    except Exception as e:
        return jsonify({'error': 'File not found'}), 404

@app.route('/api/photos', methods=['GET'])
def get_photos():
    """Получение списка всех фотографий"""
    try:
        photos = load_photos_data()
        # Добавляем URL для каждого фото и комментария
        for photo in photos:
            photo['url'] = f'/uploads/{photo["filename"]}'
            for comment in photo.get('comments', []):
                comment['url'] = f'/uploads/{comment["filename"]}'
        
        return jsonify({'success': True, 'photos': photos})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/photo/<photo_id>', methods=['DELETE'])
def delete_photo(photo_id):
    """Удаление фотографии"""
    try:
        photos = load_photos_data()
        updated_photos = []
        photo_found = False
        
        for photo in photos:
            if photo['id'] == photo_id:
                photo_found = True
                # Удаляем файлы
                try:
                    if os.path.exists(photo['path']):
                        os.remove(photo['path'])
                    for comment in photo.get('comments', []):
                        if os.path.exists(comment['path']):
                            os.remove(comment['path'])
                except:
                    pass
            else:
                updated_photos.append(photo)
        
        if photo_found:
            save_all_photos(updated_photos)
            return jsonify({'success': True, 'message': 'Photo deleted'})
        else:
            return jsonify({'success': False, 'error': 'Photo not found'}), 404
            
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/comment/<photo_id>/<comment_id>', methods=['DELETE'])
def delete_comment(photo_id, comment_id):
    """Удаление комментария"""
    try:
        photos = load_photos_data()
        photo_found = False
        
        for photo in photos:
            if photo['id'] == photo_id:
                photo_found = True
                updated_comments = []
                comment_found = False
                
                for comment in photo.get('comments', []):
                    if comment['id'] == comment_id:
                        comment_found = True
                        # Удаляем файл комментария
                        try:
                            if os.path.exists(comment['path']):
                                os.remove(comment['path'])
                        except:
                            pass
                    else:
                        updated_comments.append(comment)
                
                if comment_found:
                    photo['comments'] = updated_comments
                    save_all_photos(photos)
                    return jsonify({'success': True, 'message': 'Comment deleted'})
                else:
                    return jsonify({'success': False, 'error': 'Comment not found'}), 404
        
        if not photo_found:
            return jsonify({'success': False, 'error': 'Photo not found'}), 404
            
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/export', methods=['POST'])
def export_csv():
    """Экспорт данных в CSV"""
    try:
        photos = load_photos_data()
        
        if not photos:
            return jsonify({'success': False, 'error': 'No photos to export'}), 400
        
        # Создаем CSV файл
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        csv_filename = f'photos_export_{timestamp}.csv'
        csv_path = os.path.join(app.config['OUTPUT_FOLDER'], csv_filename)
        
        with open(csv_path, 'w', newline='', encoding='utf-8-sig') as csvfile:
            writer = csv.writer(csvfile, delimiter=';', quotechar='"', quoting=csv.QUOTE_ALL)
            writer.writerow(['Основное фото', 'Описание', 'Фото в комментариях'])
            
            for photo in photos:
                main_photo = photo.get('original_name', '')
                description = photo.get('description', '')
                # Заменяем переносы строк и точки с запятой
                description = description.replace('\n', ' ').replace('\r', ' ').replace(';', ',')
                comments = '; '.join([c.get('original_name', '') for c in photo.get('comments', [])])
                writer.writerow([main_photo, description, comments])
        
        # Копируем файлы в output папку
        output_files_dir = os.path.join(app.config['OUTPUT_FOLDER'], f'files_{timestamp}')
        os.makedirs(output_files_dir, exist_ok=True)
        
        for photo in photos:
            # Копируем основное фото
            src_path = photo['path']
            dst_path = os.path.join(output_files_dir, photo['original_name'])
            if os.path.exists(src_path):
                shutil.copy2(src_path, dst_path)
            
            # Копируем комментарии
            for comment in photo.get('comments', []):
                comment_src = comment['path']
                comment_dst = os.path.join(output_files_dir, f"comment_{comment['original_name']}")
                if os.path.exists(comment_src):
                    shutil.copy2(comment_src, comment_dst)
        
        return jsonify({
            'success': True,
            'message': 'Export completed',
            'download_url': f'/output/{csv_filename}',
            'filename': csv_filename,
            'files_dir': output_files_dir
        })
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/output/<filename>')
def output_file(filename):
    """Отдача экспортированных файлов"""
    try:
        return send_from_directory(app.config['OUTPUT_FOLDER'], filename, as_attachment=True)
    except Exception as e:
        return jsonify({'error': 'File not found'}), 404

@app.route('/api/clear', methods=['DELETE'])
def clear_all():
    """Очистка всех данных"""
    try:
        # Очищаем папку uploads
        for filename in os.listdir(app.config['UPLOAD_FOLDER']):
            file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            try:
                if os.path.isfile(file_path):
                    os.remove(file_path)
            except:
                pass
        
        # Очищаем данные
        save_all_photos([])
        
        return jsonify({'success': True, 'message': 'All data cleared'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

# Функции для работы с данными
DATA_FILE = 'photos_data.json'

def save_photo_data(photo_data):
    """Сохранение данных о фото"""
    photos = load_photos_data()
    photos.append(photo_data)
    save_all_photos(photos)

def add_comment_to_photo(photo_id, comment_data):
    """Добавление комментария к фото"""
    photos = load_photos_data()
    for photo in photos:
        if photo['id'] == photo_id:
            if 'comments' not in photo:
                photo['comments'] = []
            photo['comments'].append(comment_data)
            save_all_photos(photos)
            return True
    return False

def load_photos_data():
    """Загрузка всех фото"""
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except:
            return []
    return []

def save_all_photos(photos):
    """Сохранение всех фото"""
    with open(DATA_FILE, 'w', encoding='utf-8') as f:
        json.dump(photos, f, ensure_ascii=False, indent=2)

if __name__ == '__main__':
    print("=== Photo Manager Web запущен ===")
    print("Сервер доступен по адресу: http://localhost:5000")
    print("Нажмите Ctrl+C для остановки")
    app.run(debug=True, host='0.0.0.0', port=5000)