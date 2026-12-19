import type { CompanyProfile, SetupOffer, SetupState, TradeOption } from "../types";
import { SetupError, primaryButton, quietButton } from "./SetupFrame";

export function WelcomeScreen({ pending, error, onNext }: { pending: boolean; error: string; onNext: () => void }) {
  return (
    <div className="max-w-xl">
      <h1 className="display text-4xl tracking-tight sm:text-5xl">Welcome</h1>
      <p className="mt-4 text-base leading-relaxed text-muted">
        North Crest can take the first repetitive job off your plate. This takes about a minute.
      </p>
      <SetupError message={error} />
      <button type="button" className={`${primaryButton} mt-8`} disabled={pending} onClick={onNext}>
        Let's start
      </button>
    </div>
  );
}

export function BusinessScreen({
  profile,
  trades,
  error,
  pending,
  onChange,
  onBack,
  onNext,
}: {
  profile: CompanyProfile;
  trades: TradeOption[];
  error: string;
  pending: boolean;
  onChange: (profile: CompanyProfile) => void;
  onBack: () => void;
  onNext: () => void;
}) {
  return (
    <form
      className="max-w-xl"
      onSubmit={(event) => {
        event.preventDefault();
        onNext();
      }}
    >
      <h1 className="display text-4xl tracking-tight">Your company</h1>
      <p className="mt-3 text-base text-muted">Confirm the basics. You can change them later.</p>
      <label className="mt-6 block text-sm font-medium">
        Business name
        <input
          value={profile.businessName}
          onChange={(event) => onChange({ ...profile, businessName: event.target.value })}
          className="mt-2 min-h-12 w-full rounded-2xl border border-line bg-[var(--card)] px-4 text-base font-normal"
          autoComplete="organization"
        />
      </label>
      <label className="mt-4 block text-sm font-medium">
        City
        <input
          value={profile.city}
          onChange={(event) => onChange({ ...profile, city: event.target.value })}
          className="mt-2 min-h-12 w-full rounded-2xl border border-line bg-[var(--card)] px-4 text-base font-normal"
          autoComplete="address-level2"
          placeholder="City you work in"
        />
      </label>
      <fieldset className="mt-5">
        <legend className="text-sm font-medium">What you do</legend>
        <div className="mt-2 flex flex-wrap gap-2">
          {trades.map((trade) => {
            const selected = profile.trade === trade.id;
            return (
              <label
                key={trade.id}
                className={`min-h-11 cursor-pointer rounded-full border px-4 py-2 text-sm ${selected ? "border-accent bg-accent text-white" : "border-line"}`}
              >
                <input
                  type="radio"
                  name="trade"
                  className="sr-only"
                  checked={selected}
                  onChange={() => onChange({ ...profile, trade: trade.id })}
                />
                {trade.label}
              </label>
            );
          })}
        </div>
      </fieldset>
      <SetupError message={error} />
      <div className="mt-8 flex flex-wrap gap-3">
        <button type="button" className={quietButton} disabled={pending} onClick={onBack}>
          Back
        </button>
        <button type="submit" className={primaryButton} disabled={pending}>
          {pending ? "Saving…" : "Continue"}
        </button>
      </div>
    </form>
  );
}

export function ChoiceScreen({
  offers,
  offerId,
  error,
  pending,
  onSelect,
  onBack,
  onNext,
}: {
  offers: SetupOffer[];
  offerId: string;
  error: string;
  pending: boolean;
  onSelect: (offerId: string) => void;
  onBack: () => void;
  onNext: () => void;
}) {
  return (
    <div>
      <h1 className="display text-4xl tracking-tight">What should we handle first?</h1>
      <p className="mt-3 max-w-xl text-base text-muted">Pick one. You can add more later.</p>
      <fieldset className="mt-6">
        <legend className="sr-only">First job</legend>
        <div className="grid gap-3 sm:grid-cols-2">
          {offers.map((offer) => {
            const selected = offer.id === offerId;
            return (
              <label
                key={offer.id}
                className={`block cursor-pointer rounded-3xl border p-4 text-left ${selected ? "border-accent bg-accent text-white" : "border-line bg-[var(--card)]"}`}
              >
                <input type="radio" name="first-job" className="sr-only" checked={selected} onChange={() => onSelect(offer.id)} />
                <span className="block text-base font-medium">{offer.title}</span>
                <span className={`mt-2 block text-sm ${selected ? "text-paper/80" : "text-muted"}`}>{offer.summary}</span>
              </label>
            );
          })}
        </div>
      </fieldset>
      <SetupError message={error} />
      <div className="mt-8 flex flex-wrap gap-3">
        <button type="button" className={quietButton} disabled={pending} onClick={onBack}>
          Back
        </button>
        <button type="button" className={primaryButton} disabled={pending} onClick={onNext}>
          {pending ? "Saving…" : "Show me how it works"}
        </button>
      </div>
    </div>
  );
}

export function PreviewScreen({
  offer,
  error,
  pending,
  onBack,
  onFinish,
}: {
  offer: SetupOffer;
  error: string;
  pending: boolean;
  onBack: () => void;
  onFinish: () => void;
}) {
  return (
    <div>
      <h1 className="display text-4xl tracking-tight">How this works</h1>
      <p className="mt-3 max-w-xl text-base text-muted">{offer.title}</p>
      <ol className="mt-6 grid gap-3 md:grid-cols-2 xl:grid-cols-4">
        {offer.steps.map((step, index) => (
          <li key={step.title} className="raised rounded-3xl p-4">
            <p className="text-xs font-medium text-muted">Step {index + 1}</p>
            <h2 className="mt-2 text-base font-medium">{step.title}</h2>
            <p className="mt-2 text-sm leading-relaxed text-muted">{step.detail}</p>
          </li>
        ))}
      </ol>
      <SetupError message={error} />
      <div className="mt-8 flex flex-wrap gap-3">
        <button type="button" className={quietButton} disabled={pending} onClick={onBack}>
          Back
        </button>
        <button type="button" className={primaryButton} disabled={pending} onClick={onFinish}>
          {pending ? "Adding it…" : "Put it on my board"}
        </button>
      </div>
    </div>
  );
}

export function DoneScreen({ title, pending, onOpen }: { title: string; pending: boolean; onOpen: () => void }) {
  return (
    <div className="max-w-xl">
      <p className="text-sm font-medium text-muted">Done</p>
      <h1 className="display mt-2 text-4xl tracking-tight sm:text-5xl">It's on your board</h1>
      <p className="mt-4 text-base leading-relaxed text-muted">{title} is laid out and ready for you to look at.</p>
      <button type="button" className={`${primaryButton} mt-8`} disabled={pending} onClick={onOpen}>
        Show me
      </button>
    </div>
  );
}

export function RecapScreen({
  record,
  error,
  pending,
  onOpen,
  onReopen,
  onDesk,
}: {
  record: SetupState;
  error: string;
  pending: boolean;
  onOpen: () => void;
  onReopen: () => void;
  onDesk: () => void;
}) {
  const finished = record.status === "completed";
  return (
    <div className="max-w-xl">
      <h1 className="display text-4xl tracking-tight">{finished ? "Your company is set up" : "Setup can wait"}</h1>
      <p className="mt-4 text-base leading-relaxed text-muted">
        {finished ? "The first job you picked is on your board." : "You skipped setup. You can start it whenever you are ready."}
      </p>
      <SetupError message={error} />
      <div className="mt-8 flex flex-wrap gap-3">
        {finished && record.workflowId ? (
          <button type="button" className={primaryButton} disabled={pending} onClick={onOpen}>
            Show me
          </button>
        ) : null}
        {finished ? null : (
          <button type="button" className={primaryButton} disabled={pending} onClick={onReopen}>
            Set it up
          </button>
        )}
        <button type="button" className={quietButton} disabled={pending} onClick={onDesk}>
          Go to the desk
        </button>
      </div>
    </div>
  );
}
