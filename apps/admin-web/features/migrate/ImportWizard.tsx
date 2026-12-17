"use client";

import { useEffect, useRef, useState } from "react";
import { ConnectPanel } from "./ConnectPanel";
import { ImportItemCard, type Item } from "./ImportItemCard";
import { PastImports } from "./PastImports";
import { check, commit, detect } from "./api";
import { PULLABLE } from "./connect";
import { SOURCES, type Source, type Target, errorText, pasteToFile, totalReady } from "./wizard";

const button = "rounded-full border border-ink/15 px-5 py-2 text-sm text-ink hover:bg-ink/5 disabled:opacity-50";
const STEPS = ["Where is your data?", "Bring it in", "Check and import"];

/** Three steps: pick where the data lives, drop it in, check it and import. */
export function ImportWizard() {
  const [step, setStep] = useState(1);
  const [source, setSource] = useState<Source | null>(null);
  const [items, setItems] = useState<Item[]>([]);
  const [paste, setPaste] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<{ imported: number } | null>(null);
  const [refresh, setRefresh] = useState(0);
  const counter = useRef(0);

  // Back from a provider's sign-in page: land on step 2 with that source chosen.
  useEffect(() => {
    const result = new URLSearchParams(window.location.search).get("connected");
    if (!result) return;
    const chosen = SOURCES.find((entry) => entry.id === result) ?? null;
    if (chosen && PULLABLE.includes(chosen.id)) {
      setSource(chosen);
      setStep(2);
      setNote(`${chosen.name} is connected. Pull your contacts below.`);
    } else setNote("The account was not connected. You can try again or export a file instead.");
  }, []);

  const patch = (key: string, next: Partial<Item>) =>
    setItems((list) => list.map((item) => (item.key === key ? { ...item, ...next } : item)));

  async function addFiles(files: File[]) {
    setNote("");
    setBusy(true);
    for (const file of files) {
      try {
        const found = await detect(file);
        const added: Item[] = found.sheets.map((sheet) => ({
          key: `item-${++counter.current}`,
          file,
          label: found.sheets.length > 1 ? `${file.name} · ${sheet.name}` : file.name,
          sheet,
          include: sheet.row_count > 0,
          target: sheet.target,
          mapping: sheet.mapping,
        }));
        setItems((list) => [...list, ...added]);
      } catch (error) {
        setNote(`${file.name}: ${errorText(error)}`);
      }
    }
    setBusy(false);
  }

  async function runCheck(item: Item, target: Target, mapping: Record<string, string> | null) {
    patch(item.key, { busy: true, error: "", target, mapping: mapping ?? {} });
    try {
      const result = await check(item.file, item.sheet.index, target, mapping);
      patch(item.key, { busy: false, check: result, mapping: result.mapping });
    } catch (error) {
      patch(item.key, { busy: false, check: undefined, error: errorText(error) });
    }
  }

  async function goCheck() {
    setStep(3);
    setDone(null);
    for (const item of items.filter((entry) => entry.include)) await runCheck(item, item.target, item.mapping);
  }

  async function change(item: Item, next: { target?: Target; mapping?: Record<string, string> }) {
    if (next.target && next.target !== item.target) await runCheck(item, next.target, null);
    else await runCheck(item, item.target, next.mapping ?? item.mapping);
  }

  async function save() {
    setBusy(true);
    setNote("");
    let imported = 0;
    try {
      for (const item of items.filter((entry) => entry.include && entry.check && entry.check.summary.ready > 0)) {
        const result = await commit(item.check?.batch_id ?? "");
        imported += result.imported;
      }
      setDone({ imported });
      setRefresh((value) => value + 1);
    } catch (error) {
      setNote(errorText(error));
    }
    setBusy(false);
  }

  function startOver() {
    setStep(1);
    setSource(null);
    setItems([]);
    setPaste("");
    setDone(null);
    setNote("");
  }

  const included = items.filter((item) => item.include);
  const ready = totalReady(included.map((item) => item.check));
  const checking = included.some((item) => item.busy);

  return (
    <div className="max-w-3xl space-y-5">
      <div>
        <h1 className="display text-4xl">Bring your data in</h1>
        <p className="mt-1 text-sm text-muted">
          Move from your old CRM or spreadsheets in three steps. Nothing is saved until you press Import.
        </p>
      </div>
      <ol aria-label="Steps" className="flex flex-wrap gap-2 text-sm">
        {STEPS.map((name, index) => (
          <li
            key={name}
            aria-current={step === index + 1 ? "step" : undefined}
            className={`rounded-full border px-3 py-1 ${step === index + 1 ? "border-ink text-ink" : "border-ink/15 text-muted"}`}
          >
            {index + 1}. {name}
          </li>
        ))}
      </ol>

      {step === 1 ? (
        <section aria-label="Pick where your data lives" className="space-y-3">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
            {SOURCES.map((item) => (
              <button
                key={item.id}
                type="button"
                aria-pressed={source?.id === item.id}
                onClick={() => setSource(item)}
                className={`glass-tile rounded-3xl p-4 text-left text-sm ${source?.id === item.id ? "ring-2 ring-ink" : ""}`}
              >
                <span className="block font-medium text-ink">{item.name}</span>
                <span className="block text-xs text-muted">
                  {item.group === "crm" ? "CRM or app" : item.group === "file" ? "A file" : "Anything"}
                </span>
              </button>
            ))}
          </div>
          {source ? <p className="rounded-2xl border border-line p-4 text-sm text-muted">{source.how}</p> : null}
          <p className="text-xs text-muted">
            HubSpot, Salesforce and Jobber can connect in one click once they are set up. Every other tool works today by exporting a file.
          </p>
          <button type="button" className={button} disabled={!source} onClick={() => setStep(2)}>
            Continue
          </button>
        </section>
      ) : null}

      {step === 2 ? (
        <section aria-label="Bring it in" className="space-y-3">
          {source && PULLABLE.includes(source.id) ? (
            <ConnectPanel provider={source.id} name={source.name} onFile={(file) => addFiles([file])} />
          ) : null}
          <label className="glass-tile block cursor-pointer rounded-3xl border border-dashed border-ink/30 p-8 text-center text-sm">
            <span className="block font-medium text-ink">Drop files here or tap to choose</span>
            <span className="block text-muted">Excel or CSV, as many as you like, up to 10 MB each</span>
            <input
              type="file"
              multiple
              accept=".csv,.xlsx"
              className="sr-only"
              aria-label="Choose files"
              onChange={(event) => {
                addFiles(Array.from(event.target.files ?? []));
                event.target.value = "";
              }}
            />
          </label>
          {source?.group === "other" || paste ? (
            <div className="space-y-2">
              <textarea
                aria-label="Paste rows"
                value={paste}
                onChange={(event) => setPaste(event.target.value)}
                rows={5}
                placeholder="Paste rows here. The first row is the column names."
                className="w-full rounded-2xl border border-line bg-transparent px-3 py-2 text-sm"
              />
              <button
                type="button"
                className={button}
                disabled={!paste.trim() || busy}
                onClick={() => {
                  addFiles([pasteToFile(paste)]);
                  setPaste("");
                }}
              >
                Use pasted rows
              </button>
            </div>
          ) : (
            <button type="button" className="text-xs text-muted underline" onClick={() => setPaste(" ")}>
              Paste rows instead
            </button>
          )}
          {note ? <output className="block text-sm text-ink">{note}</output> : null}
          {busy ? <p className="text-sm text-muted">Reading your file…</p> : null}
          <ul className="space-y-2">
            {items.map((item) => (
              <li key={item.key} className="glass-tile flex flex-wrap items-center justify-between gap-2 rounded-2xl px-4 py-3 text-sm">
                <label className="flex min-w-0 items-center gap-2">
                  <input type="checkbox" checked={item.include} onChange={(event) => patch(item.key, { include: event.target.checked })} />
                  <span className="min-w-0 break-words">
                    <span className="text-ink">{item.label}</span>
                    <span className="block text-muted">
                      {item.sheet.row_count} rows · looks like {item.target === "leads" ? "leads or customers" : "visits"}
                    </span>
                  </span>
                </label>
                <button
                  type="button"
                  className="text-xs text-muted underline"
                  onClick={() => setItems((list) => list.filter((entry) => entry.key !== item.key))}
                >
                  Remove
                </button>
              </li>
            ))}
          </ul>
          <div className="flex flex-wrap gap-2">
            <button type="button" className={button} onClick={() => setStep(1)}>
              Back
            </button>
            <button type="button" className={button} disabled={included.length === 0 || busy} onClick={goCheck}>
              Check my data
            </button>
          </div>
        </section>
      ) : null}

      {step === 3 ? (
        <section aria-label="Check and import" className="space-y-3">
          {done ? (
            <div className="rounded-3xl border border-ink/30 bg-[var(--card)] p-5 text-sm">
              <p className="font-medium text-ink">Imported {done.imported} rows.</p>
              <p className="mt-1 text-muted">These people were not texted, emailed or called. Texting stays off until they agree to it.</p>
              <button type="button" className={`${button} mt-3`} onClick={startOver}>
                Import something else
              </button>
            </div>
          ) : (
            <>
              <p className="text-sm text-muted">
                We matched your columns automatically. Open a sheet to change a match. Rows that need a fix are skipped.
              </p>
              {items
                .filter((item) => item.include)
                .map((item) => (
                  <ImportItemCard key={item.key} item={item} onChange={(next) => change(item, next)} />
                ))}
              {note ? <output className="block text-sm text-ink">{note}</output> : null}
              <div className="flex flex-wrap gap-2">
                <button type="button" className={button} onClick={() => setStep(2)}>
                  Back
                </button>
                <button type="button" className={button} disabled={ready === 0 || checking || busy} onClick={save}>
                  Import {ready} {ready === 1 ? "row" : "rows"}
                </button>
              </div>
            </>
          )}
        </section>
      ) : null}

      <PastImports refreshKey={refresh} />
    </div>
  );
}
