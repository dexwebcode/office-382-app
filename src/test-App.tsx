import { useState, useEffect } from 'react';
import { Project } from './services/api/api.ts';
import { fetchProjects, createProject, deleteProjectApi } from './services/api/components/projects.ts';

export default function App() {
    // Переменная списка проектов
    const [projects, setProjects] = useState<Project[]>([]);

    // Переменная активного проекта
    const [activeProject, setActiveProject] = useState<number | null>(null);

    // Статус загрузки проектов 
    const [loading, setLoading] = useState(false);

    // Загрузка проектов
    useEffect(() => {
        const loadData = async () => {
        try {
            const data = await fetchProjects();
            setProjects(data);
            if (data.length > 0) {
            setActiveProject(data[0].id);
            }
        } catch (err) {
            console.error('Ошибка загрузки:', err);
        } finally {
            setLoading(false); // Выполнится в любом случае (и при успехе, и при ошибке)
        }}}, []); // Пустой массив = только при монтировании

    // Функция добавления проекта "Добавить"
    const handleAddProject = async () => {
        try {
        const newName = `Проект ${projects.length + 1}`;
        const newProject = await createProject(newName);
        
        setProjects([...projects, newProject]);
        setActiveProject(newProject.id);
        } catch (err) {
        console.error('Не удалось добавить проект:', err);
        }
    };

    // Функция удаления проекта "Удалить"   
    const handleDeleteProject = async (id: number) => {
        try {
            await deleteProjectApi(id);
        
            const updatedProjects = projects.filter(p => p.id !== id);
            setProjects(updatedProjects);
        
            if (activeProject === id) {
                setActiveProject(updatedProjects.length > 0 ? updatedProjects[0].id : null);
            }
            } catch (err) {
            console.error('Не удалось удалить проект:', err);
        }
    };

    if (loading){
        return <div>Загрузка...</div>;
    }

    return (
        <div>
        <div>
            {projects.map((project) => (
            <button
                key={project.id}
                onClick={() => setActiveProject(project.id)}
                style={{
                fontWeight: activeProject === project.id ? 'bold' : 'normal',
                backgroundColor: activeProject === project.id ? '#ddd' : 'transparent',
                margin: '0 4px',
                padding: '4px 12px',
                }}
            >
                {project.name}
            </button>
            ))}
            <button onClick={handleAddProject}>+ Новый проект</button>
        </div>

        <hr />

        <div style={{ padding: '20px' }}>
            {projects.find(p => p.id === activeProject) ? (
            <>
                <h2>{projects.find(p => p.id === activeProject)?.name}</h2>
                <button onClick={() => handleDeleteProject(activeProject!)}>
                Удалить проект
                </button>
            </>
            ) : (
            <p>Нет активных проектов. Создайте новый!</p>
            )}
        </div>
        </div>
    );
    }