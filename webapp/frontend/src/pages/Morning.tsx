import Briefing from '../components/Briefing'
import { PageHeader } from '../components/ui'

export default function Morning() {
  return (
    <div>
      <PageHeader title="Morning brief"
                  subtitle="Ready before the open: built at 5:45 and 6:15 AM PT. The market's mood, the news, and the stocks already moving." />
      <Briefing />
    </div>
  )
}
