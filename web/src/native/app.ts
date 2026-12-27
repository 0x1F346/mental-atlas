// The phone app is this same app, wrapped for iPhone and Android (D-181). These say whether
// it is running there. Everything else asks here, and in a browser nothing native is used.
import { Capacitor } from '@capacitor/core'

export const inApp = Capacitor.isNativePlatform()
export const platform: 'ios' | 'android' | 'web' =
  Capacitor.getPlatform() === 'ios' ? 'ios' : Capacitor.getPlatform() === 'android' ? 'android' : 'web'
