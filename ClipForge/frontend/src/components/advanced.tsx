"use client";
import Link from "next/link";
import { RotateCcw, FolderOpen, SlidersHorizontal, ChevronDown } from "lucide-react";
import { defaults, type Options } from "@/lib/scout";

const categories = [
  "Gaming",
  "Podcast",
  "Interview",
  "Vlog",
  "Comedy",
  "Educational",
  "Reaction",
  "Motivation",
  "Storytelling",
];
export function Advanced({ options: o, change }: { options: Options; change: (o: Options) => void }) {
  const update = (key: keyof Options, value: string | number | boolean) => change({ ...o, [key]: value });
  function select(key: keyof Options, title: string, choices: Record<string, string>) {
    return (
      <label>
        {title}
        <select className="field" value={String(o[key])} onChange={(e) => update(key, e.target.value)}>
          {Object.entries(choices).map(([value, text]) => (
            <option key={value} value={value}>
              {text}
            </option>
          ))}
        </select>
      </label>
    );
  }
  function toggle(key: keyof Options, title: string) {
    return (
      <label className="sc-toggle">
        <input type="checkbox" checked={!!o[key]} onChange={(e) => update(key, e.target.checked)} />
        {title}
      </label>
    );
  }
  return (
    <details className="sc-advanced">
      <summary>
        <SlidersHorizontal size={15} />
        Advanced Settings
        <ChevronDown size={15} />
      </summary>
      <section>
        <div className="sc-fields">
          <label>
            Number of clips
            <select className="field" value={o.count} onChange={(e) => update("count", +e.target.value)}>
              {[1, 2, 3, 4, 5].map((n) => (
                <option key={n} value={n}>
                  Up to {n}
                </option>
              ))}
            </select>
          </label>
          <label>
            Minimum duration (s)
            <input
              className="field"
              type="number"
              min={10}
              max={117}
              value={o.min_duration || ""}
              onChange={(e) => update("min_duration", +e.target.value)}
            />
          </label>
          <label>
            Maximum duration (s)
            <input
              className="field"
              type="number"
              min={13}
              max={120}
              value={o.max_duration || ""}
              onChange={(e) => update("max_duration", +e.target.value)}
            />
          </label>
          {select("intelligence", "AI intelligence", {
            auto: "Local AI + automatic fallback",
            rules: "Local heuristics only",
            cloud: "OpenAI · share transcript excerpts",
          })}
          {o.intelligence === "auto" &&
            select("local_model", "Local AI model", {
              qwen3: "Qwen3 1.7B · CPU",
              ollama: "Installed Ollama model",
            })}
          {o.intelligence === "cloud" && (
            <p className="text-xs text-amber-300">
              This run sends selected transcript passages to OpenAI and may incur charges. Configure your key
              in{" "}
              <Link className="underline" href="/settings">
                Settings
              </Link>
              . Video and audio stay local.
            </p>
          )}
          {select("profile", "Processing profile", {
            fast: "Eco · fewer samples, beam 1",
            balanced: "Balanced",
            quality: "Quality",
          })}
          {select("category", "Video category", {
            auto: "Auto Detect",
            ...Object.fromEntries(categories.map((name) => [name.toLowerCase(), name])),
          })}
          {select("aspect", "Aspect ratio", {
            "9:16": "9:16 · Portrait",
            "1:1": "1:1 · Square",
            "16:9": "16:9 · Landscape",
          })}
          {select("resolution", "Output resolution", { "1080": "1080p", "720": "720p" })}
          {select("preset", "Caption style", {
            viral_bold: "Viral Bold",
            hindi_bold: "Hindi Bold",
            karaoke: "Karaoke Highlight",
            bold_highlight: "Bold highlight",
            gaming: "Gaming Impact",
            podcast: "Podcast Professional",
            cinematic: "Cinematic",
            clean_white: "Clean white",
            minimal: "Minimal Clean",
            off: "Off",
          })}
          {select("language", "Spoken language", {
            auto: "Auto-detect",
            en: "English",
            hi: "Hindi",
            hinglish: "Hinglish",
          })}
          {select("caption_script", "Caption text", {
            original: "Original · English / Hindi / mixed",
            roman: "Roman Hinglish",
          })}
          {select("position", "Caption position", {
            bottom: "Lower third",
            middle: "Middle",
            top: "Upper third",
          })}
          {select("device", "Processing device", { auto: "Auto", gpu: "Prefer GPU", cpu: "CPU" })}
          {select("quality", "Processing quality", {
            high: "High",
            balanced: "Balanced",
            small: "Smaller file",
          })}
          <label>
            Output folder
            <input
              className="field"
              value={o.output}
              onChange={(e) => update("output", e.target.value)}
              placeholder="Videos\ClipScout AI"
            />
          </label>
        </div>
        <div className="flex flex-wrap gap-x-8 gap-y-3 py-5">
          {toggle("smart_crop", "Smart cropping")}
          {toggle("tracking", "Face & speaker tracking")}
          {toggle("metadata", "Generate metadata")}
          {toggle("smart_edit", "Smart editing")}
          {o.smart_edit && (
            <>
              {toggle("smart_zoom", "Reaction zoom")}
              {toggle("skip_fillers", "Skip repeated opening fillers")}
              {toggle("silence", "Remove long silences")}
              {toggle("noise_reduction", "Gentle noise reduction")}
              {toggle("hook_overlay", "Opening quote")}
            </>
          )}
        </div>
        {o.preset !== "off" && (
          <details className="mb-4">
            <summary className="cursor-pointer text-sm">Caption details &amp; vocabulary</summary>
            <p className="text-xs text-ink-400 my-3">
              Spoken language guides recognition. Roman Hinglish changes the script. Neither translates
              speech. Preview or correct captions in Edit Clip.
            </p>
            <div className="sc-fields">
              <label>
                Text color
                <input
                  type="color"
                  className="field"
                  value={o.text_color || "#ffffff"}
                  onChange={(e) => update("text_color", e.target.value)}
                />
              </label>
              {!["minimal", "cinematic"].includes(o.preset) && (
                <label>
                  Active color
                  <input
                    type="color"
                    className="field"
                    value={
                      o.highlight_color ||
                      (
                        {
                          gaming: "#39ff14",
                          karaoke: "#ffd60a",
                          podcast: "#7dd3fc",
                          clean_white: "#ffffff",
                        } as Record<string, string>
                      )[o.preset] ||
                      "#ffe14d"
                    }
                    onChange={(e) => update("highlight_color", e.target.value)}
                  />
                </label>
              )}
              <label>
                Size · {o.font_size || "preset"}
                <input
                  className="field"
                  type="range"
                  min={48}
                  max={104}
                  value={o.font_size || 78}
                  onChange={(e) => update("font_size", +e.target.value)}
                />
              </label>
              {["viral_bold", "hindi_bold", "gaming", "bold_highlight"].includes(o.preset) && (
                <>
                  <label>
                    Word pop · {o.animation_strength}%
                    <input
                      className="field"
                      type="range"
                      min={0}
                      max={12}
                      value={o.animation_strength}
                      onChange={(e) => update("animation_strength", +e.target.value)}
                    />
                  </label>
                  {toggle("emphasis", "Emphasize keywords")}
                </>
              )}
              {toggle("corrections", "Apply vocabulary corrections")}
              <label className="col-span-full">
                Vocabulary · one word per line, original=replacement
                <textarea
                  className="field"
                  maxLength={1800}
                  placeholder="pubg=PUBG"
                  value={o.vocabulary}
                  onChange={(e) => update("vocabulary", e.target.value)}
                />
              </label>
            </div>
          </details>
        )}
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-ink-800 pt-4">
          <Link className="sc-link" href="/new">
            <FolderOpen size={15} />
            Import local file
          </Link>
          <button className="sc-link" onClick={() => change({ ...defaults })}>
            <RotateCcw size={14} />
            Restore Defaults
          </button>
        </div>
        <p className="mt-3 text-xs text-ink-400">
          Settings save in this browser. Face tracking needs smart cropping. Only use videos you have
          permission to edit.
        </p>
      </section>
    </details>
  );
}
