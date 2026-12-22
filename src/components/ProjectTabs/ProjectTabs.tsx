import { Project } from '../../services/api/api.ts';
import './ProjectTabs.css';

type ProjectTabsProps = {
  projects: Project[];
  activeId: number | null;
  onSelect: (id: number) => void;
  onAdd: () => void;
  onDelete: (id: number) => void;
};

// ------ ПОЛОСА ВКЛАДОК ПРОЕКТОВ -----------------------------------------------
// Только рисует вкладки и сообщает наверх о кликах. Список проектов хранится в
// test-App.tsx: вкладки уехали в шапку окна, а страница контента осталась под
// шапкой — значит у этих двух кусков должен быть один хозяин данных.
export default function ProjectTabs({ projects, activeId, onSelect, onAdd, onDelete }: ProjectTabsProps) {
  return (
    <div className="tabs-bar">
      {projects.map((project) => (
        <button
          key={project.id}
          className={`tab ${activeId === project.id ? 'active' : ''}`}
          onClick={() => onSelect(project.id)}
        >
          <span className="tab-title">{project.name}</span>
          <span
            className="tab-close"
            onClick={(e) => { e.stopPropagation(); onDelete(project.id); }}
          >
            ×
          </span>
        </button>
      ))}

      {/* кнопка "+" новой вкладки */}
      <button className="tab-add" onClick={onAdd}>+</button>
    </div>
  );
}
