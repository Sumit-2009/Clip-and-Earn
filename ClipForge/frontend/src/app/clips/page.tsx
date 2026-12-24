"use client";
import Link from "next/link";
import { useState } from "react";
import { Library } from "lucide-react";
import { useApi } from "@/lib/hooks";
import type { Run } from "@/lib/scout";
import { ClipCard, items } from "@/components/scout";

export default function MyClips() {
  const { data, error, reload } = useApi<Run[]>("/autopilot?clips=true", 12000);
  const [q, setQ] = useState("");
  const clips = items(data || []).filter(({ run, clip }) =>
    (run.title + " " + clip.title).toLowerCase().includes(q.toLowerCase()),
  );
  return (
    <div className="sc-page">
      <div className="sc-title">
        <h1 className="mr-auto">My Clips</h1>
        <input
          type="search"
          aria-label="Search clips"
          className="field !w-auto"
          placeholder="Search clips"
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
        <Link className="sc-btn" href="/library">
          <Library size={16} />
          Editor library
        </Link>
      </div>
      {error && (
        <p className="sc-error">
          {error} <button onClick={reload}>Retry</button>
        </p>
      )}
      {!error && data && !clips.length && (
        <div className="sc-empty">{q ? "No matching clips." : "Your generated clips will appear here."}</div>
      )}
      <div className="sc-grid">
        {clips.map(({ run, clip }) => (
          <ClipCard run={run} clip={clip} key={run.id + clip.file} refresh={reload} />
        ))}
      </div>
    </div>
  );
}
