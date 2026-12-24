"use client";
import clsx from "clsx";
import { CheckCircle2, AlertTriangle, Info } from "lucide-react";
import { createContext, useCallback, useContext, useRef, useState, type ReactNode } from "react";
import { Button, Modal } from "./ui";

type ToastTone = "ok" | "bad" | "info";
interface Toast { id: number; text: string; tone: ToastTone }
interface ConfirmOpts {
  title: string;
  body?: ReactNode;
  confirm?: string;
  danger?: boolean;
  extra?: { label: string; value: string };
}

const Ctx = createContext<{
  toast: (text: string, tone?: ToastTone) => void;
  confirm: (o: ConfirmOpts) => Promise<string | false>;
} | null>(null);

export function FeedbackProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const [dlg, setDlg] = useState<ConfirmOpts | null>(null);
  const resolver = useRef<((v: string | false) => void) | null>(null);
  const seq = useRef(0);

  const toast = useCallback((text: string, tone: ToastTone = "ok") => {
    const id = ++seq.current;
    setToasts((t) => [...t, { id, text, tone }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), tone === "bad" ? 7000 : 3500);
  }, []);

  const confirm = useCallback((o: ConfirmOpts) => {
    setDlg(o);
    return new Promise<string | false>((res) => {
      resolver.current = res;
    });
  }, []);

  const close = (v: string | false) => {
    resolver.current?.(v);
    resolver.current = null;
    setDlg(null);
  };

  return (
    <Ctx.Provider value={{ toast, confirm }}>
      {children}
      <div className="pointer-events-none fixed bottom-4 right-4 z-[60] flex flex-col gap-2">
        {toasts.map((t) => (
          <div
            key={t.id}
            className={clsx(
              "pointer-events-auto animate-in flex max-w-sm items-start gap-2.5 rounded-lg border px-3.5 py-2.5 text-[13px] shadow-xl",
              "bg-ink-850 border-ink-700",
            )}
          >
            {t.tone === "ok" && <CheckCircle2 className="mt-px h-4 w-4 shrink-0 text-ok" />}
            {t.tone === "bad" && <AlertTriangle className="mt-px h-4 w-4 shrink-0 text-bad" />}
            {t.tone === "info" && <Info className="mt-px h-4 w-4 shrink-0 text-info" />}
            <span className="break-words">{t.text}</span>
          </div>
        ))}
      </div>
      <Modal
        open={!!dlg}
        onClose={() => close(false)}
        title={dlg?.title}
        width={460}
        footer={
          <>
            <Button variant="ghost" onClick={() => close(false)}>Cancel</Button>
            {dlg?.extra && <Button onClick={() => close(dlg.extra!.value)}>{dlg.extra.label}</Button>}
            <Button variant={dlg?.danger ? "danger" : "primary"} onClick={() => close("confirm")}>
              {dlg?.confirm ?? "Confirm"}
            </Button>
          </>
        }
      >
        <div className="text-[13.5px] text-ink-300 leading-relaxed">{dlg?.body}</div>
      </Modal>
    </Ctx.Provider>
  );
}

export function useFeedback() {
  const c = useContext(Ctx);
  if (!c) throw new Error("FeedbackProvider missing");
  return c;
}
