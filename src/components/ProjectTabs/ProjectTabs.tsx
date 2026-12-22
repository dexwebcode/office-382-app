import { useState, useEffect } from 'react';
import { Project } from '../../services/api/api.ts';
import { fetchProjects, createProject, deleteProjectApi } from '../../services/api/components/projects.ts';
import './ProjectTabs.css';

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
        if (data.length > 0) setActiveId(data[0].id);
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
      const updated = projects.filter(p => p.id !== id);
      setProjects(updated);
      if (activeId === id) {
        setActiveId(updated.length > 0 ? updated[0].id : null);
      }
    } catch (err) {
      console.error('Не удалось удалить проект:', err);
    }
  };

  // ------ ПОДГОТОВКА ДАННЫХ ДЛЯ РЕНДЕРА -------------------------------------
  if (loading) return <div className="content">Загрузка проектов...</div>;
  const activeProject = projects.find(p => p.id === activeId);

  // ------ РЕНДЕРИНГ ИНТЕРФЕЙСА ----------------------------------------------
  return (
    <>
      {/* Панель вкладок (тёмная полоса сверху) */}
      <div className="tabs-bar">
        {projects.map((project) => (
        <button
            key={project.id}
            className={`tab ${activeId === project.id ? 'active' : ''}`}
            onClick={() => setActiveId(project.id)}
            >
            <span className="tab-favicon" />
            <span className="tab-title">{project.name}</span>
            <span
                className="tab-close"
                onClick={(e) => { e.stopPropagation(); handleDeleteProject(project.id); }}
            >
                ×
            </span>
        </button>
        ))}

        {/* кнопка "+" новой вкладки */}
        <button className="tab-add" onClick={handleAddProject}>+</button>
      </div>

      {/* Белая страница контента */}
      <div className="content">
        {activeProject ? (
          <>
            <h2>{activeProject.name}</h2>
            <p>Здесь будет содержимое проекта.</p>
          </>
        ) : (
          <p>Нет активных проектов. Создайте новый!</p>
        )}
      </div>
    </>
  );
}