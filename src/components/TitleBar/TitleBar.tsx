import { useState, useEffect, type ReactNode } from 'react';
import './TitleBar.css';

// Безопасное получение ipcRenderer (чтобы не падало в обычном браузере)
const getIpcRenderer = () => {
  if (typeof window !== 'undefined' && window.require) {
    try {
      return window.require('electron').ipcRenderer;
    } catch {
      return null;
    }
  }
  return null;
};

type TitleBarProps = {
  // Полоса вкладок приходит сюда из test-App.tsx: шапка окна про проекты ничего не знает
  children?: ReactNode;
};

export default function TitleBar({ children }: TitleBarProps) {
  const [isMaximized, setIsMaximized] = useState(false);
  const ipcRenderer = getIpcRenderer();

  // Слушаем события от Electron, чтобы менять иконку "Развернуть/Восстановить"
  useEffect(() => {
    if (!ipcRenderer) return;

    const handleMaximize = () => setIsMaximized(true);
    const handleUnmaximize = () => setIsMaximized(false);

    ipcRenderer.on('window-maximized', handleMaximize);
    ipcRenderer.on('window-unmaximized', handleUnmaximize);

    return () => {
      ipcRenderer.removeListener('window-maximized', handleMaximize);
      ipcRenderer.removeListener('window-unmaximized', handleUnmaximize);
    };
  }, [ipcRenderer]);

  const handleMinimize = () => ipcRenderer?.send('minimize-window');
  const handleMaximize = () => ipcRenderer?.send('maximize-window');
  const handleClose = () => ipcRenderer?.send('close-window');

  return (
    <div className="title-bar">
      {/* Вкладки проектов — приходят как children. Пустое место справа от них
          остаётся зоной перетаскивания окна (его красит фон .tabs-bar) */}
      {children}

      {/* Правая часть: кнопки управления (НЕ перетаскиваются) */}
      <div className="title-bar-controls">
        <button className="control-btn" onClick={handleMinimize} title="Свернуть">
          {/* Тире внизу, как подчёркивание: полоска 2px прижата к нижнему краю */}
          <svg width="12" height="12" viewBox="0 0 12 12">
            <path d="M1 9h10v2H1z" fill="currentColor" />
          </svg>
        </button>

        <button className="control-btn" onClick={handleMaximize} title={isMaximized ? 'Восстановить' : 'Развернуть'}>
          {isMaximized ? (
            // Иконка "Восстановить" (два квадратика)
            <svg width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M5 1h6v6" />
              <path d="M2 4h6v6H2z" />
            </svg>
          ) : (
            // Иконка "Развернуть" (один квадратик)
            <svg width="12" height="12" viewBox="0 0 12 12">
              <path d="M2 2h8v8H2z" fill="none" stroke="currentColor" strokeWidth="2" />
            </svg>
          )}
        </button>

        <button className="control-btn close-btn" onClick={handleClose} title="Закрыть">
          <svg width="12" height="12" viewBox="0 0 12 12">
            <path d="M2 2l8 8M10 2L2 10" stroke="currentColor" strokeWidth="2" />
          </svg>
        </button>
      </div>
    </div>
  );
}