# North Crest iPhone app

A thin native shell (Capacitor) around the deployed desk. The web app is the product; this folder adds the App Store packaging and native features (push notifications now; Face ID and voice permissions next).

The app id `com.northcrest.desk` is a **placeholder**. It must match the identifier you create in the Apple Developer account and cannot change after release. Change it in `capacitor.config.ts` and in Xcode (Signing and Capabilities) before the first build.

## What you need

- A Mac with Xcode (current release) and CocoaPods (`sudo gem install cocoapods` or `brew install cocoapods`).
- An Apple Developer Program membership.
- The public address of the deployed web app.

## First build (on the Mac)

```bash
cd apps/mobile
npm install
CAP_SERVER_URL=https://your-web-app.up.railway.app npx cap sync ios
npx cap open ios
```

In Xcode, select the **App** target, then **Signing and Capabilities**:

1. Choose your Team. Set the Bundle Identifier to your real identifier.
2. Confirm **Push Notifications** is listed (the entitlement file is already attached). If it is missing, press `+ Capability` and add it.
3. Confirm **Background Modes** shows Remote notifications (already in Info.plist).
4. Run on a real iPhone. Push does not work in the Simulator for token delivery.

## Turning push notifications on

1. In the Apple Developer account, open **Certificates, Identifiers and Profiles**. On the app's identifier, enable **Push Notifications**.
2. Under **Keys**, create an **APNs** key. Download the `.p8` file once. Note its **Key ID** and your **Team ID**.
3. In Railway (API service) set:
   - `APNS_KEY_ID`, `APNS_TEAM_ID`, `APNS_BUNDLE_ID` (the identifier from step 1)
   - `APNS_KEY_P8` (paste the whole file; line breaks may be written as `\n`)
   - `APNS_ENV=sandbox` while testing builds installed from Xcode. Leave it unset for TestFlight and the App Store.
4. Open the app, go to **Settings, Phone notifications, Turn on for this phone**, accept the iPhone prompt, then press **Send a test**.

New leads and incoming texts then ping owners' and dispatchers' phones. The text never contains a person's name, number or message.

## How it works

- `capacitor.config.ts` points the web view at `CAP_SERVER_URL`, so a web deploy updates the app with no App Store release.
- The web app finds the shell through `window.Capacitor` (`apps/admin-web/features/native`). In a normal browser every native feature is off.
- The phone's token is saved with `POST /v1/devices` and removed on sign-out. The API sends through Apple's HTTP/2 push service (`packages/adapters/northcrest_adapters/apns.py`).

## Before App Store review

Apple rejects apps that are only a website. Push, Face ID and native voice permissions are what make this more than a frame, so add them before submitting. Also needed: privacy policy and App Privacy answers, in-app account deletion, screenshots, an app icon (`ios/App/App/Assets.xcassets`), and a review login with sample data.
