// Draws the phone app's icon and opening screen from Ljós's own picture, in every size the
// two phones ask for: node app-art/make.mjs. The results are kept in ios/ and android/.
import { readFileSync } from 'node:fs'
import { join } from 'node:path'

import { chromium } from '@playwright/test'

const here = import.meta.dirname
const web = join(here, '..')
const RES = join(web, 'android/app/src/main/res')
const IOS = join(web, 'ios/App/App/Assets.xcassets')
const ljos = `data:image/png;base64,${readFileSync(join(web, 'src/ljos/ljos.png')).toString('base64')}`

// The same few stars every time, away from the middle where he is.
const STARS = [
  [14, 20, 0.9], [24, 9, 0.5], [83, 13, 0.8], [91, 30, 0.5], [9, 46, 0.5], [93, 60, 0.9],
  [15, 74, 0.6], [80, 84, 0.6], [30, 91, 0.9], [62, 93, 0.45], [50, 6, 0.45], [70, 6, 0.55],
]
const LINES = [[0, 1], [2, 3], [6, 8], [5, 7]]

const sky = (faint) => `<svg viewBox="0 0 100 100" style="position:absolute;inset:0;width:100%;height:100%;opacity:${faint}">
  ${LINES.map(([a, b]) => `<line x1="${STARS[a][0]}" y1="${STARS[a][1]}" x2="${STARS[b][0]}" y2="${STARS[b][1]}" stroke="#cbb8ff" stroke-opacity=".4" stroke-width=".45"/>`).join('')}
  ${STARS.map(([x, y, r]) => `<circle cx="${x}" cy="${y}" r="${r * 2.4}" fill="#cbb8ff" opacity=".16"/><circle cx="${x}" cy="${y}" r="${r}" fill="#f5efff"/>`).join('')}
</svg>`
const NEBULA = `radial-gradient(circle at 50% 46%, rgba(158,112,255,.95), rgba(91,52,190,.72) 26%, transparent 58%),
  radial-gradient(circle at 16% 88%, rgba(38,150,160,.5), transparent 46%),
  radial-gradient(circle at 90% 12%, rgba(214,72,132,.5), transparent 44%), #0b0720`
// His picture has room under him, so he is moved down to stand in the middle.
const him = (size) => `<img src="${ljos}" style="position:absolute;left:50%;top:50%;width:${size}%;transform:translate(-49%,-40.5%);filter:drop-shadow(0 0 3vw rgba(203,184,255,.75))">`

const pictures = [
  { file: join(IOS, 'AppIcon.appiconset/AppIcon-512@2x.png'), size: 1024, html: sky(1) + him(86), ground: NEBULA },
  {
    file: join(IOS, 'Splash.imageset/splash.png'),
    size: 1366,
    html: him(19),
    ground: 'radial-gradient(circle at 50% 50%, rgba(98,66,190,.55), transparent 17%), #05040d',
  },
]
for (const [name, dp] of [['mdpi', 1], ['hdpi', 1.5], ['xhdpi', 2], ['xxhdpi', 3], ['xxxhdpi', 4]]) {
  // Android cuts a picture of 108 down to the middle 72, in a shape of its own choosing.
  pictures.push(
    { file: join(RES, `mipmap-${name}/ic_launcher_foreground.png`), size: 108 * dp, html: him(56), clear: true },
    { file: join(RES, `mipmap-${name}/ic_launcher_background.png`), size: 108 * dp, html: `<div style="position:absolute;inset:14%">${sky(1)}</div>`, ground: NEBULA },
    { file: join(RES, `mipmap-${name}/ic_launcher.png`), size: 48 * dp, html: sky(1) + him(88), ground: NEBULA, round: '22%', clear: true },
    { file: join(RES, `mipmap-${name}/ic_launcher_round.png`), size: 48 * dp, html: him(80), ground: NEBULA, round: '50%', clear: true },
  )
}

const browser = await chromium.launch({ executablePath: process.env.CHROMIUM || undefined })
const page = await browser.newPage()
for (const { file, size, html, ground = 'none', round = '0', clear = false } of pictures) {
  await page.setViewportSize({ width: size, height: size })
  await page.setContent(`<style>body{margin:0;background:transparent}</style>
    <div style="position:relative;width:100vw;height:100vh;overflow:hidden;border-radius:${round};background:${ground}">${html}</div>`)
  await page.locator('img').first().evaluateAll((all) => Promise.all(all.map((one) => one.decode())))
  await page.screenshot({ path: file, omitBackground: clear })
}
await browser.close()
