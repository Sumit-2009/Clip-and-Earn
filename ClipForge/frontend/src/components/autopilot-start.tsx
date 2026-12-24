"use client";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Link2, Sparkles, Radio } from "lucide-react";
import { Button, Card, ErrorNote } from "@/components/ui";
import { api, type AutopilotRun } from "@/lib/api";
import { useFeedback } from "@/components/feedback";

/** Paste a link (or a file path) and let Autopilot do everything. */
export function AutopilotStart({ compact = false }: { compact?: boolean }) {
  const router = useRouter();
  const { toast } = useFeedback();
  const [source, setSource] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const start = async () => {
    if (!source.trim()) return;
    setBusy(true);
    setErr(null);
    try {
      const run = await api.post<AutopilotRun>("/autopilot", { source: source.trim() });
      toast("Autopilot started: clips will appear as they are finished");
      router.push(`/autopilot?run=${run.id}`);
    } catch (e) {
      setErr((e as Error).message);
      setBusy(false);
    }
  };

  return (
    <Card className={compact ? "p-4" : "border-ember-500/30 bg-ember-500/[0.04] p-5"}>
      <div className="mb-3 flex items-center gap-2 text-[13px] font-semibold">
        <Sparkles className="h-4 w-4 text-ember-400" /> Autopilot
        <span className="font-normal text-ink-400">· Paste an authorized link or local video path</span>
      </div>
      <div className="flex gap-2">
        <div className="relative flex-1">
          <Link2 className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-500" />
          <input
            className="field pl-9"
            placeholder="YouTube link, live stream link, or D:\Videos\file.mp4"
            value={source}
            onChange={(e) => { setSource(e.target.value); setErr(null); }}
            onKeyDown={(e) => e.key === "Enter" && start()}
          />
        </div>
        <Button variant="primary" onClick={start} loading={busy} disabled={!source.trim()} icon={<Sparkles className="h-4 w-4" />}>
          Generate Clips
        </Button>
      </div>
      {err && <div className="mt-3"><ErrorNote>{err}</ErrorNote></div>}
      {!compact && (
        <ul className="mt-3 grid gap-1 text-[12px] text-ink-400 sm:grid-cols-2">
          <li>• Finds the best moments across the whole video</li>
          <li>• 1080×1920 clips with face/facecam framing + animated captions</li>
          <li>• Every file is quality-checked before it&apos;s delivered</li>
          <li className="flex items-center gap-1"><Radio className="h-3 w-3 text-ember-400" /> Live streams are clipped while they&apos;re still live</li>
        </ul>
      )}
    </Card>
  );
}
