"use client";
import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowRight, Clipboard, FolderOpen, LoaderCircle, Sparkles, X } from "lucide-react";
import { api } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { defaults, explain, start, videoId, type Options, type Run, type Metadata } from "@/lib/scout";
import { Advanced } from "@/components/advanced";
import { Recent, RunRow, Thumbnail } from "@/components/scout";

export default function Dashboard() {
  const [source, setSource] = useState("");
  const [options, setOptions] = useState<Options>(defaults);
  const [meta, setMeta] = useState<Metadata>();
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);
  const [found, setFound] = useState<Run>();
  const lock = useRef(false);
  const input = useRef<HTMLInputElement>(null);
  const router = useRouter();
  const { data, error, reload } = useApi<Run[]>("/autopilot?clips=true", 6000);
  const id = videoId(source);
  const existing =
    found || data?.find((r) => id && r.video_id === id && r.status === "completed" && r.clip_count);
  const recent = data
    ?.filter(
      (r, i, all) =>
        ["running", "completed"].includes(r.status) &&
        (!r.video_id ||
          all.findIndex((x) => x.video_id === r.video_id && ["completed", "running"].includes(x.status)) ===
            i),
    )
    .slice(0, 3);
  useEffect(() => {
    const t = setTimeout(async () => {
      try {
        const saved = JSON.parse(localStorage.getItem("scout.defaults") || "{}");
        const state=await api.get<{preferences:{profile:string;output:string}}>("/studio/status").catch(()=>null);
        setOptions({
          ...defaults,
          ...(state?{profile:state.preferences.profile,output:state.preferences.output}:{}),
          ...saved,
          intelligence: saved.intelligence === "rules" ? "rules" : "auto",
        });
      } catch {
        /* defaults are safe */
      }
    }, 0);
    return () => clearTimeout(t);
  }, []);
  useEffect(() => {
    if (!id) return;
    let current = true;
    const timer = setTimeout(async () => {
      try {
        const response = await api.post<Metadata>("/quick/inspect", { source: source.trim() });
        if (current) setMeta(response);
      } catch (e) {
        if (current) setProblem(explain((e as Error).message));
      }
    }, 350);
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [source, id]);
  function change(value: string) {
    if (value === source) return;
    setSource(value);
    setMeta(undefined);
    setProblem("");
    setFound(undefined);
  }
  async function paste() {
    try {
      change((await navigator.clipboard.readText()).trim());
    } catch {
      setProblem("Clipboard access is unavailable. Use Ctrl + V to paste your link.");
    }
    input.current?.focus();
  }
  async function generate() {
    if (lock.current || !id) {
      input.current?.focus();
      return;
    }
    if (
      options.min_duration < 10 ||
      options.max_duration > 120 ||
      options.max_duration < options.min_duration + 3 ||
      !Number.isInteger(options.min_duration) ||
      !Number.isInteger(options.max_duration)
    ) {
      setProblem(
        "In Advanced Settings, choose whole seconds from 10 to 120 with at least 3 seconds between limits.",
      );
      return;
    }
    lock.current = true;
    setBusy(true);
    setProblem("");
    try {
      const run = await start(source.trim(), options, !!existing);
      if (options.intelligence === "cloud" && !run.existing) setOptions({ ...options, intelligence: "auto" });
      if (run.existing) {
        setFound(run);
        setBusy(false);
        lock.current = false;
        return;
      }
      router.push("/results/" + run.id);
    } catch (e) {
      setProblem(explain((e as Error).message));
      lock.current = false;
      setBusy(false);
    }
  }
  return (
    <div className="sc-page sc-home">
      <section className="sc-hero">
        <h1>
          Turn long videos into <span>short clips.</span>
        </h1>
        <p>Paste a YouTube link and let AI find your best moments.</p>
        <div className="sc-url-wrap">
          <form
            className="sc-url"
            onSubmit={(e) => {
              e.preventDefault();
              void generate();
            }}
          >
            <div className="sc-entry">
              <svg width="26" height="20" viewBox="0 0 28 20" fill="none" aria-hidden>
                <rect width="28" height="20" rx="5.8" fill="#ff3239" />
                <path d="M11 5.6 19 10l-8 4.4Z" fill="#fff" />
              </svg>
              <input
                ref={input}
                aria-label="YouTube video link"
                placeholder="Paste a YouTube video link..."
                value={source}
                maxLength={2048}
                onChange={(e) => change(e.target.value)}
                autoComplete="off"
                spellCheck={false}
                disabled={busy}
              />
              {source ? (
                <button
                  type="button"
                  onClick={() => {
                    change("");
                    input.current?.focus();
                  }}
                  aria-label="Clear input"
                >
                  <X size={18} />
                </button>
              ) : (
                <button type="button" onClick={paste}>
                  <Clipboard size={15} />
                  Paste
                </button>
              )}
            </div>
            <button className="sc-btn primary" disabled={!id || busy}>
              {busy ? <LoaderCircle className="animate-spin" size={18} /> : <Sparkles size={18} />}
              {existing ? "Generate again" : "Generate Clips"}
            </button>
          </form>
          {source.trim() && !id && (
            <p role="alert" className="sc-error">
              Paste a YouTube watch, Shorts or youtu.be link to one video.
            </p>
          )}
          {problem && (
            <p role="alert" className="sc-error">
              {problem}
            </p>
          )}
          {id && !meta && !problem && (
            <p role="status" className="sc-hint">
              Reading video details… You can generate now.
            </p>
          )}
          {meta && (
            <div className="sc-row sc-preview">
              <Thumbnail src={meta.thumbnail} duration={meta.duration} />
              <div className="min-w-0">
                <strong>{meta.title}</strong>
                <small>
                  {[meta.uploader, meta.max_height && meta.max_height + "p", meta.cached && "Local copy"]
                    .filter(Boolean)
                    .join(" · ")}
                </small>
              </div>
            </div>
          )}
          {existing && (
            <Link href={"/results/" + existing.id} className="sc-found">
              Already processed · Open existing clips <ArrowRight size={16} />
            </Link>
          )}
          <Advanced
            options={options}
            change={(next) => {
              setOptions(next);
              setProblem("");
              localStorage.setItem(
                "scout.defaults",
                JSON.stringify({
                  ...next,
                  intelligence: next.intelligence === "cloud" ? "auto" : next.intelligence,
                }),
              );
            }}
          />
        </div>
      </section>
      {error && (
        <p className="sc-error">
          {error} <button onClick={reload}>Retry</button>
        </p>
      )}
      {data && !recent?.length && (
        <div className="sc-empty">
          <FolderOpen size={29} />
          <h2>Your workspace is ready</h2>
          <p>Projects and finished clips will appear here.</p>
          {data.length > 0 && (
            <Link className="sc-link" href="/history">
              View previous attempts <ArrowRight size={15} />
            </Link>
          )}
        </div>
      )}
      {!!recent?.length && (
        <>
          <div className="sc-section">
            <h2>Recent projects</h2>
            <Link href="/projects">
              View all <ArrowRight size={15} />
            </Link>
          </div>
          <div className="space-y-3">
            {recent.map((r) => (
              <RunRow key={r.id} run={r} />
            ))}
          </div>
          <Recent runs={data || []} />
        </>
      )}
    </div>
  );
}
