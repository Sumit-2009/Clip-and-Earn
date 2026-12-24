"use client";
/* eslint-disable @next/next/no-img-element */
import { useState } from "react";
import Link from "next/link";
import {
  ArrowRight,
  ChevronRight,
  Download,
  Film,
  Pencil,
  Play,
  Trash2,
  ChartNoAxesColumn,
  Video,
  CircleCheck,
} from "lucide-react";
import { api, autopilotFile, mediaUrl } from "@/lib/api";
import { time, type Clip, type Run } from "@/lib/scout";
import { useFeedback } from "./feedback";
import { Modal } from "./ui";

export function Thumbnail({ src, duration }: { src?: string; duration?: number }) {
  const [failed, setFailed] = useState("");
  return (
    <div className="sc-thumbnail">
      {src && src !== failed ? (
        <img src={src} referrerPolicy="no-referrer" onError={() => setFailed(src)} alt="" />
      ) : (
        <Video size={22} />
      )}
      {!!duration && <span>{time(duration)}</span>}
    </div>
  );
}

export function sourceImage(r: Run) {
  return r.has_thumb
    ? mediaUrl("/projects/" + r.project_id + "/media/thumb")
    : r.thumbnail || (r.video_id ? "https://i.ytimg.com/vi/" + r.video_id + "/hqdefault.jpg" : undefined);
}

export function RunRow({ run: r }: { run: Run }) {
  return (
    <Link className="sc-row" href={"/results/" + r.id}>
      <Thumbnail src={sourceImage(r)} duration={r.duration} />
      <div className="min-w-0 flex-1">
        <strong>{r.title}</strong>
        <small>
          {[
            r.channel,
            new Date(r.started_at * 1000).toLocaleDateString("en-GB", {
              day: "numeric",
              month: "short",
              year: "numeric",
            }),
          ]
            .filter(Boolean)
            .join("  ·  ")}
        </small>
      </div>
      <div className="sc-row-stats">
        {r.status === "completed" && (
          <small>
            <Film size={15} />
            {r.clip_count} {r.clip_count === 1 ? "clip" : "clips"}
          </small>
        )}
        <span className={"sc-status " + r.status}>
          {r.status === "completed" && <CircleCheck size={13} />}
          {r.status === "running" ? "Processing" : r.status}
        </span>
      </div>
      <ChevronRight size={18} className="text-ink-400" />
    </Link>
  );
}

type Item = { run: Run; clip: Clip };
export function items(runs: Run[]): Item[] {
  return runs.flatMap((run) =>
    run.status === "completed" ? (run.clips || []).map((clip) => ({ run, clip })) : [],
  );
}

export function Player({ run: r, clip: c }: Item) {
  const [broken, setBroken] = useState(false);
  return broken ? (
    <p className="sc-error">This MP4 is missing or unreadable. Check the export folder or generate again.</p>
  ) : (
    <video
      controls
      playsInline
      preload="metadata"
      onError={() => setBroken(true)}
      aria-label={c.title}
      poster={c.thumb ? autopilotFile(r.id, c.thumb) : undefined}
      src={autopilotFile(r.id, c.file)}
    />
  );
}

export function Recent({ runs }: { runs: Run[] }) {
  const [active, setActive] = useState<Item>();
  const clips = items(runs).slice(0, 5);
  if (!clips.length) return null;
  return (
    <>
      <div className="sc-section">
        <h2>Recent clips</h2>
        <Link href="/clips">
          View all <ArrowRight size={15} />
        </Link>
      </div>
      <div className="sc-strip">
        {clips.map(({ clip: c, run: r }) => (
          <button key={r.id + c.file} className="sc-tile" onClick={() => setActive({ run: r, clip: c })}>
            <div>
              {c.thumb && <img loading="lazy" src={autopilotFile(r.id, c.thumb)} alt="" />}
              <span>
                <Play size={17} fill="currentColor" />
              </span>
              <small>{time(c.duration)}</small>
            </div>
            <strong>{c.title}</strong>
          </button>
        ))}
      </div>
      <Modal open={!!active} onClose={() => setActive(undefined)} title="Clip preview" width={398}>
        {active && (
          <div className="sc-modal">
            <Player {...active} />
            <Link className="sc-link" href={"/results/" + active.run.id}>
              Open results <ArrowRight size={16} />
            </Link>
          </div>
        )}
      </Modal>
    </>
  );
}

export function ClipCard({
  run: r,
  clip: c,
  selected,
  toggle,
  refresh,
}: Item & { selected?: boolean; toggle?: () => void; refresh: () => void }) {
  const { confirm, toast } = useFeedback();
  const fields: [string, string][] = [
    ["Title", c.title],
    ["Alternative", c.alternative || ""],
    ["Hook", c.hook || ""],
    ["Description", c.description || ""],
    ["Hashtags", c.hashtags?.join(" ") || ""],
  ];
  const copy = async (text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      toast("Copied to clipboard");
    } catch {
      toast("Clipboard blocked. Select the text and press Ctrl+C.", "bad");
    }
  };
  async function remove() {
    if (
      !(await confirm({
        title: "Delete clip?",
        body: "Remove this clip from the project and library? Your exported MP4 will stay on disk.",
        confirm: "Delete Clip",
        danger: true,
      }))
    )
      return;
    try {
      await api.del("/autopilot/" + r.id + "/clips/" + encodeURIComponent(c.file));
      if (selected) toggle?.();
      refresh();
      toast("Removed from your library. MP4 kept on disk.");
    } catch (e) {
      toast((e as Error).message, "bad");
    }
  }
  return (
    <article className={"sc-card" + (selected ? " picked" : "")}>
      <div className="relative">
        <Player run={r} clip={c} />
        {toggle && (
          <label className="sc-check">
            <input type="checkbox" checked={selected} onChange={toggle} aria-label={"Select " + c.title} />
          </label>
        )}
      </div>
      <div className="sc-card-info">
        <div className="flex items-center justify-between gap-1">
          <span className="text-xs text-ink-300">
            {time(c.duration)} · {time(c.at_seconds)} – {time(c.end)}
          </span>
          {c.score != null && (
            <span className="sc-score" title="Highlight score from content analysis">
              <ChartNoAxesColumn size={14} />
              {c.score.toFixed(1)}
            </span>
          )}
        </div>
        <h3>{c.title}</h3>
        <p>
          {(c.reason || c.hook || "").replace(
            /; ([a-z])/g,
            (_, letter: string) => ". " + letter.toUpperCase(),
          )}
        </p>
        {c.analysis && (
          <details className="text-xs text-ink-300">
            <summary className="cursor-pointer">
              Score details · {c.analysis.review ? "AI + local signals" : "Local signals"}
            </summary>
            <div className="my-3 space-y-1">
              <div className="capitalize">
                {c.analysis.label && c.analysis.label + " candidate · "}
                {c.category} · {c.analysis.confidence} confidence
              </div>
              {Object.entries(c.analysis.signals).map(([key, value]) => (
                <div key={key} className="flex justify-between capitalize">
                  <span>{key}</span>
                  <span>{value.toFixed(1)}</span>
                </div>
              ))}
              {Object.entries(c.analysis.penalties).map(([key, value]) => (
                <div key={key} className="text-amber-300">
                  {key} −{value}
                </div>
              ))}
              <div>{c.analysis.evidence.join(" · ")}</div>
            </div>
          </details>
        )}
        {!!c.description && (
          <details className="text-xs text-ink-300">
            <summary className="cursor-pointer">Post text &amp; hashtags</summary>
            {fields
              .filter(([, text]) => text)
              .map(([label, text]) => (
                <div key={label} className="my-2 break-words">
                  <button type="button" className="sc-link" onClick={() => copy(text)}>
                    Copy {label.toLowerCase()}
                  </button>
                  <div>{text}</div>
                </div>
              ))}
            <button
              type="button"
              className="sc-link"
              onClick={() => copy([...fields.map(([, text]) => text), c.reason].filter(Boolean).join("\n\n"))}
            >
              Copy complete metadata
            </button>
          </details>
        )}
        <a className="sc-btn primary" href={autopilotFile(r.id, c.file) + "&download=true"} download>
          <Download size={16} />
          Download MP4
        </a>
        <div className="flex items-center justify-between gap-2">
          {c.clip_id && r.project_id && (
            <Link className="sc-link" href={"/projects/" + r.project_id + "/clips/" + c.clip_id}>
              <Pencil size={14} />
              Edit Clip
            </Link>
          )}
          <button className="sc-link danger" onClick={remove} aria-label="Delete Clip" title="Delete Clip">
            <Trash2 size={15} />
          </button>
        </div>
      </div>
    </article>
  );
}
