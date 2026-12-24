"use client";
import clsx from "clsx";
import { Gamepad2 } from "lucide-react";
import type { ProjectSettings } from "@/lib/api";
import { Chip, Label, Segmented, Toggle } from "./ui";

export const DURATION_PRESETS: { id: string; label: string; min: number; max: number; target: number }[] = [
  { id: "auto", label: "20–60s", min: 20, max: 60, target: 35 },
  { id: "15", label: "15s", min: 10, max: 20, target: 15 },
  { id: "30", label: "30s", min: 18, max: 40, target: 30 },
  { id: "45", label: "45s", min: 30, max: 55, target: 45 },
  { id: "60", label: "60s", min: 40, max: 75, target: 60 },
  { id: "90", label: "90s", min: 60, max: 110, target: 90 },
];

export const STYLES: { id: string; label: string }[] = [
  { id: "general", label: "General" },
  { id: "podcast", label: "Podcast" },
  { id: "gaming", label: "Gaming" },
  { id: "interview", label: "Interview" },
  { id: "educational", label: "Educational" },
  { id: "reaction", label: "Reaction" },
  { id: "business", label: "Business" },
  { id: "motivation", label: "Motivation" },
  { id: "storytelling", label: "Storytelling" },
];

const MOMENTS: { id: string; label: string; gaming?: boolean }[] = [
  { id: "funny", label: "Funny" },
  { id: "surprising", label: "Surprising" },
  { id: "opinion", label: "Strong opinions" },
  { id: "story", label: "Stories" },
  { id: "educational", label: "Insights" },
  { id: "emotional", label: "Emotional" },
  { id: "high-energy", label: "High energy" },
  { id: "hook", label: "Strong hooks" },
  { id: "reaction", label: "Reactions", gaming: true },
  { id: "rage", label: "Rage", gaming: true },
  { id: "clutch", label: "Clutch", gaming: true },
  { id: "win", label: "Wins", gaming: true },
  { id: "fail", label: "Fails", gaming: true },
  { id: "jumpscare", label: "Jumpscares", gaming: true },
  { id: "action", label: "Action", gaming: true },
];

export const LANGS: Record<string, string> = {
  auto: "Automatic (including Hinglish)", en: "English", es: "Spanish", fr: "French", de: "German", it: "Italian",
  pt: "Portuguese", nl: "Dutch", hi: "Hindi", hinglish: "Hinglish (Hindi + English)", ja: "Japanese", ko: "Korean", zh: "Chinese", ru: "Russian",
  ar: "Arabic", tr: "Turkish", pl: "Polish", sv: "Swedish", id: "Indonesian", vi: "Vietnamese", uk: "Ukrainian",
};

export function presetFor(s: ProjectSettings): string {
  const p = DURATION_PRESETS.find((d) => d.min === s.min_duration && d.max === s.max_duration && d.target === s.target_duration);
  return p ? p.id : "custom";
}

export function Preferences({ value, onChange, compact }: { value: ProjectSettings; onChange: (v: ProjectSettings) => void; compact?: boolean }) {
  const set = (patch: Partial<ProjectSettings>) => onChange({ ...value, ...patch });
  const preset = presetFor(value);
  const toggleMoment = (id: string) =>
    set({ preferred_moments: value.preferred_moments.includes(id) ? value.preferred_moments.filter((m) => m !== id) : [...value.preferred_moments, id] });
  return (
    <div className="space-y-6">
      <div
        className={clsx(
          "rounded-xl border p-4 transition-colors",
          value.gaming_mode ? "border-ember-500/50 bg-ember-500/6" : "border-ink-800 bg-ink-925",
        )}
      >
        <div className="flex items-start gap-3">
          <Gamepad2 className={clsx("mt-0.5 h-5 w-5", value.gaming_mode ? "text-ember-400" : "text-ink-500")} />
          <div className="flex-1">
            <Toggle
              checked={value.gaming_mode}
              onChange={(v) => set({ gaming_mode: v, style: v ? "gaming" : value.style === "gaming" ? "general" : value.style })}
              label={<span className="font-medium">Gaming Mode</span>}
              hint="For gameplay & livestreams (e.g. GTA): finds reactions, rage, clutch plays and fails from voice energy + on-screen action, keeps the gameplay area, detects your facecam and offers split / overlay layouts."
            />
          </div>
        </div>
      </div>

      <div>
        <Label>Content style</Label>
        <div className="flex flex-wrap gap-1.5">
          {STYLES.map((s) => (
            <Chip key={s.id} active={value.style === s.id} onClick={() => set({ style: s.id, gaming_mode: s.id === "gaming" ? true : value.gaming_mode })}>
              {s.label}
            </Chip>
          ))}
        </div>
      </div>

      <div className={clsx("grid gap-6", compact ? "grid-cols-1" : "md:grid-cols-2")}>
        <div>
          <Label hint={`${value.min_duration}–${value.max_duration}s, aim ${value.target_duration}s`}>Clip length</Label>
          <Segmented
            value={preset}
            onChange={(id) => {
              const p = DURATION_PRESETS.find((d) => d.id === id);
              if (p) set({ min_duration: p.min, max_duration: p.max, target_duration: p.target });
              else set({});
            }}
            options={[...DURATION_PRESETS.map((d) => ({ value: d.id, label: d.label })), { value: "custom", label: "Custom" }]}
          />
          {preset === "custom" || compact ? (
            <div className="mt-3 grid grid-cols-3 gap-2">
              {([
                ["min_duration", "Min (s)"],
                ["target_duration", "Target (s)"],
                ["max_duration", "Max (s)"],
              ] as const).map(([k, l]) => (
                <label key={k} className="text-[11.5px] text-ink-500">
                  {l}
                  <input
                    type="number" min={5} max={900} className="field num mt-1 py-1.5"
                    value={value[k]}
                    onChange={(e) => set({ [k]: Number(e.target.value) } as Partial<ProjectSettings>)}
                  />
                </label>
              ))}
            </div>
          ) : null}
        </div>
        <div>
          <Label hint="Auto scales with video length">Number of clips</Label>
          <div className="flex items-center gap-2">
            <Segmented
              value={value.clip_count == null ? "auto" : "fixed"}
              onChange={(v) => set({ clip_count: v === "auto" ? null : value.clip_count ?? 10 })}
              options={[{ value: "auto", label: "Auto" }, { value: "fixed", label: "Fixed" }]}
            />
            {value.clip_count != null && (
              <input type="number" min={1} max={100} className="field num w-24 py-1.5" value={value.clip_count}
                onChange={(e) => set({ clip_count: Math.max(1, Number(e.target.value)) })} />
            )}
          </div>
          {value.clip_count == null && (
            <div className="mt-3">
              <Label>Clip density</Label>
              <Segmented
                value={value.density}
                onChange={(v) => set({ density: v })}
                options={[
                  { value: "low", label: "Low", title: "≈1 clip per 10 min" },
                  { value: "normal", label: "Normal", title: "≈1 clip per 5 min" },
                  { value: "high", label: "High", title: "≈1 clip per 2.5 min" },
                ]}
              />
            </div>
          )}
        </div>
      </div>

      <div>
        <Label hint="Optional — boosts matching moments">Preferred moments</Label>
        <div className="flex flex-wrap gap-1.5">
          {MOMENTS.filter((m) => !m.gaming || value.gaming_mode).map((m) => (
            <Chip key={m.id} active={value.preferred_moments.includes(m.id)} onClick={() => toggleMoment(m.id)}>{m.label}</Chip>
          ))}
        </div>
      </div>

      <div className="max-w-xs">
        <Label>Spoken language</Label>
        <select className="field" value={value.language} onChange={(e) => set({ language: e.target.value })}>
          {Object.entries(LANGS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
      </div>
    </div>
  );
}
