// Команды вкладок проектов: единая ручка для ProjectTabs и любого другого места.
import { useApp } from "../store";
import { createProject, deleteProjectApi } from "../../api/components/projects";

// Потолок числа проектов — дальше полоса вкладок не вмещает.
export const MAX_PROJECTS = 25;

export async function addProject(): Promise<void> {
  const st = useApp.getState();
  if (st.projects.length >= MAX_PROJECTS) return;
  try {
    const newName = `Проект ${st.projects.length + 1}`;
    const created = await createProject(newName);
    // После await берём стор ЗАНОВО — список мог измениться, пока шёл запрос.
    const cur = useApp.getState();
    cur.setProjects([...cur.projects, created]);
    cur.setActiveProjectId(created.id);
  } catch (err) {
    console.error("Не удалось добавить проект:", err);
  }
}

export async function removeProject(id: number): Promise<void> {
  try {
    await deleteProjectApi(id);
    const st = useApp.getState();
    const index = st.projects.findIndex((p) => p.id === id);
    const updated = st.projects.filter((p) => p.id !== id);
    st.setProjects(updated);
    if (st.activeProjectId === id) {
      const next = updated[index] ?? updated[index - 1] ?? null;
      st.setActiveProjectId(next ? next.id : null);
    }
  } catch (err) {
    console.error("Не удалось удалить проект:", err);
  }
}