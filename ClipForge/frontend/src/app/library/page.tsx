"use client";
import Link from "next/link";
import { useMemo, useState } from "react";
import { Film, Download, FolderOpen, Trash2, Package, Pencil, Search } from "lucide-react";
import { Page } from "@/components/shell";
import { Badge, Button, Card, EmptyState, ErrorNote, PageHeader, Segmented, Spinner } from "@/components/ui";
import { useFeedback } from "@/components/feedback";
import { api, mediaUrl, type Clip, type ExportRow } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { fmtAgo, fmtBytes, fmtDuration, fmtTime } from "@/lib/format";

function ExportCard({ e, onDelete }: { e: ExportRow; onDelete: () => void }) {
  const [play, setPlay] = useState(false);
  const vertical = e.settings.aspect === "9:16";
  return (
    <div className="flex flex-col overflow-hidden rounded-[var(--radius-card)] border border-ink-800 bg-ink-900">
      <div className={`relative bg-black ${vertical ? "aspect-[9/16]" : e.settings.aspect === "1:1" ? "aspect-square" : "aspect-video"}`}>
        {e.exists ? (
          <video src={mediaUrl(`/exports/${e.id}/file`)} preload="metadata" controls={play} onClick={() => setPlay(true)}
            className="h-full w-full object-contain cursor-pointer" onPlay={() => setPlay(true)} />
        ) : (
          <div className="flex h-full items-center justify-center text-[12px] text-ink-500">File was moved or deleted</div>
        )}
      </div>
      <div className="p-3">
        <div className="truncate text-[13px] font-medium" title={e.filename}>{e.clip_title}</div>
        <div className="mt-0.5 truncate text-[11.5px] text-ink-500">{e.project_name}</div>
        <div className="num mt-1.5 flex flex-wrap gap-1.5 text-[11px] text-ink-400">
          <Badge>{String(e.settings.aspect ?? "")}</Badge><Badge>{String(e.settings.resolution ?? "")}p</Badge>
          <span>{fmtDuration(e.duration)}</span><span>· {fmtBytes(e.file_size)}</span>
        </div>
        <div className="mt-2.5 flex items-center gap-1">
          {e.exists && (
            <>
              <a href={mediaUrl(`/exports/${e.id}/file?download=true`)}><Button size="sm" icon={<Download className="h-3 w-3" />}>Download</Button></a>
              <Button size="icon" variant="ghost" title="Show in Explorer" onClick={() => api.post(`/exports/${e.id}/reveal`)}><FolderOpen className="h-3.5 w-3.5" /></Button>
            </>
          )}
          {e.clip_exists && <Link href={`/projects/${e.project_id}/clips/${e.clip_id}`}><Button size="icon" variant="ghost" title="Open in editor"><Pencil className="h-3.5 w-3.5" /></Button></Link>}
          <Button size="icon" variant="ghost" title="Delete" className="ml-auto" onClick={onDelete}><Trash2 className="h-3.5 w-3.5" /></Button>
        </div>
        <div className="mt-1.5 text-[11px] text-ink-600">{fmtAgo(e.created_at)}</div>
      </div>
    </div>
  );
}

export default function Library() {
  const { toast, confirm } = useFeedback();
  const [tab, setTab] = useState<"exports" | "selected">("exports");
  const [q, setQ] = useState("");
  const exportsQ = useApi<ExportRow[]>("/exports", 8000);
  const selectedQ = useApi<Clip[]>("/clips?status=selected", 8000);
  const exportsList = useMemo(() => (exportsQ.data ?? []).filter((e) => !q || `${e.clip_title} ${e.project_name} ${e.filename}`.toLowerCase().includes(q.toLowerCase())), [exportsQ.data, q]);
  const selList = useMemo(() => (selectedQ.data ?? []).filter((c) => !q || `${c.title} ${c.project_name}`.toLowerCase().includes(q.toLowerCase())), [selectedQ.data, q]);

  const del = async (e: ExportRow) => {
    const r = await confirm({ title: "Remove export?", body: <>Remove “{e.filename}” from the library. You can also delete the MP4 file from disk.</>, confirm: "Delete file too", danger: true, extra: { label: "Remove from library only", value: "keep" } });
    if (!r) return;
    await api.del(`/exports/${e.id}?delete_file=${r === "confirm"}`);
    toast(r === "confirm" ? "Export deleted" : "Removed from library");
    exportsQ.reload();
  };
  const zipAll = async () => {
    try {
      await api.post("/exports/zip", { export_ids: exportsList.filter((e) => e.exists).map((e) => e.id), name: "clipforge-library" });
      toast("Packing ZIP — download it from the Processing Queue", "info");
    } catch (e) { toast((e as Error).message, "bad"); }
  };

  return (
    <Page wide>
      <PageHeader title="Clip library" subtitle="Every exported short and every clip you selected, across all projects."
        actions={tab === "exports" && exportsList.some((e) => e.exists) && <Button icon={<Package className="h-3.5 w-3.5" />} onClick={zipAll}>ZIP {q ? "shown" : "all"}</Button>} />
      <div className="mb-5 flex flex-wrap items-center gap-3">
        <Segmented value={tab} onChange={setTab} options={[
          { value: "exports", label: `Exported${exportsQ.data ? ` ${exportsQ.data.length}` : ""}` },
          { value: "selected", label: `Selected clips${selectedQ.data ? ` ${selectedQ.data.length}` : ""}` },
        ]} />
        <div className="relative w-72">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-500" />
          <input className="field pl-9 py-1.5" placeholder="Search" value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
      </div>
      {tab === "exports" && (
        <>
          {exportsQ.error && <ErrorNote>{exportsQ.error}</ErrorNote>}
          {!exportsQ.data && !exportsQ.error && <Spinner />}
          {exportsQ.data && exportsList.length === 0 && (
            <Card><EmptyState icon={<Film className="h-6 w-6" />} title="No exports yet">Open a project, select clips and export them — finished MP4s show up here.</EmptyState></Card>
          )}
          <div className="grid grid-cols-2 gap-4 md:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 2xl:grid-cols-6">
            {exportsList.map((e) => <ExportCard key={e.id} e={e} onDelete={() => del(e)} />)}
          </div>
        </>
      )}
      {tab === "selected" && (
        <>
          {!selectedQ.data && <Spinner />}
          {selectedQ.data && selList.length === 0 && (
            <Card><EmptyState icon={<Film className="h-6 w-6" />} title="No selected clips">Select clips in a project to collect them here.</EmptyState></Card>
          )}
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
            {selList.map((c) => (
              <Link key={c.id} href={`/projects/${c.project_id}/clips/${c.id}`} className="flex gap-3 rounded-[var(--radius-card)] border border-ink-800 bg-ink-900 p-2.5 hover:border-ink-700">
                <div className="relative aspect-video w-36 shrink-0 overflow-hidden rounded-md bg-ink-875">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  {c.has_thumb && <img src={mediaUrl(`/clips/${c.id}/media/thumb`, c.updated_at)} alt="" className="h-full w-full object-cover" />}
                </div>
                <div className="min-w-0 py-0.5">
                  <div className="line-clamp-2 text-[13px] font-medium">{c.title}</div>
                  <div className="mt-1 truncate text-[11.5px] text-ink-500">{c.project_name}</div>
                  <div className="num mt-1 text-[11.5px] text-ink-400">{fmtTime(c.start)} · {Math.round(c.duration)}s · {c.exports.length ? `${c.exports.length} export${c.exports.length > 1 ? "s" : ""}` : "not exported"}</div>
                </div>
              </Link>
            ))}
          </div>
        </>
      )}
    </Page>
  );
}
