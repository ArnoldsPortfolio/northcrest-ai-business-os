import { ApiAgentHubAdapter } from "@/features/agents-hub/api-hub-adapter";
import { MockAgentHubAdapter } from "@/features/agents-hub/mock-hub-adapter";
import type { AgentHubPort } from "@/features/agents-hub/ports";
import { ApiAssistantAdapter } from "@/features/assistant/adapters/api-assistant-adapter";
import { MockAssistantAdapter } from "@/features/assistant/adapters/mock-assistant-adapter";
import { ApiGlanceAdapter } from "@/features/assistant/home/api-glance-adapter";
import { MockGlanceAdapter } from "@/features/assistant/home/mock-glance-adapter";
import type { GlancePort } from "@/features/assistant/home/ports";
import { ApiListenPreferenceAdapter } from "@/features/assistant/listen/api-listen-adapter";
import { MockListenPreferenceAdapter } from "@/features/assistant/listen/mock-listen-adapter";
import type { ListenPreferencePort } from "@/features/assistant/listen/ports";
import type { AssistantPort } from "@/features/assistant/ports";
import { ApiVoiceAdapter } from "@/features/assistant/voice/api-voice-adapter";
import { MockVoiceAdapter } from "@/features/assistant/voice/mock-voice-adapter";
import type { VoicePort } from "@/features/assistant/voice/ports";
import { ApiBillingAdapter } from "@/features/invoicing/adapters/api-billing-adapter";
import { MockBillingAdapter } from "@/features/invoicing/adapters/mock-billing-adapter";
import type { BillingPort } from "@/features/invoicing/ports";
import { ApiDispatchAdapter } from "@/features/dispatch/adapters/api-dispatch-adapter";
import { MockDispatchAdapter } from "@/features/dispatch/adapters/mock-dispatch-adapter";
import type { DispatchPort } from "@/features/dispatch/ports";
import { ApiFleetAdapter } from "@/features/fleet/adapters/api-fleet-adapter";
import { MockFleetAdapter } from "@/features/fleet/adapters/mock-fleet-adapter";
import type { FleetFeedPort } from "@/features/fleet/ports";
import { ApiMetricsAdapter } from "@/features/metrics/adapters/api-metrics-adapter";
import { MockMetricsAdapter } from "@/features/metrics/adapters/mock-metrics-adapter";
import type { MetricsPort } from "@/features/metrics/ports";
import { ApiOnboardingAdapter } from "@/features/onboarding/adapters/api-onboarding-adapter";
import { MockOnboardingAdapter } from "@/features/onboarding/adapters/mock-onboarding-adapter";
import type { OnboardingPort } from "@/features/onboarding/ports";
import { ApiSessionAdapter } from "@/features/session/adapters/api-session-adapter";
import { MockSessionAdapter } from "@/features/session/adapters/mock-session-adapter";
import type { SessionPort } from "@/features/session/ports";
import { DashboardSource } from "@/features/shared/dashboard-source";
export type Ports = {
  session: SessionPort;
  metrics: MetricsPort;
  fleet: FleetFeedPort;
  assistant: AssistantPort;
  voice: VoicePort;
  listenPreference: ListenPreferencePort;
  dispatch: DispatchPort;
  billing: BillingPort;
  onboarding: OnboardingPort;
  glance: GlancePort;
  hub: AgentHubPort;
  mock: boolean;
};

/** NEXT_PUBLIC_DESK_ADAPTER=mock serves seeded fictional data with no API. Anything else talks to the API. */
export function createPorts(mode: string | undefined): Ports {
  if (mode === "mock") {
    return {
      session: new MockSessionAdapter(),
      metrics: new MockMetricsAdapter(),
      fleet: new MockFleetAdapter(),
      assistant: new MockAssistantAdapter(),
      voice: new MockVoiceAdapter(),
      listenPreference: new MockListenPreferenceAdapter(),
      dispatch: new MockDispatchAdapter(),
      billing: new MockBillingAdapter(),
      onboarding: new MockOnboardingAdapter(),
      glance: new MockGlanceAdapter(),
      hub: new MockAgentHubAdapter(),
      mock: true,
    };
  }
  const source = new DashboardSource();
  return {
    session: new ApiSessionAdapter(),
    metrics: new ApiMetricsAdapter(source),
    fleet: new ApiFleetAdapter(source),
    assistant: new ApiAssistantAdapter(),
    voice: new ApiVoiceAdapter(),
    listenPreference: new ApiListenPreferenceAdapter(),
    dispatch: new ApiDispatchAdapter(),
    billing: new ApiBillingAdapter(),
    onboarding: new ApiOnboardingAdapter(),
    glance: new ApiGlanceAdapter(source),
    hub: new ApiAgentHubAdapter(),
    mock: false,
  };
}
