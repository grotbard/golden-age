import { Link } from 'react-router-dom'
import { useTitle } from '../lib/useTitle'

export function NotFoundPage() {
  useTitle('הדף לא נמצא')
  return (
    <div className="wrap py-20">
      <h1 className="text-title">הדף לא נמצא</h1>
      <p className="mt-3 text-lg">אין דף בכתובת הזאת.</p>
      <Link to="/laws" className="btn-primary mt-6">לכל החוקים</Link>
    </div>
  )
}
