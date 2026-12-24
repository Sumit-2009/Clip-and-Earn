"use client";
import { Sparkles, SlidersHorizontal, Check } from "lucide-react";

const ROWS: [string, string, string][] = [
  ["You provide", "Just a link or a file path", "Source + preferences (style, length, count, moments, captions)"],
  ["Choosing clips", "Automatic: the best moments are kept", "You review every suggestion, select / reject, add your own"],
  ["Editing", "None needed (smart framing + captions applied)", "Full editor: trim, reframe, layouts, caption styling, text"],
  ["Output", "Finished, numbered clips in Videos\\Clipped Videos\\<title>", "Exports you choose, in data\\exports (Clip Library)"],
  ["Live streams", "Yes, clips while the stream is still live", "Finished recordings / VODs only"],
  ["Best for", "Long streams & “just give me clips”", "Polished posts where you want control"],
];

/** Explains the two ways to make clips. Both use the same engine; projects from Autopilot also show
 *  up in My Projects, so any Autopilot clip can still be opened in the editor and re-exported. */
export function ModeCompare({ open = false }: { open?: boolean }) {
  return (
    <details open={open} className="group rounded-xl border border-ink-800 bg-ink-900">
      <summary className="flex cursor-pointer list-none items-center gap-2 px-4 py-3 text-[13px]">
        <span className="font-medium">Autopilot or New Project, what&apos;s the difference?</span>
        <span className="text-ink-500">Same AI engine, different amount of control.</span>
        <span className="ml-auto text-[12px] text-ink-500 group-open:hidden">Show</span>
      </summary>
      <div className="overflow-x-auto border-t border-ink-800 px-4 py-3">
        <table className="w-full min-w-[620px] text-left text-[12.5px]">
          <thead>
            <tr className="text-ink-400">
              <th className="w-32 py-1.5 font-medium" />
              <th className="py-1.5 font-semibold text-ink-100"><Sparkles className="mr-1.5 inline h-3.5 w-3.5 text-ember-400" />Autopilot</th>
              <th className="py-1.5 font-semibold text-ink-100"><SlidersHorizontal className="mr-1.5 inline h-3.5 w-3.5 text-info" />New Project</th>
            </tr>
          </thead>
          <tbody>
            {ROWS.map(([k, a, b]) => (
              <tr key={k} className="border-t border-ink-850 align-top">
                <td className="py-1.5 pr-3 text-ink-500">{k}</td>
                <td className="py-1.5 pr-4 text-ink-200">{a}</td>
                <td className="py-1.5 text-ink-200">{b}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="mt-2 flex items-start gap-1.5 text-[12px] text-ink-400">
          <Check className="mt-0.5 h-3.5 w-3.5 shrink-0 text-ok" />
          Autopilot runs also appear in My Projects, so you can open any of its clips in the editor later and re-export it.
        </p>
      </div>
    </details>
  );
}
