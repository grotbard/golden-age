import { LoadError } from '../components/Notes'
import { ChartFrame } from '../components/ChartFrame'
import { formatDate } from '../lib/format'
import { useTrends } from '../lib/queries'
import { useTitle } from '../lib/useTitle'

export function TrendsPage() {
  useTitle('תמונת מצב')
  const { data, isError, refetch } = useTrends()
  return (
    <div className="wrap py-10">
      <h1 className="text-title">תמונת מצב</h1>
      <p className="mt-2 max-w-2xl text-lg">איך נראית החקיקה בכנסת, במספרים. כמעט כל מספר פותח את רשימת החוקים שמאחוריו.</p>
      {data?.as_of && <p className="mt-1 text-ink-soft">הנתונים נכונים ל־{formatDate(data.as_of)}.</p>}
      <div className="mt-10">
        {isError ? <LoadError text="לא הצלחנו לטעון את הנתונים." onRetry={() => refetch()} />
          : !data ? <div data-loading aria-hidden className="h-96 rounded bg-wash" />
          : data.charts.length === 0 ? <p>הנתונים עוד לא נטענו לאתר.</p>
          : data.charts.map((chart) => <ChartFrame key={chart.key} chart={chart} />)}
      </div>
    </div>
  )
}
