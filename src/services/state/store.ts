// Глобальное состояние приложения (zustand).

import { create } from "zustand";
import type { Database } from "../../db/database";
import { saveToStorage } from "../../db/persistence";
import type { Project } from "../api/api";

export const ALL = "Все";

export type ModalKind =
  | "password"
  | "newBatch"
  | "typeEditor"
  | "typeSelect"
  | "split"
  | "itemInfo"
  | "fullTable"
  | "settings"
  | "refsEditor"
  | "extraParams"
  | "data"
  | "confirm"
  | "renameItem"
  | "renameBatch"
  | "startTpPick"
  | "calendar"
  | null;

export interface ModalState {
  kind: ModalKind;
  // произвольные параметры конкретного диалога
  props?: Record<string, unknown>;
}

export interface ConfirmProps {
  title: string;
  message: string;
  okLabel?: string;
  danger?: boolean;
}

interface AppState {
  db: Database | null;
  version: number;
  ready: boolean;

  currentTypeId: number | null;
  selectedItemId: number | null;
  multiSel: number[];
  search: string;
  statusFilter: string;
  tilesWidth: number;
  statsHeight: number;

  modal: ModalState | null;
  menu: { x: number; y: number; kind: "item" | "plan" | "area" | "batch"; itemId: number | null; extra?: MenuItem[] } | null;
  toast: string | null;

  // ------ ПРОЕКТЫ (бывшие useState из App) -------------------------------------
  projects: Project[];
  activeProjectId: number | null;
  projectsLoading: boolean;

  init: (db: Database) => void;
  setDb: (db: Database) => void;
  refresh: () => void;
  setCurrentType: (id: number | null) => void;
  selectItem: (id: number | null) => void;
  setMultiSel: (ids: number[]) => void;
  setSearch: (s: string) => void;
  setStatusFilter: (s: string) => void;
  setTilesWidth: (w: number) => void;
  setStatsHeight: (h: number) => void;
  openModal: (modal: ModalState) => void;
  closeModal: () => void;
  openMenu: (menu: AppState["menu"]) => void;
  closeMenu: () => void;
  showToast: (text: string) => void;
  clearToast: () => void;

  // ------ ПРОЕКТЫ: сеттеры ------------------------------------------------------
  setProjects: (projects: Project[]) => void;
  setActiveProjectId: (id: number | null) => void;
  setProjectsLoading: (loading: boolean) => void;
}

export interface MenuItem {
  label?: string;
  disabled?: boolean;
  danger?: boolean;
  separator?: boolean;
  submenu?: MenuItem[];
  onClick?: () => void;
}

export const useApp = create<AppState>((set, get) => ({
  db: null,
  version: 0,
  ready: false,

  currentTypeId: null,
  selectedItemId: null,
  multiSel: [],
  search: "",
  statusFilter: ALL,
  tilesWidth: 500,
  statsHeight: 460,

  modal: null,
  menu: null,
  toast: null,

  // ------ ПРОЕКТЫ ---------------------------------------------------------------
  projects: [],
  activeProjectId: null,
  projectsLoading: true, // true на старте — App покажет «Загрузка...»

  init: (db) => {
    set({ db, ready: true, version: get().version + 1 });
  },
  setDb: (db) => {
    set({ db, version: get().version + 1 });
  },
  refresh: () => set({ version: get().version + 1 }),
  setCurrentType: (id) => set({ currentTypeId: id, selectedItemId: null, multiSel: [], search: "", statusFilter: ALL }),
  selectItem: (id) => {
    const cur = get().multiSel;
    set({ selectedItemId: id, multiSel: id === null ? [] : cur.length && cur.includes(id) ? cur : [] });
  },
  setMultiSel: (ids) => set({ multiSel: ids }),
  setSearch: (s) => set({ search: s }),
  setStatusFilter: (s) => set({ statusFilter: s }),
  setTilesWidth: (w) => set({ tilesWidth: w }),
  setStatsHeight: (h) => set({ statsHeight: h }),
  openModal: (modal) => set({ modal }),
  closeModal: () => set({ modal: null }),
  openMenu: (menu) => set({ menu }),
  closeMenu: () => set({ menu: null }),
  showToast: (text) => set({ toast: text }),
  clearToast: () => set({ toast: null }),

  // ------ ПРОЕКТЫ: сеттеры ------------------------------------------------------
  setProjects: (projects) => set({ projects }),
  setActiveProjectId: (activeProjectId) => set({ activeProjectId }),
  setProjectsLoading: (projectsLoading) => set({ projectsLoading }),
}));

/** Каждое изменение базы -> версия + автосохранение (с дебаунсом). Подключается один раз. */
export function wirePersistence(db: Database) {
  let timer: number | undefined;
  db.subscribe(() => {
    const st = useApp.getState();
    st.refresh();
    window.clearTimeout(timer);
    timer = window.setTimeout(() => saveToStorage(db), 400);
  });
}

// ------------------------------------------------------------------- пароль
type PwResolver = (ok: boolean) => void;
let pwQueue: Array<{ reason: string; resolve: PwResolver }> = [];

/** Запросить пароль (диалог откроется в UI). Возвращает true, если ввели верный. */
export function requestPassword(reason = ""): Promise<boolean> {
  return new Promise<boolean>((resolve) => {
    pwQueue.push({ reason, resolve });
    useApp.getState().openModal({ kind: "password" });
  });
}

export function currentPasswordReason(): string {
  return pwQueue[0]?.reason ?? "";
}

export function resolvePassword(ok: boolean) {
  const req = pwQueue.shift();
  if (req) req.resolve(ok);
  if (!pwQueue.length) useApp.getState().closeModal();
}

// ------------------------------------------------------------ подтверждения
export function requestConfirm(props: ConfirmProps): Promise<boolean> {
  return new Promise<boolean>((resolve) => {
    useApp.getState().openModal({
      kind: "confirm",
      props: { ...props, _resolve: resolve } as Record<string, unknown>,
    });
  });
}