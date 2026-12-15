"use client";

import { useSession } from "@/features/shell/session-context";
import { usePorts } from "@/lib/ports";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import type { SetupGuide as Guide } from "../guide-view";
import { SetupJourney, choiceReady, profileReady, selectedOffer } from "../journey";
import { plainFailure } from "../plain-failure";
import type { CompanyProfile, JourneyStep, SetupState } from "../types";
import { SetupFrame, quietButton } from "./SetupFrame";
import { SetupGuide } from "./SetupGuide";
import { BusinessScreen, ChoiceScreen, DoneScreen, PreviewScreen, RecapScreen, WelcomeScreen } from "./screens";

const EMPTY_PROFILE: CompanyProfile = { businessName: "", city: "", trade: "" };

export function OnboardingDesk() {
  const port = usePorts().onboarding;
  const { session } = useSession();
  const router = useRouter();
  const [record, setRecord] = useState<SetupState | null>(null);
  const [step, setStep] = useState<JourneyStep>("welcome");
  const [profile, setProfile] = useState<CompanyProfile>(EMPTY_PROFILE);
  const [offerId, setOfferId] = useState("");
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  const [guide, setGuide] = useState<Guide | null>(null);

  useEffect(() => {
    let cancelled = false;
    port
      .read()
      .then((state) => {
        if (cancelled) return;
        setRecord(state);
        setProfile(state.profile);
        setOfferId(state.offerId);
      })
      .catch((reason: unknown) => {
        if (!cancelled) setError(plainFailure(reason));
      });
    return () => {
      cancelled = true;
    };
  }, [port]);

  useEffect(() => {
    let cancelled = false;
    port
      .guide()
      .then((next) => {
        if (!cancelled) setGuide(next);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [port]);

  const journey = new SetupJourney(step);
  const showRecap = record !== null && record.status !== "needed" && step === "welcome";

  async function run(action: () => Promise<void>) {
    setPending(true);
    setError("");
    try {
      await action();
      const next = await port.guide().catch(() => null);
      if (next) setGuide(next);
    } catch (reason) {
      setError(plainFailure(reason));
    } finally {
      setPending(false);
    }
  }

  function continueBusiness() {
    const problem = profileReady(profile);
    if (problem) {
      setError(problem);
      return;
    }
    void run(async () => {
      const saved = await port.saveProfile(profile);
      setRecord(saved);
      setStep("choice");
    });
  }

  function continueChoice() {
    const problem = choiceReady(offerId, record?.offers ?? []);
    if (problem) {
      setError(problem);
      return;
    }
    void run(async () => {
      const saved = await port.saveChoice(offerId);
      setRecord(saved);
      setStep("preview");
    });
  }

  function finish() {
    void run(async () => {
      const saved = await port.finish();
      setRecord(saved);
      setOfferId(saved.offerId);
      setStep("done");
    });
  }

  function skip() {
    void run(async () => {
      await port.skip();
      router.replace("/dashboard");
    });
  }

  function openBoard() {
    if (!record?.workflowId) {
      router.push("/workflows");
      return;
    }
    const focus = record.offerId ? `?focus=${record.offerId}` : "";
    router.push(`/workflows/${record.workflowId}${focus}`);
  }

  if (session.role !== "owner") {
    return (
      <SetupFrame step="recap" showSkip={false} pending={false} onSkip={() => undefined}>
        <div className="max-w-xl">
          <h1 className="display text-4xl tracking-tight">The owner sets this up</h1>
          <p className="mt-4 text-base text-muted">You can keep using the desk.</p>
          <button type="button" className={`${quietButton} mt-8`} onClick={() => router.push("/dashboard")}>
            Go to the desk
          </button>
          <SetupGuide guide={guide} />
        </div>
      </SetupFrame>
    );
  }

  if (!record && !error) {
    return (
      <SetupFrame step="welcome" showSkip={false} pending onSkip={() => undefined}>
        <p className="text-base text-muted">One moment.</p>
      </SetupFrame>
    );
  }

  if (!record) {
    return (
      <SetupFrame step="welcome" showSkip={false} pending={false} onSkip={() => undefined}>
        <h1 className="display text-4xl">We couldn't open setup</h1>
        <p className="mt-4 text-base text-muted">{error}</p>
      </SetupFrame>
    );
  }

  const offer = selectedOffer(offerId, record.offers);

  return (
    <SetupFrame step={showRecap ? "recap" : step} showSkip={!showRecap && step !== "done"} pending={pending} onSkip={skip}>
      {showRecap ? (
        <RecapScreen
          record={record}
          error={error}
          pending={pending}
          onOpen={openBoard}
          onDesk={() => router.push("/dashboard")}
          onReopen={() =>
            void run(async () => {
              const saved = await port.reopen();
              setRecord(saved);
              setProfile(saved.profile);
              setOfferId(saved.offerId);
              setStep("welcome");
            })
          }
        />
      ) : null}
      {!showRecap && step === "welcome" ? (
        <WelcomeScreen pending={pending} error={error} onNext={() => setStep(journey.forward().current())} />
      ) : null}
      {!showRecap && step === "business" ? (
        <BusinessScreen
          profile={profile}
          trades={record.trades}
          error={error}
          pending={pending}
          onChange={setProfile}
          onBack={() => setStep(journey.back().current())}
          onNext={continueBusiness}
        />
      ) : null}
      {!showRecap && step === "choice" ? (
        <ChoiceScreen
          offers={record.offers}
          offerId={offerId}
          error={error}
          pending={pending}
          onSelect={setOfferId}
          onBack={() => setStep(journey.back().current())}
          onNext={continueChoice}
        />
      ) : null}
      {!showRecap && step === "preview" && offer ? (
        <PreviewScreen offer={offer} error={error} pending={pending} onBack={() => setStep(journey.back().current())} onFinish={finish} />
      ) : null}
      {!showRecap && step === "done" ? <DoneScreen title={offer?.title ?? "Your first job"} pending={pending} onOpen={openBoard} /> : null}
      {showRecap || step === "done" ? <SetupGuide guide={guide} /> : null}
    </SetupFrame>
  );
}
