import { useEffect } from 'react';

// ------ МОДУЛЬ ПАНЕЛИ ВКЛАДОК С ПРОЕКТАМИ ------------------------------------
import ProjectTabs from './components/ProjectTabs/ProjectTabs';

// ------ МОДУЛЬ ЗАГРУЗКИ ДАННЫХ ПРИ СТАРТЕ ------------------------------------
import { bootstrapProjects } from './services/state/bootstrap';
import { useApp } from './services/state/store';

// -----------------------------------------------------------------------------
import TitleBar from './components/TitleBar/TitleBar';

// ------ CSS ------------------------------------------------------------------
import './test-App.css';

export default function App() {
  // ------ СОСТОЯНИЕ ИЗ СТОРА (КЛАДЁТ ЕГО ТУДА BOOTSTRAP) ------------------------
  const loading = useApp((s) => s.projectsLoading);
  // find возвращает тот же объект из массива — ссылка стабильна, стор не
  // дёргает лишний рендер, когда меняется что-то несвязанное.
  const activeProject = useApp((s) => s.projects.find((p) => p.id === s.activeProjectId));

  // ------ ЗАГРУЗКА ДАННЫХ ПРИ СТАРТЕ: ОДНА ФУНКЦИЯ ------------------------------
  useEffect(() => { void bootstrapProjects(); }, []);

  // ------ РЕНДЕРИНГ -------------------------------------------------------------
  // Вкладки полностью самодостаточны: сами читают стор и зовут команды.
  // Добавление/удаление/лимит живут в commands/projects — App о них не знает.
  return (
    <div className="app-shell">
      <TitleBar>
        <ProjectTabs />
      </TitleBar>

      <div className="app-body">
        <div className="content">
          {loading ? (
            <p>Загрузка проектов...</p>
          ) : activeProject ? (
            <>
              <h2>{activeProject.name}</h2>
              <p>Здесь будет содержимое проекта.</p>
            </>
          ) : (
            <p>Нет активных проектов.</p>
          )}
        </div>
      </div>
    </div>
  );
}