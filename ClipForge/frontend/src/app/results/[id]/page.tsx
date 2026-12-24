"use client";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import {
  ArrowLeft,
  ChevronDown,
  Download,
  FolderOpen,
  RotateCcw,
  X,
  CircleCheck,
  LoaderCircle,
} from "lucide-react";
import { api, mediaUrl } from "@/lib/api";
import { useApi, useNow } from "@/lib/hooks";
import { explain, start, time, type Run } from "@/lib/scout";
import { useFeedback } from "@/components/feedback";
import { ClipCard, sourceImage, Thumbnail } from "@/components/scout";

function Details({ run: r }: { run: Run }) {
  return (
    <details className="sc-logs">
      <summary>
        View processing details <ChevronDown size={15} />
      </summary>
      <pre>
        {[r.error, ...(r.log_tail || []), r.folder, r.config?.device && JSON.stringify(r.config, null, 2)]
          .filter(Boolean)
          .join("\n")}
      </pre>
    </details>
  );
}

function Progress({ run: r }: { run: Run }) {
  const now = useNow(true);
  const pct = r.progress ? Math.round(r.progress * 100) : null;
  return (
    <div className="sc-progress">
      <div className="sc-section">
        <h2 className="flex items-center gap-2">
          <LoaderCircle className="animate-spin text-ember-400" size={19} />
          {r.stage}
        </h2>
        <span>{time(Math.max(0, now - r.started_at))} elapsed</span>
      </div>
      <ol className="sc-milestones" aria-label="Overall progress">
        <li data-done={!!r.has_thumb}>Source</li>
        <li data-done={r.analysis_complete}>Analysis</li>
        <li data-done={!!r.total && r.clip_count === r.total}>
          Exports{r.total ? " · " + r.clip_count + "/" + r.total : ""}
        </li>
      </ol>
      <div role="progressbar" aria-label="Current job" aria-valuenow={pct ?? undefined} className="sc-bar">
        <div
          className={pct == null ? "animate-indeterminate w-1/3" : ""}
          style={pct != null ? { width: pct + "%" } : undefined}
        />
      </div>
      <p aria-live="polite">{r.phase}</p>
      <div className="flex flex-wrap gap-3">
        {pct != null && (
          <span>
            {pct}% of {r.total ? "current render" : "analysis"}
          </span>
        )}
        {!!r.eta && <span>Current job · ~{time(r.eta)} left</span>}
        <span>
          {r.clip_count}
          {r.total ? " / " + r.total : ""} clips ready
        </span>
        <span>
          {r.device?.replace("cuda", "GPU · CUDA").replace(/^cpu$/, "CPU") ||
            "Device · " + (r.config?.device || "auto")}
        </span>
      </div>
    </div>
  );
}

export default function Results() {
  const { id } = useParams<{ id: string }>();
  const {
    data: r,
    error,
    reload,
  } = useApi<Run>("/autopilot/" + id, (d) => (d && d.status !== "running" ? undefined : 1200));
  const [metadata, setMetadata] = useState(false);
  const [sort, setSort] = useState("score");
  const [selected, setSelected] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const router = useRouter();
  const { toast, confirm } = useFeedback();
  async function action(kind: "retry" | "stop" | "again" | "reveal") {
    if (!r || busy) return;
    if (
      kind === "stop" &&
      !(await confirm({
        title: "Cancel processing?",
        body: "You can retry later from History. Finished exports are kept.",
        confirm: "Cancel processing",
        danger: true,
      }))
    )
      return;
    setBusy(true);
    try {
      const next =
        kind === "again"
          ? r.video_id
            ? await start(
                r.source,
                {
                  ...r.config,
                  intelligence: r.config?.intelligence === "cloud" ? "auto" : r.config?.intelligence,
                },
                true,
              )
            : await api.post<Run>("/autopilot", { source: r.source })
          : await api.post<Run>("/autopilot/" + r.id + "/" + kind);
      if (kind === "again" || kind === "retry") {
        setSelected([]);
        router.push("/results/" + next.id);
      } else await reload();
    } catch (e) {
      toast(explain((e as Error).message), "bad");
    } finally {
      setBusy(false);
    }
  }
  if (error)
    return (
      <div className="sc-page">
        <p className="sc-error">{error}</p>
        <button className="sc-btn" onClick={reload}>
          Retry
        </button>
      </div>
    );
  if (!r || r.id !== id) return <div className="sc-page">Loading project…</div>;
  const clips = [...r.clips].sort((a, b) =>
    sort === "duration" ? (b.duration || 0) - (a.duration || 0) : (b.score || 0) - (a.score || 0),
  );
  const archive = mediaUrl("/autopilot/" + id + "/archive") + "?metadata=" + metadata;
  const running = r.status === "running";
  const done = r.status === "completed";
  return (
    <div className="sc-page sc-results">
      <Link className="sc-link" href="/">
        <ArrowLeft size={15} />
        Return to dashboard
      </Link>
      <div className="sc-title">
        <Thumbnail src={sourceImage(r)} duration={r.duration} />
        <div className="min-w-0 flex-1">
          <h1>{r.title}</h1>
          <p>
            {[
              r.channel,
              r.ai?.used
                ? (r.ai.provider === "openai" ? "Cloud AI" : "Local AI") +
                  " · " +
                  r.ai.model +
                  (r.ai.cached ? " · cached" : "")
                : r.ai?.provider === "heuristics"
                  ? "Local heuristics"
                  : "",
              done && r.device ? "Whisper · " + (r.device === "cuda" ? "GPU" : "CPU") : "",
              done ? r.clip_count + " clips ready" : running ? "Processing on this computer" : r.status,
            ]
              .filter(Boolean)
              .join(" · ")}
          </p>
        </div>
        {done && clips.length > 0 && (
          <a className="sc-btn primary" href={archive} download>
            <Download size={17} />
            Download All
          </a>
        )}
      </div>
      {r.ai?.error && <p className="my-2 text-xs text-amber-300">{r.ai.error}</p>}
      {running && <Progress run={r} />}
      {!done && !running && (
        <div className="sc-error">
          {r.status === "stopped"
            ? "Processing stopped. You can retry from the saved project."
            : explain(r.error || "Processing was interrupted. Retry this project.")}
        </div>
      )}
      {done && !!r.missing && (
        <p className="sc-error">
          {r.missing} exported file(s) missing. Check your export folder or generate again.
        </p>
      )}
      {!!r.summary?.failed && (
        <p className="sc-error">
          {r.summary.failed} clip(s) failed export checks. Only verified clips are available.
        </p>
      )}
      <div className="sc-tools">
        {done ? (
          <>
            <label className="sc-toggle">
              <input type="checkbox" checked={metadata} onChange={(e) => setMetadata(e.target.checked)} />
              Include text in ZIP
            </label>
            <button className="sc-btn" onClick={() => action("reveal")} disabled={busy}>
              <FolderOpen size={16} />
              Open export folder
            </button>
            <button className="sc-btn" disabled={busy} onClick={() => action("again")}>
              <RotateCcw size={15} />
              Generate again
            </button>
            {r.project_id && (
              <Link className="sc-link" href={"/projects/" + r.project_id}>
                Open project
              </Link>
            )}
            {selected.length > 0 && (
              <a
                className="sc-btn primary"
                href={archive + "&files=" + encodeURIComponent(selected.join(","))}
                download
              >
                <Download size={16} />
                Download selected ({selected.length})
              </a>
            )}
            <select
              aria-label="Sort clips"
              className="field ml-auto !w-auto"
              value={sort}
              onChange={(e) => setSort(e.target.value)}
            >
              <option value="score">Highlight score</option>
              <option value="duration">Duration</option>
            </select>
          </>
        ) : running ? (
          <>
            <Link className="sc-btn" href="/">
              Continue browsing
            </Link>
            <button className="sc-link danger" onClick={() => action("stop")} disabled={busy}>
              <X size={16} />
              Cancel processing
            </button>
          </>
        ) : (
          <>
            <button className="sc-btn primary" onClick={() => action("retry")} disabled={busy}>
              <RotateCcw size={16} />
              Retry job
            </button>
            <Link href="/" className="sc-link">
              Change source or settings
            </Link>
          </>
        )}
      </div>
      {done &&
        (clips.length ? (
          <>
            <p className="sc-hint flex items-center gap-2">
              <CircleCheck size={15} />
              Highlight scores rank moments within this video. They don’t predict views.
            </p>
            <div className="sc-grid">
              {clips.map((c) => (
                <ClipCard
                  key={c.file}
                  run={r}
                  clip={c}
                  refresh={reload}
                  selected={selected.includes(c.file)}
                  toggle={() =>
                    setSelected((s) => (s.includes(c.file) ? s.filter((f) => f !== c.file) : [...s, c.file]))
                  }
                />
              ))}
            </div>
          </>
        ) : (
          <div className="sc-empty">No remaining clips in this project.</div>
        ))}
      <Details run={r} />
    </div>
  );
}
