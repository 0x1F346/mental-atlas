# The app on your phone

The iPhone and Android app is Mental Atlas itself, laid out for a phone (D-181, D-182). It
holds nothing of yours. It shows the atlas that is on your computer, so the computer has to
be on and the phone has to be able to reach it.

On the phone it keeps four things, in the phone's own safe (Keychain or Keystore): the
address, the sign-in, and your two choices in Settings, "Your phones".

## 1. Look at it without a phone

Open the ordinary app in a browser and make the window narrower than 760 px, or use the
phone view of the browser's developer tools. The layout is the same one. What is missing is
what only an app has: the lock, haptics, sharing a file.

## 2. The iPhone simulator, or an iPhone

You need a Mac with Xcode (free, from the App Store).

1. `make install`, `make migrate`, `make dev`, as always.
2. `make phone-ios`. It builds the app and opens it in Xcode.
3. The first time: click "App" at the top left, then "Signing & Capabilities", and choose
   your own name as the team. Any Apple ID will do.
4. Choose a simulator or your iPhone at the top and press the play button.

In the simulator, the address of your atlas is `localhost:8000`. On an iPhone, see part 4.

An app signed with a free Apple ID stops opening after 7 days; press play again to renew it.
The paid Apple Developer Program makes that a year, and is needed for TestFlight and the App
Store. Nothing here needs it yet.

## 3. Android

You need Android Studio (free).

1. `make install`, `make migrate`, `make dev`, as always.
2. `make phone-android`. It builds the app and opens it in Android Studio.
3. On a phone, switch on USB debugging in the developer options and plug it in. Or start an
   emulator in Android Studio.
4. `adb reverse tcp:8000 tcp:8000`, so that the phone finds your computer through the cable.
   Do this again each time it is plugged in.
5. Press the play button. The address of your atlas is `localhost:8000`.

## 4. Without a cable

The app only speaks to an address that begins with `https://`, so that nobody on the way can
read along. There are two ways to have one. Choose one.

**On your own Wi-Fi, with nothing from anyone else.**

1. Choose a password of your own, if you have not: `cd backend && uv run python -m
   atlas.cli set-password`. The next step refuses the one from the instructions.
2. `brew install mkcert && mkcert -install`
3. `make phone-serve`, beside `make dev`. It prints the address and where the certificate is.
4. Send that one file, `rootCA.pem`, to the phone (AirDrop, or a cable), and open it there.
   iPhone: Settings, General, VPN & Device Management, install it; then Settings, General,
   About, Certificate Trust Settings, switch it on. Android: Settings, Security, install a
   CA certificate.
5. Write the address in the app.

The file beside it, `rootCA-key.pem`, never leaves the computer: whoever has it can pretend
to be any site to your phone. Use `make phone-serve` only on a network you trust.

**From anywhere, through Tailscale.** A private network between your own devices. It is a
service of another company, free for one person, so it is your decision and nothing here sets
it up. What passes through it is encrypted between your devices. `tailscale serve 8000` on
the computer gives an `https://` address that only your devices can open. Do not use
`tailscale funnel`, which opens it to everyone. Choose your own password first here too.

## If a phone is lost

Settings, "Your phones", on the computer: sign it out. It sees nothing from that moment. The
app also asks for your face, your finger or the phone's code when it is opened and after a
minute away.

## What the app does not do

- No notifications. Adding one is your decision, and none is built.
- No work without the computer. It says that your atlas is out of reach.
- A recording stops if the phone locks or you go to another app. The screen is kept awake
  while you record, and what was recorded until then is kept.

## For whoever works on it

- `web/src/native/` is everything only the app has. `web/src/shell/` and `web/src/phone.css`
  are the layout below 760 px, which the browser shows too.
- `web/ios` and `web/android` are kept in git. `cap sync` copies the built app and the list of
  plugins into them; `make phone-ios` and `make phone-android` do it each time.
- The icon and the opening screen are drawn from Ljós's picture: `cd web && node
  app-art/make.mjs`.
- `web/e2e/phone.spec.ts` tests the layout by finger, and `phone_app.spec.ts` what only the
  app does, on a pretended phone. Neither replaces a real one.
