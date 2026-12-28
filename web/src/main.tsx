import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import '@fontsource-variable/inter/index.css'
import './style.css'
import './rankings.css'
import { Coverage } from './Coverage'
import { Results } from './Results'

function Explorer() {
  const [complete, setComplete] = useState<boolean>()
  const [error, setError] = useState(false)
  const [attempt, retry] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    setError(false)
    fetch('/api/status', { signal: controller.signal })
      .then((response) => {
        if (!response.ok) throw Error()
        return response.json()
      })
      .then((data) => setComplete(data.sanremo))
      .catch(() => {
        if (!controller.signal.aborted) setError(true)
      })
    return () => controller.abort()
  }, [attempt])
  return (
    <>
      <header>
        <span className="brand">
          <img width="34" height="34" src="/sunward.svg" alt="" />
          <span>Sunward</span>
          <span className="product">Climate explorer</span>
        </span>
        {error ? (
          <div role="alert">
            Cannot check weather coverage. <button onClick={() => retry(attempt + 1)}>Retry</button>
          </div>
        ) : (
          <Coverage complete={complete} />
        )}
      </header>
      <main>
        <Results refreshCoverage={() => retry((n) => n + 1)} />
      </main>
    </>
  )
}

createRoot(document.getElementById('root')!).render(<Explorer />)
