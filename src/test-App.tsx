import { useEffect, useState } from 'react';
import ProjectTabs from './components/ProjectTabs/ProjectTabs';
import TitleBar from './components/TitleBar/TitleBar';
import { Project } from './services/api/api.ts';
import { createProject, deleteProjectApi, fetchProjects } from './services/api/components/projects.ts';
import './test-App.css';

export default function App() {
  // ------ СОСТОЯНИЯ (ОБЩИЕ ДЛЯ ШАПКИ И СТРАНИЦЫ) -------------------------------
  // Список проектов лежит здесь, а не в ProjectTabs: вкладки стоят в шапке окна,
  // страница контента — под шапкой. Эти два куска больше не в одном компоненте,
  // поэтому и знать, какой проект открыт, должен кто-то один — общий родитель.
  const [projects, setProjects] = useState<Project[]>([]);
  const [activeId, setActiveId] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);

  // ------ ЗАГРУЗКА ДАННЫХ ПРИ СТАРТЕ ------------------------------------------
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

  // ------ ДОБАВЛЕНИЕ НОВОГО ПРОЕКТА --------------------------------------------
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

  // ------ УДАЛЕНИЕ ПРОЕКТА -----------------------------------------------------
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

  const activeProject = projects.find(p => p.id === activeId);

  // ------ РЕНДЕРИНГ ИНТЕРФЕЙСА -------------------------------------------------
  return (
    <div className="app-shell">
      {/* Одна тёмная строка на всё окно: вкладки проектов, справа кнопки окна */}
      <TitleBar>
        <ProjectTabs
          projects={projects}
          activeId={activeId}
          onSelect={setActiveId}
          onAdd={handleAddProject}
        />
      </TitleBar>

      {/* Белая страница выбранного проекта */}
      <div className="app-body">
        <div className="content">
          {loading ? (
            <p>Загрузка проектов...</p>
          ) : activeProject ? (
            <>
              <h2>{activeProject.name}</h2>
              <p>Здесь будет содержимое проекта.</p>
              {/* Удаление живёт на странице проекта: вкладка в шапке только выбирает проект */}
              <button className="btn-danger" onClick={() => handleDeleteProject(activeProject.id)}>
                Удалить проект
              </button>
            </>
          ) : (
            <p>Нет активных проектов. Создайте новый!</p>
          )}
        </div>
      </div>
    </div>
  );
}
