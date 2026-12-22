import { useState, useEffect } from 'react';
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

export default function TitleBar() {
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
      {/* Левая часть: название приложения (зона перетаскивания) */}
      <div className="title-bar-drag">
        <span className="app-title">Office 382</span>
      </div>

      {/* Правая часть: кнопки управления (НЕ перетаскиваются) */}
      <div className="title-bar-controls">
        <button className="control-btn" onClick={handleMinimize} title="Свернуть">
          <svg width="10" height="10" viewBox="0 0 10 10">
            <path d="M0 5h10v1H0z" fill="currentColor" />
          </svg>
        </button>
        
        <button className="control-btn" onClick={handleMaximize} title={isMaximized ? 'Восстановить' : 'Развернуть'}>
          {isMaximized ? (
            // Иконка "Восстановить" (два квадратика)
            <svg width="10" height="10" viewBox="0 0 10 10">
              <path d="M2.5 2.5h5v5h-5z" fill="none" stroke="currentColor" strokeWidth="1" />
              <path d="M0 3.5h6v5H0z" fill="none" stroke="currentColor" strokeWidth="1" />
            </svg>
          ) : (
            // Иконка "Развернуть" (один квадратик)
            <svg width="10" height="10" viewBox="0 0 10 10">
              <path d="M0 0h10v10H0z" fill="none" stroke="currentColor" strokeWidth="1" />
            </svg>
          )}
        </button>
        
        <button className="control-btn close-btn" onClick={handleClose} title="Закрыть">
          <svg width="10" height="10" viewBox="0 0 10 10">
            <path d="M0 0l10 10M10 0L0 10" stroke="currentColor" strokeWidth="1" />
          </svg>
        </button>
      </div>
    </div>
  );
}