// ------ ИМПОРТЫ ---------------------------------------------------------------
import { Project } from "../api";

// ------ КОНФИГУРАЦИЯ ----------------------------------------------------------
const API_URL = 'http://localhost:5001';

// ------ GET: ПОЛУЧИТЬ ВСЕ ПРОЕКТЫ ---------------------------------------------
export const fetchProjects = async (): Promise<Project[]> => {
  const response = await fetch(`${API_URL}/projects`);
  if (!response.ok) throw new Error('Ошибка сети');
  return response.json();
};

// ------ POST: СОЗДАТЬ НОВЫЙ ПРОЕКТ --------------------------------------------
export const createProject = async (name: string): Promise<Project> => {
  const response = await fetch(`${API_URL}/projects`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name }),
  });
  if (!response.ok) throw new Error('Ошибка создания');
  return response.json();
};

// ------ DELETE: УДАЛИТЬ ПРОЕКТ ------------------------------------------------
export const deleteProjectApi = async (id: number): Promise<void> => {
  const response = await fetch(`${API_URL}/projects/${id}`, {
    method: 'DELETE',
  });
  if (!response.ok) throw new Error('Ошибка удаления');
};