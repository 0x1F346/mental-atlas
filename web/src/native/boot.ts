// What happens before the first screen when the app opens on a phone (D-181).
import { App } from '@capacitor/app'
import { Keyboard } from '@capacitor/keyboard'
import { PrivacyScreen } from '@capacitor/privacy-screen'
import { SplashScreen } from '@capacitor/splash-screen'

import { inApp, platform } from './app'
import { goBack } from './back'
import { keeping, readKept } from './keep'
import { sweepShared } from './save'

const never = () => undefined

/** Covers the app where the phone shows all open apps, or stops doing so. */
export async function setCover(on: boolean): Promise<void> {
  if (!inApp) return
  if (on) await PrivacyScreen.enable({ android: { dimBackground: true }, ios: { blurEffect: 'dark' } }).catch(never)
  else await PrivacyScreen.disable().catch(never)
}

export async function boot(): Promise<void> {
  if (!inApp) return
  const page = document.documentElement
  page.dataset.app = platform
  await readKept().catch(never)
  void setCover(keeping().cover)
  // What stands at the foot of the screen gives way to the keyboard.
  void Keyboard.addListener('keyboardWillShow', () => (page.dataset.keyboard = '')).catch(never)
  void Keyboard.addListener('keyboardWillHide', () => delete page.dataset.keyboard).catch(never)
  void App.addListener('backButton', () => {
    if (!goBack()) void App.minimizeApp()
  }).catch(never)
}

/** The first screen is drawn: the picture the phone shows while it opens can go. */
export function booted() {
  if (!inApp) return
  void SplashScreen.hide({ fadeOutDuration: 400 }).catch(never)
  void sweepShared().catch(never)
}
