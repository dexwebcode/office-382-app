import { useEffect, useState } from 'react';
import ProjectTabs from './components/ProjectTabs/ProjectTabs';
import TitleBar from './components/TitleBar/TitleBar';
import { Project } from './services/api/api.ts';
import { createProject, deleteProjectApi, fetchProjects } from './services/api/components/projects.ts';
import './test-App.css';

// Потолок числа проектов: дальше полоса вкладок перестаёт вмещать их целиком.
const MAX_PROJECTS = 25;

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
    // 25-й — последний: проверка и в обработчике, и в кнопке (она тухнет), чтобы
    // лимит нельзя было обойти клавиатурой
    if (projects.length >= MAX_PROJECTS) return;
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
      // Позиция удаляемого в СТАРОМ списке: после filter() на этом же индексе
      // стоит следующий проект, а на индекс левее — предыдущий.
      const index = projects.findIndex(p => p.id === id);
      const updated = projects.filter(p => p.id !== id);
      setProjects(updated);
      if (activeId === id) {
        // Следующий, если он был; иначе предыдущий; иначе списка нет.
        const next = updated[index] ?? updated[index - 1] ?? null;
        setActiveId(next ? next.id : null);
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
          canAdd={projects.length < MAX_PROJECTS}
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
