"use client";

import { api } from "@/lib/api";
import { useResource } from "@/lib/use-resource";
import { useState } from "react";
import { type AvailableNumber, NUMBER_CHOICES, type NumberType, type OnboardingState, TRACKER, TRACKER_LABEL, trackerIndex } from "./types";

const button = "rounded-full border border-ink/15 px-4 py-2 text-sm text-ink hover:bg-ink/5 disabled:opacity-50";
const primary = "rounded-full bg-accent-strong px-4 py-2 text-sm text-white disabled:opacity-50";
const field = "min-w-0 rounded-2xl border border-line bg-transparent px-3 py-2 text-sm";

type Profile = {
  legal_business_name: string;
  ein: string;
  business_address: string;
  website_url: string;
  contact_name: string;
  contact_email: string;
  contact_phone: string;
};

const EMPTY_PROFILE: Profile = {
  legal_business_name: "",
  ein: "",
  business_address: "",
  website_url: "https://",
  contact_name: "",
  contact_email: "",
  contact_phone: "",
};

function readable(error: unknown): string {
  const text = error instanceof Error ? error.message : "That did not work";
  try {
    return (JSON.parse(text) as { detail?: string }).detail ?? text;
  } catch {
    return text;
  }
}

/** Guided self-serve path: pick local or toll-free, choose a number, file the carrier profile, then watch status. */
export function NumberOnboarding() {
  const state = useResource<OnboardingState>(() => api("/v1/settings/texting/onboarding"), "sms-onboarding");
  const info = state.data;
  if (!info) return <p className="text-sm text-muted">Loading number setup…</p>;
  if (info.registration_status !== "not_started" && info.registration_status !== "draft") {
    return <StatusCard info={info} onRefresh={state.reload} />;
  }
  return <Wizard start={info} onDone={state.reload} />;
}

function Wizard({ start, onDone }: { start: OnboardingState; onDone: () => void }) {
  const [step, setStep] = useState(1);
  const [kind, setKind] = useState<NumberType>(start.number_type ?? "toll_free");
  const [area, setArea] = useState(start.preferred_area_code);
  const [numbers, setNumbers] = useState<AvailableNumber[]>([]);
  const [picked, setPicked] = useState(start.provisioned_phone_number);
  const [profile, setProfile] = useState<Profile>({
    ...EMPTY_PROFILE,
    legal_business_name: start.legal_business_name,
    business_address: start.business_address,
    website_url: start.website_url || "https://",
    contact_name: start.contact_name,
    contact_email: start.contact_email,
    contact_phone: start.contact_phone,
  });
  const [note, setNote] = useState("");
  const [pending, setPending] = useState(false);

  async function loadNumbers() {
    setNote("");
    setPending(true);
    try {
      const query = new URLSearchParams({ type: kind, area_code: area });
      const result = await api<{ items: AvailableNumber[] }>(`/v1/settings/texting/numbers/available?${query}`);
      setNumbers(result.items);
      setPicked(result.items[0]?.phone_number ?? "");
      setStep(2);
    } catch (error) {
      setNote(readable(error));
    } finally {
      setPending(false);
    }
  }

  async function submit() {
    setNote("");
    setPending(true);
    try {
      await api("/v1/settings/texting/onboarding", {
        method: "POST",
        body: JSON.stringify({
          number_type: kind,
          preferred_area_code: area,
          phone_number: picked,
          ...profile,
        }),
      });
      onDone();
    } catch (error) {
      setNote(readable(error));
    } finally {
      setPending(false);
    }
  }

  return (
    <section aria-label="Get a texting number" className="space-y-4">
      <ol className="flex flex-wrap gap-2 text-xs text-muted">
        {["Number type", "Pick a number", "Business details", "Review"].map((label, index) => (
          <li key={label} className={`rounded-full border px-3 py-1 ${step === index + 1 ? "border-accent text-ink" : "border-line"}`}>
            {index + 1}. {label}
          </li>
        ))}
      </ol>
      {note ? <output className="block text-sm text-ink">{note}</output> : null}
      {step === 1 ? <TypeStep kind={kind} onKind={setKind} onNext={() => setStep(2)} /> : null}
      {step === 2 ? (
        <NumberStep
          kind={kind}
          area={area}
          numbers={numbers}
          picked={picked}
          pending={pending}
          onArea={setArea}
          onPick={setPicked}
          onSearch={loadNumbers}
          onBack={() => setStep(1)}
          onNext={() => setStep(3)}
        />
      ) : null}
      {step === 3 ? <ProfileStep profile={profile} onChange={setProfile} onBack={() => setStep(2)} onNext={() => setStep(4)} /> : null}
      {step === 4 ? (
        <ReviewStep kind={kind} picked={picked} profile={profile} pending={pending} onBack={() => setStep(3)} onSubmit={submit} />
      ) : null}
    </section>
  );
}

function TypeStep({ kind, onKind, onNext }: { kind: NumberType; onKind: (value: NumberType) => void; onNext: () => void }) {
  return (
    <div className="space-y-3">
      <h2 className="text-base font-medium text-ink">Choose a number type</h2>
      <div className="grid gap-3 sm:grid-cols-2">
        {NUMBER_CHOICES.map((choice) => (
          <button
            key={choice.id}
            type="button"
            onClick={() => onKind(choice.id)}
            className={`glass-tile rounded-3xl p-5 text-left ${kind === choice.id ? "ring-2 ring-accent" : ""}`}
          >
            <span className="block text-base font-medium text-ink">{choice.title}</span>
            <span className="mt-1 block text-sm text-accent">{choice.timing}</span>
            <span className="mt-2 block text-sm text-muted">{choice.tradeoff}</span>
          </button>
        ))}
      </div>
      <button type="button" className={primary} onClick={onNext}>
        Continue
      </button>
    </div>
  );
}

function NumberStep({
  kind,
  area,
  numbers,
  picked,
  pending,
  onArea,
  onPick,
  onSearch,
  onBack,
  onNext,
}: {
  kind: NumberType;
  area: string;
  numbers: AvailableNumber[];
  picked: string;
  pending: boolean;
  onArea: (value: string) => void;
  onPick: (value: string) => void;
  onSearch: () => void;
  onBack: () => void;
  onNext: () => void;
}) {
  return (
    <div className="space-y-3">
      <h2 className="text-base font-medium text-ink">{kind === "local" ? "Pick an area code and a number" : "Pick a toll-free number"}</h2>
      <label className="block space-y-1 text-sm text-muted">
        {kind === "local" ? "Area code" : "Toll-free prefix (optional)"}
        <input
          value={area}
          onChange={(event) => onArea(event.target.value)}
          placeholder={kind === "local" ? "303" : "833"}
          className={`${field} w-32`}
        />
      </label>
      <button type="button" className={button} disabled={pending} onClick={onSearch}>
        Show available numbers
      </button>
      <ul className="space-y-2">
        {numbers.map((item) => (
          <li key={item.phone_number}>
            <label className="glass-tile flex items-center gap-3 rounded-2xl px-4 py-3 text-sm">
              <input type="radio" name="sms-number" checked={picked === item.phone_number} onChange={() => onPick(item.phone_number)} />
              <span className="text-ink">{item.friendly_name}</span>
              {item.region ? <span className="text-muted">{item.region}</span> : null}
            </label>
          </li>
        ))}
      </ul>
      <div className="flex gap-2">
        <button type="button" className={button} onClick={onBack}>
          Back
        </button>
        <button type="button" className={primary} disabled={!picked} onClick={onNext}>
          Continue
        </button>
      </div>
    </div>
  );
}

function ProfileStep({
  profile,
  onChange,
  onBack,
  onNext,
}: {
  profile: Profile;
  onChange: (value: Profile) => void;
  onBack: () => void;
  onNext: () => void;
}) {
  const set = (name: keyof Profile) => (event: { target: { value: string } }) => onChange({ ...profile, [name]: event.target.value });
  return (
    <div className="space-y-3">
      <h2 className="text-base font-medium text-ink">Business details for carrier registration</h2>
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="space-y-1 text-sm text-muted">
          Legal business name
          <input value={profile.legal_business_name} onChange={set("legal_business_name")} className={`${field} w-full`} />
        </label>
        <label className="space-y-1 text-sm text-muted">
          EIN
          <input value={profile.ein} onChange={set("ein")} placeholder="12-3456789" className={`${field} w-full`} />
        </label>
        <label className="space-y-1 text-sm text-muted sm:col-span-2">
          Business address
          <input value={profile.business_address} onChange={set("business_address")} className={`${field} w-full`} />
        </label>
        <label className="space-y-1 text-sm text-muted sm:col-span-2">
          Website URL
          <input value={profile.website_url} onChange={set("website_url")} className={`${field} w-full`} />
        </label>
        <label className="space-y-1 text-sm text-muted">
          Authorized contact
          <input value={profile.contact_name} onChange={set("contact_name")} className={`${field} w-full`} />
        </label>
        <label className="space-y-1 text-sm text-muted">
          Contact email
          <input value={profile.contact_email} onChange={set("contact_email")} className={`${field} w-full`} />
        </label>
        <label className="space-y-1 text-sm text-muted">
          Contact phone
          <input value={profile.contact_phone} onChange={set("contact_phone")} className={`${field} w-full`} />
        </label>
      </div>
      <div className="flex gap-2">
        <button type="button" className={button} onClick={onBack}>
          Back
        </button>
        <button type="button" className={primary} onClick={onNext}>
          Continue
        </button>
      </div>
    </div>
  );
}

function ReviewStep({
  kind,
  picked,
  profile,
  pending,
  onBack,
  onSubmit,
}: {
  kind: NumberType;
  picked: string;
  profile: Profile;
  pending: boolean;
  onBack: () => void;
  onSubmit: () => void;
}) {
  return (
    <div className="space-y-3">
      <h2 className="text-base font-medium text-ink">Review and submit</h2>
      <p className="text-sm text-muted">
        {kind === "local" ? "Local number (carrier approval needed)" : "Toll-free number"} · {picked}
      </p>
      <p className="text-sm text-ink">{profile.legal_business_name}</p>
      <p className="text-sm text-muted">
        After you submit, this app creates a public SMS opt-in and privacy page for carriers to review. The consent box on that page starts
        unchecked.
      </p>
      <div className="flex gap-2">
        <button type="button" className={button} onClick={onBack}>
          Back
        </button>
        <button type="button" className={primary} disabled={pending} onClick={onSubmit}>
          Provision number and submit
        </button>
      </div>
    </div>
  );
}

function StatusCard({ info, onRefresh }: { info: OnboardingState; onRefresh: () => void }) {
  const [note, setNote] = useState("");
  const current = trackerIndex(info.registration_status);

  async function refresh() {
    setNote("");
    try {
      const result = await api<{ message?: string }>("/v1/settings/texting/onboarding/refresh", { method: "POST", body: "{}" });
      setNote(result.message ?? "Status refreshed");
      onRefresh();
    } catch (error) {
      setNote(readable(error));
    }
  }

  return (
    <section aria-label="Registration status" className="glass-tile space-y-4 rounded-3xl p-5">
      <h2 className="text-base font-medium text-ink">Number and carrier status</h2>
      <p className="text-sm text-ink">
        {info.provisioned_phone_number || "No number yet"} · {info.registration_label}
      </p>
      {info.ein_last4 ? <p className="text-sm text-muted">EIN ending in {info.ein_last4}</p> : null}
      {info.rejection_reason ? <p className="text-sm text-ink">{info.rejection_reason}</p> : null}
      <ol className="flex flex-wrap gap-2 text-xs">
        {TRACKER.map((key, index) => (
          <li
            key={key}
            className={`rounded-full border px-3 py-1 ${index <= current ? "border-accent text-ink" : "border-line text-muted"}`}
          >
            {TRACKER_LABEL[key]}
          </li>
        ))}
      </ol>
      {info.hosted_policy_url ? (
        <p className="text-sm">
          Hosted SMS opt-in and privacy page:{" "}
          <a className="text-accent underline" href={info.hosted_policy_url}>
            {info.hosted_policy_url}
          </a>
        </p>
      ) : null}
      {info.live_provisioning ? null : (
        <p className="text-sm text-muted">
          Live number purchase is off, so this environment uses a simulated number and does not spend money.
        </p>
      )}
      {note ? <output className="block text-sm text-ink">{note}</output> : null}
      <button type="button" className={button} onClick={refresh}>
        Refresh status
      </button>
    </section>
  );
}
