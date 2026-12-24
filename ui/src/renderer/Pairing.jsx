import { useState } from 'react'

/** Everything about which phone to use. Most people see this once. */
export default function Pairing({ result, forget, address, setAddress, start }) {
  const [where, setWhere] = useState('')
  const [code, setCode] = useState('')
  const [busy, setBusy] = useState(false)
  const waiting = busy && !result

  const pair = (event) => {
    event.preventDefault()
    forget()
    setBusy(true)
    window.engine.tell({ do: 'pair', address: where, code })
  }

  return (
    <main className="page phone">
      <h2>Pair a phone</h2>
      <p>You only do this once for each phone. It has to be on the same wifi as this PC.</p>
      <ol>
        <li>On the phone, open <b>Developer options</b>, then <b>Wireless debugging</b>.</li>
        <li>Tap <b>Pair device with pairing code</b> and keep that popup open.</li>
        <li>Copy what it shows:</li>
      </ol>
      <form onSubmit={pair}>
        <label>IP address & port
          <input autoFocus value={where} onChange={(e) => setWhere(e.target.value)}
            placeholder="192.168.1.20:37123" spellCheck="false" />
        </label>
        <label className="code">Pairing code
          <input value={code} onChange={(e) => setCode(e.target.value)} placeholder="123456"
            inputMode="numeric" autoComplete="off" />
        </label>
        <button className="primary" disabled={waiting}>{waiting ? 'Pairing...' : 'Pair'}</button>
      </form>
      <p className="problem" role="alert">{result?.problem}</p>

      <h2>Phone not found?</h2>
      <p>The app looks for a paired phone by itself. If it can’t find yours, copy the address from
        the top of the phone’s <b>Wireless debugging</b> page. It changes each time that is switched
        on.</p>
      <form onSubmit={(e) => { e.preventDefault(); start() }}>
        <label>Phone address
          <input value={address} onChange={(e) => setAddress(e.target.value)}
            placeholder="Found by itself" spellCheck="false" />
        </label>
      </form>
    </main>
  )
}
