import { useState } from 'react';

export default function App() {
    // Список проектов
    const [projects, setProjects] = useState(['Проект 1', 'Проект 2', 'Проект 3']);

    // Какой проект сейчас открыт
    const [activeProject, setActiveProject] = useState(0);

    const addProject = () => {
        const newProject = `Проект ${projects.length + 1}`;

        // Добавляем новый проект в список
        setProjects([...projects, newProject]);

        // Сразу переключаемся на новый  
        setActiveProject(projects.length);  
    };
    return (
        <div>
        {/* Вкладки проектов сверху */}
        <div>
            {projects.map((name, index) => (
            <button
                key={index}
                onClick={() => setActiveProject(index)}
                style={{
                // Минимальный стиль, чтобы отличать активную вкладку
                fontWeight: activeProject === index ? 'bold' : 'normal',
                backgroundColor: activeProject === index ? '#ddd' : 'transparent',
                margin: '0 4px',
                padding: '4px 12px',
                }}
            >
                {name}
            </button>
            ))}
            <button onClick={addProject}>+</button>
        </div>

        <hr />

        {/* Контент активного проекта */}
        <div style={{ padding: '20px' }}>
            <h2>{projects[activeProject]}</h2>
            <p>Здесь будет содержимое проекта.</p>
        </div>
        </div>
  );
}