// ------ ИМПОРТЫ ---------------------------------------------------------------
import { app, BrowserWindow, Menu, ipcMain } from 'electron';
import { fileURLToPath } from 'url';
import { dirname, join } from 'path';

// В ESM нет __dirname, создаем его вручную
const __filename = fileURLToPath(import.meta.url);
const __dirname = dirname(__filename);

// ------ СОЗДАНИЕ ОКНА ---------------------------------------------------------
let mainWindow;

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1200,
    height: 800,
    minWidth: 800,
    minHeight: 600,
    frame: false, // Убираем стандартные рамки и заголовок ОС
    show: false,  // Показываем окно только после полной загрузки
    webPreferences: {
      nodeIntegration: true,
      contextIsolation: false,
    },
  });

  // Убираем стандартное верхнее меню (File, Edit, View...)
  Menu.setApplicationMenu(null);

  // Загрузка контента
  if (process.env.NODE_ENV === 'development') {
    mainWindow.loadURL('http://localhost:5173');
    mainWindow.webContents.openDevTools(); // Открываем DevTools в режиме разработки
  } else {
    mainWindow.loadFile(join(__dirname, '../dist/index.html'));
  }

  // Показываем окно, когда оно готово (чтобы не было белого экрана при загрузке)
  mainWindow.once('ready-to-show', () => {
    mainWindow.show();
  });

  // Отправляем события изменения размера окна в React (для иконки развернуть/восстановить)
  mainWindow.on('maximize', () => mainWindow.webContents.send('window-maximized'));
  mainWindow.on('unmaximize', () => mainWindow.webContents.send('window-unmaximized'));
}

// ------ IPC: УПРАВЛЕНИЕ ОКНОМ ИЗ REACT ----------------------------------------
ipcMain.on('minimize-window', () => {
  if (mainWindow) mainWindow.minimize();
});

ipcMain.on('maximize-window', () => {
  if (!mainWindow) return;
  if (mainWindow.isMaximized()) {
    mainWindow.unmaximize();
  } else {
    mainWindow.maximize();
  }
});

ipcMain.on('close-window', () => {
  if (mainWindow) mainWindow.close();
});

// ------ ЖИЗНЕННЫЙ ЦИКЛ ПРИЛОЖЕНИЯ ---------------------------------------------
app.whenReady().then(createWindow);

// Закрытие приложения при закрытии всех окон (кроме macOS)
app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') {
    app.quit();
  }
});

// Повторное создание окна при клике на иконку в доке (только macOS)
app.on('activate', () => {
  if (BrowserWindow.getAllWindows().length === 0) {
    createWindow();
  }
});