// Диспетчер диалогов: рендерит активное модальное окно.

import { useApp } from "../../state/store";
import { Modal } from "../common/Modal";
import { PasswordDialog, ConfirmDialog } from "./BasicDialogs";
import { NewBatchDialog } from "./NewBatchDialog";
import { TypeEditorDialog, TypeSelectDialog } from "./TypeEditorDialog";
import { SplitDialog } from "./SplitDialog";
import { ItemInfoDialog } from "./ItemInfoDialog";
import { FullTableDialog } from "./FullTableDialog";
import { DataDialog, ExtraParamsDialog, RefsEditorDialog, SettingsDialog } from "./SettingsDialogs";
import { commands } from "../../state/commands";
import { DateField } from "../common/Calendar";
import { fmtDt, parseDt } from "../../core/datetime";
import { useState } from "react";

function StartTpPickDialog() {
  const modal = useApp((s) => s.modal);
  const props = (modal?.props ?? {}) as { batchId: number; itemId: number };
  const [value, setValue] = useState(fmtDt(new Date(), true));
  return (
    <Modal
      title="Начало ТП"
      width={380}
      footer={
        <>
          <button className="btn" onClick={() => useApp.getState().closeModal()}>Отмена</button>
          <button
            className="btn primary"
            onClick={() => {
              const d = parseDt(value);
              if (d) commands.startTpAt(props.batchId, props.itemId, d);
            }}
          >
            Начать ТП
          </button>
        </>
      }
    >
      <div className="form-grid">
        <label>Дата и время</label>
        <DateField value={value} withTime onSave={setValue} />
      </div>
    </Modal>
  );
}

export function Dialogs() {
  const modal = useApp((s) => s.modal);
  if (!modal) return null;
  switch (modal.kind) {
    case "password":
      return <PasswordDialog />;
    case "confirm":
      return <ConfirmDialog />;
    case "newBatch":
      return <NewBatchDialog />;
    case "typeEditor":
      return <TypeEditorDialog />;
    case "typeSelect":
      return <TypeSelectDialog />;
    case "split":
      return <SplitDialog />;
    case "itemInfo":
      return <ItemInfoDialog />;
    case "fullTable":
      return <FullTableDialog />;
    case "settings":
      return <SettingsDialog />;
    case "refsEditor":
      return <RefsEditorDialog />;
    case "extraParams":
      return <ExtraParamsDialog />;
    case "data":
      return <DataDialog />;
    case "startTpPick":
      return <StartTpPickDialog />;
    default:
      return null;
  }
}
