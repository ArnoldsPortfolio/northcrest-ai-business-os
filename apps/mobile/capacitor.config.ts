import type { CapacitorConfig } from "@capacitor/cli";

/**
 * The app loads the deployed desk, so one web codebase serves the browser and the phone.
 * CAP_SERVER_URL is the public address of the web app (for example the Railway URL). Set it before `npm run sync`.
 * The app id is a placeholder: it must match the identifier created in the Apple Developer account and cannot change after release.
 */
const url = process.env.CAP_SERVER_URL?.trim();

const config: CapacitorConfig = {
  appId: "com.northcrest.desk",
  appName: "North Crest",
  webDir: "www",
  ...(url ? { server: { url, cleartext: false } } : {}),
  ios: {
    contentInset: "always",
    backgroundColor: "#111111",
    limitsNavigationsToAppBoundDomains: false,
  },
  plugins: {
    SplashScreen: { launchAutoHide: true, launchShowDuration: 800, backgroundColor: "#111111" },
    Keyboard: { resize: "native", resizeOnFullScreen: true },
    PushNotifications: { presentationOptions: ["badge", "sound", "alert"] },
  },
};

export default config;
