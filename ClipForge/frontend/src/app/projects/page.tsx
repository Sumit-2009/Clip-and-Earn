"use client";
import Link from "next/link";
import { useMemo, useState } from "react";
import { Plus, FolderOpen, Search } from "lucide-react";
import { Page } from "@/components/shell";
import { Button, Card, EmptyState, ErrorNote, PageHeader, Segmented, Spinner } from "@/components/ui";
import { ProjectCard } from "@/components/project-card";
import { useApi } from "@/lib/hooks";
import { api, type Project } from "@/lib/api";
import type { Run } from "@/lib/scout";
import { useFeedback } from "@/components/feedback";

export default function Projects() {
  const { confirm, toast } = useFeedback();
  const { data: runs, reload: reloadRuns } = useApi<Run[]>("/autopilot", 5000);
  const [selected, choose] = useState<string[]>([]);
  async function remove() {
    if (
      !(await confirm({
        title: "Delete selected projects?",
        body:
          "Remove " +
          selected.length +
          " project(s), their imported copies and editing data? Original files and exported MP4s stay on disk.",
        confirm: "Delete projects",
        danger: true,
      }))
    )
      return;
    try {
      for (const id of selected) await api.del("/projects/" + id);
      toast("Projects deleted. Exported videos kept.");
    } catch (e) {
      toast((e as Error).message, "bad");
    } finally {
      choose([]);
      await reload();
      await reloadRuns();
    }
  }
  const { data, error, reload } = useApi<Project[]>("/projects", (d) =>
    d?.some((p) => p.status === "processing") ? 2000 : 10000,
  );
  const [q, setQ] = useState("");
  const [filter, setFilter] = useState<"all" | "processing" | "ready" | "gaming">("all");
  const list = useMemo(() => {
    let l = data ?? [];
    if (q) l = l.filter((p) => p.name.toLowerCase().includes(q.toLowerCase()));
    if (filter === "processing") l = l.filter((p) => p.status === "processing");
    if (filter === "ready") l = l.filter((p) => p.status === "ready");
    if (filter === "gaming") l = l.filter((p) => p.settings?.gaming_mode);
    return l;
  }, [data, q, filter]);
  return (
    <Page>
      <PageHeader
        title="My projects"
        subtitle={
          data ? `${data.length} project${data.length === 1 ? "" : "s"} saved on this computer` : undefined
        }
        actions={
          <Link href="/new">
            <Button variant="primary" icon={<Plus className="h-4 w-4" />}>
              New project
            </Button>
          </Link>
        }
      />
      {error && <ErrorNote>{error}</ErrorNote>}
      {!data && !error && <Spinner />}
      {data && data.length === 0 && (
        <Card>
          <EmptyState
            icon={<FolderOpen className="h-6 w-6" />}
            title="No projects yet"
            action={
              <Link href="/new">
                <Button variant="primary">Create a project</Button>
              </Link>
            }
          >
            Projects keep the original video, transcript, analysis, clips and export history.
          </EmptyState>
        </Card>
      )}
      {data && data.length > 0 && (
        <>
          <div className="mb-5 flex flex-wrap items-center gap-3">
            <div className="relative w-72">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-500" />
              <input
                className="field pl-9 py-1.5"
                placeholder="Search projects"
                value={q}
                onChange={(e) => setQ(e.target.value)}
              />
            </div>
            {selected.length > 0 && (
              <button className="sc-link danger" onClick={remove}>
                Delete selected ({selected.length})
              </button>
            )}
            <Segmented
              value={filter}
              onChange={setFilter}
              size="sm"
              options={[
                { value: "all", label: "All" },
                { value: "ready", label: "Ready" },
                { value: "processing", label: "Processing" },
                { value: "gaming", label: "Gaming" },
              ]}
            />
          </div>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            {list.map((p) => {
              const run = runs?.find((r) => r.project_id === p.id);
              return (
                <div key={p.id} className="min-w-0">
                  <ProjectCard p={p} />
                  <div className="flex items-center justify-between gap-2 py-2 text-xs">
                    <label className="flex items-center gap-2 text-ink-400">
                      <input
                        type="checkbox"
                        disabled={p.status === "processing" || run?.status === "running"}
                        checked={selected.includes(p.id)}
                        onChange={() =>
                          choose((ids) =>
                            ids.includes(p.id) ? ids.filter((id) => id !== p.id) : [...ids, p.id],
                          )
                        }
                      />
                      Select
                    </label>
                    {run && (
                      <Link className="sc-link" href={"/results/" + run.id}>
                        {run.status === "completed" ? "View results" : "View progress"}
                      </Link>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </>
      )}
    </Page>
  );
}
