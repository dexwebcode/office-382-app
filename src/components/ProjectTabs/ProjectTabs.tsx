import { useApp } from '../../services/state/store';
import { addProject, removeProject, MAX_PROJECTS } from '../../services/state/commands/projects';
import './ProjectTabs.css';

// Значок стрелки — inline-svg, а не символ «›»: у символа нельзя задать
// толщину, а угол рисуется по центру линии, поэтому его концы отведены от края
// окна viewBox — иначе штрих в 2px обрезался бы рамкой.
function Chevron({ to }: { to: 'left' | 'right' }) {
  return (
    <svg width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="currentColor" strokeWidth="2">
      <path
        d={to === 'right' ? 'M4 2l5 4-5 4' : 'M8 2L3 6l5 4'}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

// ------ ПОЛОСА ВКЛАДОК ПРОЕКТОВ -----------------------------------------------
// ВСЕ вкладки всегда на одной полосе — ничего не прячется и не листается
// окном. Активная держит полный размер --tab-open, остальные сжимаются сами,
// когда места перестаёт хватать (размеры живут в CSS). Стрелки не листают, а
// выбирают соседний проект — по одной вкладке за нажатие, в обе стороны.
export default function ProjectTabs() {
  // Компонент сам читает стор и сам зовёт команды — App не знает ни про список
  // проектов, ни про лимит. Селекторы возвращают ссылки стора, поэтому лишний
  // рендер не появляется. onSelect — это setActiveProjectId: он принимает
  // number | null, вызов с number подходит.
  const projects = useApp((s) => s.projects);
  const activeId = useApp((s) => s.activeProjectId);
  const onSelect = useApp((s) => s.setActiveProjectId);
  const canAdd = projects.length < MAX_PROJECTS;
  const onAdd = () => { void addProject(); };
  const onDelete = (id: number) => { void removeProject(id); };

  const activeIndex = projects.findIndex((project) => project.id === activeId);

  // Горит только та стрелка, за которой реально есть проект
  const canLeft = activeIndex > 0;
  const canRight = activeIndex >= 0 && activeIndex < projects.length - 1;

  const step = (direction: 1 | -1) => {
    const target = projects[activeIndex + direction];
    if (target) onSelect(target.id);
  };

  return (
    <>
      {/* «+» слева от первой вкладки */}
      <button
        className="tab-add"
        onClick={onAdd}
        disabled={!canAdd}
        title={canAdd ? 'Новый проект' : 'Достигнут предел: 25 проектов'}
      >
        <svg width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="currentColor" strokeWidth="2">
          <path d="M6 1v10M1 6h10" />
        </svg>
      </button>

      {/* Счётчик сразу справа от «+»: цифра видна всегда, прямоугольник под ней
          проявляется только под курсором */}
      <span className="tabs-count" title={`Проектов: ${projects.length}`}>
        {projects.length}
      </span>

      <div className="tabs-bar">
        {projects.map((project) => (
          <button
            key={project.id}
            className={`tab ${activeId === project.id ? 'active' : ''}`}
            onClick={() => onSelect(project.id)}
          >
            <span className="tab-title">{project.name}</span>
            {/* Крестик появляется ТОЛЬКО у открытой вкладки: удалять можно то,
                что смотришь, а свёрнутые вкладки остаются чистой ручкой выбора.
                Это span, а не <button>: сама вкладка — уже кнопка, вложенные
                кнопки в HTML запрещены. stopPropagation нужен, чтобы клик не
                дошёл до вкладки и она не «переоткрылась» перед удалением. */}
            {activeId === project.id && (
              <span
                className="tab-close"
                role="button"
                tabIndex={0}
                title="Удалить проект"
                onClick={(e) => {
                  e.stopPropagation();
                  onDelete(project.id);
                }}
                onKeyDown={(e) => {
                  if (e.key !== 'Enter' && e.key !== ' ') return;
                  e.preventDefault();
                  onDelete(project.id);
                }}
              >
                {/* Крестик — inline-svg, как у кнопок окна: у символа «×»
                    толщину не задать, а штрих в 2px обрезался бы краем viewBox,
                    поэтому концы отведены на 3px от границ. */}
                <svg width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="currentColor" strokeWidth="1.8">
                  <path d="M3 3l6 6M9 3L3 9" strokeLinecap="round" />
                </svg>
              </span>
            )}
          </button>
        ))}
      </div>

      {/* Стрелки статичные: всегда в разметке, а когда идти некуда — disabled.
          Монтировать их по условию нельзя: их ширина влияет на то, сколько
          места достанется вкладкам. */}
      <button
        className="tabs-arrow"
        onClick={() => step(-1)}
        disabled={!canLeft}
        title="Предыдущий проект"
      >
        <Chevron to="left" />
      </button>

      <button
        className="tabs-arrow"
        onClick={() => step(1)}
        disabled={!canRight}
        title="Следующий проект"
      >
        <Chevron to="right" />
      </button>
    </>
  );
}
