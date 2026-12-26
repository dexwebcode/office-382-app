import { useEffect } from 'react';

// ------ модуль панели вкладок с проектами ------------------------------------
import ProjectTabs from './components/ProjectTabs/ProjectTabs';

// ------ модуль загрузки данных при старте ------------------------------------
import { bootstrapProjects } from './services/state/bootstrap';
import { useApp } from './services/state/store';

// -----------------------------------------------------------------------------
// ?
import TitleBar from './components/TitleBar/TitleBar';

// ------ css ------------------------------------------------------------------
import './App.css';

export default function App() {

  // ------ состояние из store -------------------------------------------------
  const loading = useApp((s) => s.projectsLoading);

  const activeProject = useApp((s) => s.projects.find((p) => p.id === s.activeProjectId));

  // ------ загрузка данных при старте ----------------------------------------
  useEffect(() => { void bootstrapProjects(); }, []);

  // ------ рендеринг ---------------------------------------------------------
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