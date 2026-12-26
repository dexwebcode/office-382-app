from flask import Flask, jsonify, request
from flask_cors import CORS
import json
import os

app = Flask(__name__)
CORS(app)

# Ищем базу не там, откуда запустили команду, а рядом с этим файлом.
# Иначе сервер бы открыл старую базу в корне или создал новую пустую.
DB_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "database.json")

# Загрузка данных из файла
def load_projects():
    if os.path.exists(DB_FILE):
        with open(DB_FILE, 'r', encoding='utf-8') as file:
            return json.load(file)
    return []

# Сохранение данных в файл
def save_projects(projects):
    with open(DB_FILE, 'w', encoding='utf-8') as file:
        json.dump(projects, file, ensure_ascii=False, indent=2)

@app.route('/projects', methods=['GET'])
def get_projects():
    return jsonify(load_projects())

@app.route('/projects', methods=['POST'])
def create_project():
    data = request.json
    projects = load_projects()
    
    # Генерируем новый ID
    new_id = max([p['id'] for p in projects], default=0) + 1
    
    new_project = {
        'id': new_id,
        'name': data.get('name', f'Проект {new_id}')
    }
    
    projects.append(new_project)
    save_projects(projects)
    
    return jsonify(new_project), 201


# DELETE /projects/<id> - удалить проект
@app.route('/projects/<int:project_id>', methods=['DELETE'])
def delete_project(project_id):
    projects = load_projects()
    projects = [p for p in projects if p['id'] != project_id]
    save_projects(projects)
    return jsonify({'success': True})

# PUT /projects/<id> - обновить проект
@app.route('/projects/<int:project_id>', methods=['PUT'])
def update_project(project_id):
    data = request.json
    projects = load_projects()
    
    for project in projects:
        if project['id'] == project_id:
            project['name'] = data.get('name', project['name'])
            save_projects(projects)
            return jsonify(project)
    
    return jsonify({'error': 'Not found'}), 404

if __name__ == '__main__':
    # Создаем файл с начальными данными, если его нет
    if not os.path.exists(DB_FILE):
        save_projects([
            {'id': 1, 'name': 'Проект 1'},
            {'id': 2, 'name': 'Проект 2'},
            {'id': 3, 'name': 'Проект 3'}
        ])
    
    app.run(debug=True, port=5001)