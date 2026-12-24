"use client";
import { useMemo, useState } from "react";
import { ListChecks, Trash2 } from "lucide-react";
import { Page } from "@/components/shell";
import { Button, Card, EmptyState, ErrorNote, PageHeader, Segmented, SectionTitle, Spinner } from "@/components/ui";
import { JobRow } from "@/components/jobs";
import { useFeedback } from "@/components/feedback";
import { api, isActive, type Job } from "@/lib/api";
import { useApi } from "@/lib/hooks";

export default function Queue() {
  const { toast } = useFeedback();
  const { data, error, reload } = useApi<Job[]>("/jobs", (d) => (d?.some((j) => isActive(j.status)) ? 1200 : 5000));
  const [kind, setKind] = useState<"all" | "process" | "render" | "previews" | "zip">("all");
  const list = useMemo(() => (data ?? []).filter((j) => kind === "all" || j.kind === kind), [data, kind]);
  const active = list.filter((j) => isActive(j.status));
  const done = list.filter((j) => !isActive(j.status));
  return (
    <Page>
      <PageHeader
        title="Processing queue"
        subtitle="Analysis jobs and renders run in the background — two lanes, so exports never wait for a long analysis."
        actions={done.length > 0 && (
          <Button variant="ghost" icon={<Trash2 className="h-3.5 w-3.5" />} onClick={async () => { await api.del("/jobs"); toast("Cleared finished jobs", "info"); reload(); }}>
            Clear finished
          </Button>
        )}
      />
      {error && <ErrorNote>{error}</ErrorNote>}
      {!data && !error && <Spinner />}
      {data && (
        <>
          <Segmented className="mb-5" value={kind} onChange={setKind} options={[
            { value: "all", label: "All" }, { value: "process", label: "Analysis" }, { value: "render", label: "Exports" }, { value: "previews", label: "Previews" }, { value: "zip", label: "ZIP" },
          ]} />
          {list.length === 0 ? (
            <Card><EmptyState icon={<ListChecks className="h-6 w-6" />} title="Queue is empty">Jobs appear here when you import a video or export clips.</EmptyState></Card>
          ) : (
            <div className="space-y-8">
              {active.length > 0 && (
                <section>
                  <SectionTitle>Running & queued · {active.length}</SectionTitle>
                  <div className="space-y-2">{active.map((j) => <JobRow key={j.id} job={j} onChange={reload} />)}</div>
                </section>
              )}
              {done.length > 0 && (
                <section>
                  <SectionTitle>History</SectionTitle>
                  <div className="space-y-2">{done.map((j) => <JobRow key={j.id} job={j} onChange={reload} />)}</div>
                </section>
              )}
            </div>
          )}
        </>
      )}
    </Page>
  );
}
