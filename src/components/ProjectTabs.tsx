import { useState, useEffect } from 'react';
import { Project } from '../services/api/api.ts';
import { fetchProjects, createProject, deleteProjectApi } from '../services/api/components/projects.ts';

export default function ProjectTabs() {

  // ------ СОСТОЯНИЯ (STATE) -------------------------------------------------
  const [projects, setProjects] = useState<Project[]>([]);
  const [activeId, setActiveId] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);

  // ------ ЗАГРУЗКА ДАННЫХ ПРИ СТАРТЕ ----------------------------------------
  useEffect(() => {
    const loadData = async () => {
    try {
        const data = await fetchProjects();
        setProjects(data);
        if (data.length > 0) {
        setActiveId(data[0].id);
        }
    } catch (err) {
        console.error('Ошибка загрузки:', err);
    } finally {
        setLoading(false);
    }
    };

    loadData();
  }, []);

  // ------ ДОБАВЛЕНИЕ НОВОГО ПРОЕКТА -----------------------------------------
  const handleAddProject = async () => {
    try {
        const newName = `Проект ${projects.length + 1}`;
        const newProject = await createProject(newName);
        setProjects([...projects, newProject]);
        setActiveId(newProject.id);
    } catch (err) {
        console.error('Не удалось добавить проект:', err);
    }
};

  // ------ УДАЛЕНИЕ ПРОЕКТА --------------------------------------------------
  const handleDeleteProject = async (id: number) => {
    try {
        await deleteProjectApi(id);
        const updatedProjects = projects.filter(p => p.id !== id);
        setProjects(updatedProjects);
        if (activeId === id) {
            setActiveId(updatedProjects.length > 0 ? updatedProjects[0].id : null);
        }
    } catch (err) {
        console.error('Не удалось удалить проект:', err);
    }
  };

  // ------ ПОДГОТОВКА ДАННЫХ ДЛЯ РЕНДЕРА -------------------------------------
  if (loading) return <div>Загрузка проектов...</div>;
  const activeProject = projects.find(p => p.id === activeId);

  // ------ РЕНДЕРИНГ ИНТЕРФЕЙСА ----------------------------------------------
return (
    <div>
    {/* Вкладки проектов */}
    <div>
        {projects.map((project) => (
        <button
            key={project.id}
            onClick={() => setActiveId(project.id)}
            style={{
            fontWeight: activeId === project.id ? 'bold' : 'normal',
            backgroundColor: activeId === project.id ? '#ddd' : 'transparent',
            margin: '0 4px',
            padding: '4px 12px',
            }}
        >
            {project.name}
        </button>
        ))}
        <button onClick={handleAddProject}>+</button>
    </div>

    <hr />

    {/* Контент активного проекта */}
    <div style={{ padding: '20px' }}>
        {activeProject ? (
        <>
            <h2>{activeProject.name}</h2>
            <button onClick={() => handleDeleteProject(activeId!)}>
            Удалить проект
            </button>
            <p>Здесь будет содержимое проекта.</p>
        </>
        ) : (
        <p>Нет активных проектов. Создайте новый!</p>
        )}
    </div>
    </div>
);
}