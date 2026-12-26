import { useApp, wirePersistence } from "./store";
import { loadFromStorage, createDatabase, saveToStorage} from "../../db/persistence";
import { fetchProjects } from "../api/components/projects";

// ------ ЗАГРУЗКА ПРОЕКТОВ ПРИ СТАРТЕ ------------------------------------------
// App просто вызывает bootstrapProjects() — он не знает, откуда берутся
// проекты и как они попадают в стор. Обычный async, не хук.
let projectsStarted: Promise<void> | null = null;

async function runProjects(): Promise<void> {
  if (!useApp.getState().projectsLoading) return; // уже загружено (hot reload)
  try {
    const data = await fetchProjects();
    useApp.getState().setProjects(data);
    if (data.length > 0) useApp.getState().setActiveProjectId(data[0].id);
  } catch (err) {
    console.error('Ошибка загрузки:', err);
  } finally {
    useApp.getState().setProjectsLoading(false);
  }
}

// Повторный вызов вернёт то же обещание, а не сделает второй запрос.
export function bootstrapProjects(): Promise<void> {
  if (!projectsStarted) projectsStarted = runProjects();
  return projectsStarted;
}