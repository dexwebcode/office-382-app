// Диалоги: пароль и подтверждение.

import { useState } from "react";
import { Modal } from "../common/Modal";
import { currentPasswordReason, resolvePassword, useApp } from "../../state/store";

export function PasswordDialog() {
  const db = useApp((s) => s.db);
  const [value, setValue] = useState("");
  const [error, setError] = useState(false);
  const reason = currentPasswordReason();

  const submit = async () => {
    if (!db) return;
    const ok = await db.checkPasswordAsync(value);
    if (!ok) {
      setError(true);
      setValue("");
      return;
    }
    resolvePassword(true);
  };

  return (
    <Modal title="Пароль" width={320}>
      <p style={{ marginTop: 0 }}>
        {reason ? <span style={{ whiteSpace: "pre-wrap" }}>{reason}</span> : "Нужен пароль для этого действия."}
      </p>
      <input
        type="password"
        autoFocus
        value={value}
        style={{ width: "100%", fontSize: 16 }}
        onChange={(e) => {
          setValue(e.target.value);
          setError(false);
        }}
        onKeyDown={(e) => e.key === "Enter" && submit()}
      />
      {error && <div className="preview warn">Неверный пароль</div>}
      <div style={{ display: "flex", gap: 8, justifyContent: "flex-end", marginTop: 10 }}>
        <button className="btn" onClick={() => resolvePassword(false)}>
          Отмена
        </button>
        <button className="btn primary" onClick={submit} disabled={!value}>
          OK
        </button>
      </div>
    </Modal>
  );
}

export function ConfirmDialog() {
  const modal = useApp((s) => s.modal);
  const props = (modal?.props ?? {}) as {
    title?: string;
    message?: string;
    okLabel?: string;
    danger?: boolean;
    _resolve?: (ok: boolean) => void;
  };
  const [busy, setBusy] = useState(false);

  return (
    <Modal title={props.title ?? "Подтверждение"} width={420}>
      <div className="preview" style={{ whiteSpace: "pre-wrap" }}>
        {props.message}
      </div>
      <div style={{ display: "flex", gap: 8, justifyContent: "flex-end", marginTop: 10 }}>
        <button className="btn" disabled={busy} onClick={() => props._resolve?.(false)}>
          Отмена
        </button>
        <button
          className={`btn ${props.danger ? "danger" : "primary"}`}
          disabled={busy}
          onClick={() => {
            setBusy(true);
            props._resolve?.(true);
          }}
        >
          {props.okLabel ?? "Да"}
        </button>
      </div>
    </Modal>
  );
}
