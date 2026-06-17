import { useDays } from './api/queries'
import './App.css'

// M0 scaffold view: confirm the frontend talks to the live API by listing the
// circadian days that have data, with their per-source presence flags. The real
// day view (header + 3-lane chart) arrives in later milestones.
export default function App() {
  const { data: days, isLoading, isError, error } = useDays()

  return (
    <main className="app">
      <h1>Daystar</h1>

      {isLoading && <p>Loading days…</p>}
      {isError && <p className="error">Failed to load /days: {String(error)}</p>}

      {days && (
        <>
          <p>
            {days.length} day{days.length === 1 ? '' : 's'} with data
          </p>
          <table className="days">
            <thead>
              <tr>
                <th>Date</th>
                <th>Oura</th>
                <th>Apple</th>
                <th>Stress</th>
              </tr>
            </thead>
            <tbody>
              {days.map((d) => (
                <tr key={d.date}>
                  <td>{d.date}</td>
                  <td>{d.sources.oura ? '✓' : '·'}</td>
                  <td>{d.sources.apple ? '✓' : '·'}</td>
                  <td>{d.sources.stress ? '✓' : '·'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </main>
  )
}
