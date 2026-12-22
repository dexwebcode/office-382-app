import { useEffect, useRef } from "react";
import { useApp } from "../../state/store";
import type { MenuItem } from "../../state/store";

export function ContextMenu() {
  const menu = useApp((s) => s.menu);
  const closeMenu = useApp((s) => s.closeMenu);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!menu) return;
    const onDown = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) closeMenu();
      else if (e.button === 0) closeMenu();
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") closeMenu();
    };
    window.addEventListener("mousedown", onDown, true);
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("mousedown", onDown, true);
      window.removeEventListener("keydown", onKey);
    };
  }, [menu, closeMenu]);

  if (!menu) return null;

  const x = Math.min(menu.x, window.innerWidth - 260);
  const y = Math.min(menu.y, window.innerHeight - 40);

  const renderItem = (item: MenuItem, key: number): React.ReactNode => {
    if (item.separator) return <div key={key} className="sep" />;
    const label = item.label ?? "";
    if (item.submenu && item.submenu.length) {
      return (
        <div key={key} className="sub-wrap">
          <div className="item arrow" style={item.disabled ? { opacity: 0.5 } : undefined}>
            {label}
          </div>
          <div className="submenu">
            {item.submenu.map((sub, i) => renderItem(sub, i))}
          </div>
        </div>
      );
    }
    return (
      <div
        key={key}
        className={`item${item.danger ? " danger" : ""}${item.disabled ? " disabled" : ""}`}
        onClick={() => {
          if (item.disabled) return;
          closeMenu();
          item.onClick?.();
        }}
      >
        {label}
      </div>
    );
  };

  return (
    <div className="ctx-menu" style={{ left: x, top: y }} ref={ref} onContextMenu={(e) => e.preventDefault()}>
      {menu.extra?.map((item, i) => renderItem(item, i))}
    </div>
  );
}

/** Простой построитель пунктов меню — используется в плитках/таблице. */
export function openItemMenu(x: number, y: number, itemId: number, items: MenuItem[]) {
  useApp.getState().openMenu({ x, y, kind: "item", itemId, extra: items });
}
