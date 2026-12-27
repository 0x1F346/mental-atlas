import type { CapacitorConfig } from '@capacitor/cli'

// The phone app (D-181): the same web app, built with `pnpm build:app` and wrapped for
// iPhone and Android. How to run it is in docs/PHONE.md.
const config: CapacitorConfig = {
  appId: 'app.mentalatlas.phone',
  appName: 'Mental Atlas',
  webDir: 'dist-app',
  backgroundColor: '#05040d',
  loggingBehavior: 'none',
  server: { androidScheme: 'https' },
  ios: { contentInset: 'never', webContentsDebuggingEnabled: false },
  android: { allowMixedContent: false, webContentsDebuggingEnabled: false, minWebViewVersion: 111 },
  plugins: {
    // Held until the first screen is drawn (src/native/boot.ts).
    SplashScreen: { launchAutoHide: false, backgroundColor: '#05040d' },
    Keyboard: { resize: 'native', style: 'DARK', resizeOnFullScreen: true },
    SystemBars: { style: 'DARK', initialViewportFitValueHint: 'cover' },
  },
}

export default config
