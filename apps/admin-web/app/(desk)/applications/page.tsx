import { ApplicationsScreen } from "@/features/applications/ApplicationsScreen";
import { SmsRegistrationAdmin } from "@/features/phone-sms/SmsRegistrationAdmin";

export default function ApplicationsPage() {
  return (
    <div className="space-y-8">
      <ApplicationsScreen />
      <SmsRegistrationAdmin />
    </div>
  );
}
