"use client";
import Link from "next/link";
import { ListVideo, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import type { Run } from "@/lib/scout";
import { RunRow } from "@/components/scout";
import { useFeedback } from "@/components/feedback";

export default function History() {
  const { data, error, reload } = useApi<Run[]>("/autopilot", 4000);
  const { confirm, toast } = useFeedback();
  async function remove(r: Run) {
    if (
      !(await confirm({
        title: "Remove from History?",
        body: "The project and exported files will stay on your computer. This removes the run and its results page.",
        confirm: "Remove",
        danger: true,
      }))
    )
      return;
    try {
      await api.del("/autopilot/" + r.id);
      await reload();
    } catch (e) {
      toast((e as Error).message, "bad");
    }
  }
  return (
    <div className="sc-page">
      <div className="sc-title">
        <h1 className="mr-auto">History</h1>
        <Link className="sc-link" href="/autopilot">
          Autopilot
        </Link>
        <Link className="sc-btn" href="/queue">
          <ListVideo size={16} />
          Processing queue
        </Link>
      </div>
      {error && (
        <p className="sc-error">
          {error} <button onClick={reload}>Retry</button>
        </p>
      )}
      {data && !data.length && <div className="sc-empty">Your processing history will appear here.</div>}
      <div className="space-y-3">
        {data?.map((r) => (
          <div className="flex items-center gap-2" key={r.id}>
            <RunRow run={r} />
            {r.status !== "running" && (
              <button className="sc-link danger" aria-label="Remove from history" onClick={() => remove(r)}>
                <Trash2 size={16} />
              </button>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
