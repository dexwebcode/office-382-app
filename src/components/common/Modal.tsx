import { useEffect, type ReactNode } from "react";
import { resolvePassword, useApp } from "../../state/store";

interface Props {
  title: string;
  children: ReactNode;
  footer?: ReactNode;
  width?: number;
  onClose?: () => void;
}

export function Modal({ title, children, footer, width = 560, onClose }: Props) {
  const closeModal = useApp((s) => s.closeModal);
  const close = () => {
    if (onClose) onClose();
    else closeModal();
  };
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      const modal = useApp.getState().modal;
      if (modal?.kind === "password") resolvePassword(false); // отказ, а не закрытие окна
      else if (modal?.kind === "confirm") {
        const resolve = (modal.props?._resolve as ((ok: boolean) => void) | undefined);
        resolve?.(false);
        closeModal();
      } else close();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  return (
    <div className="modal-backdrop" onMouseDown={(e) => e.target === e.currentTarget && close()}>
      <div className="modal" style={{ width }}>
        <div className="modal-head">
          {title}
          <button className="close" onClick={close} title="Закрыть">
            ✕
          </button>
        </div>
        <div className="modal-body">{children}</div>
        {footer && <div className="modal-foot">{footer}</div>}
      </div>
    </div>
  );
}

export function ErrorText({ text }: { text: string | null }) {
  if (!text) return null;
  return <div className="preview warn" style={{ whiteSpace: "pre-wrap" }}>{text}</div>;
}
