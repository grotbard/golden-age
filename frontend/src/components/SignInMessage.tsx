import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { googleLoginUrl } from '../lib/api'

const MESSAGES: Record<string, string> = {
  cancelled: 'הכניסה עם Google בוטלה. אפשר להמשיך להשתמש באתר בלי חשבון.',
  failed: 'הכניסה עם Google לא הצליחה. אפשר לנסות שוב, או להמשיך בלי חשבון.',
}

/** Says how a sign-in ended, which the server reports as ?login=. */
export function SignInMessage() {
  const [params, setParams] = useSearchParams()
  const [message, setMessage] = useState('')
  const outcome = params.get('login')

  useEffect(() => {
    if (!outcome) return
    setMessage(MESSAGES[outcome] ?? '')
    setParams((p) => {
      p.delete('login')
      return p
    }, { replace: true })
  }, [outcome, setParams])

  if (!message) return null
  return (
    <div role="alert" className="border-b border-line bg-wash">
      <div className="wrap flex flex-wrap items-center gap-x-5 gap-y-1 py-3">
        <p>{message}</p>
        <a className="link min-h-11 content-center font-medium" href={googleLoginUrl}>ניסיון נוסף</a>
        <button className="link min-h-11 font-medium" onClick={() => setMessage('')}>סגירה</button>
      </div>
    </div>
  )
}
