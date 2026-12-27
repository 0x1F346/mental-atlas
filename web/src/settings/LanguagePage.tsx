/** Which language the app is in. There is one, and the page says so plainly (D-164). */
export default function LanguagePage() {
  return (
    <main className="page settings-page">
      <h1>Language</h1>
      <ul className="settings-list">
        <li>
          <label className="inline">
            <input type="radio" name="language" checked readOnly />
            English
          </label>
        </li>
      </ul>
      <p className="muted">The app is only in English for now. Other languages will be chosen here once they are there.</p>
    </main>
  )
}
