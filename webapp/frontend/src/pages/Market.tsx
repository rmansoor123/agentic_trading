import { Link } from 'react-router-dom'
import EtfReturns from '../components/EtfReturns'
import MacroPanel from '../components/MacroPanel'
import { PageHeader } from '../components/ui'
import { useToday } from '../lib/useToday'

export default function Market() {
  const today = useToday('macro')
  return (
    <div className="space-y-10">
      <PageHeader title="Global macro view"
                  subtitle="The market's mood, currencies, countries and oil. Ready before the open." />
      <p className="-mt-6 text-sm"><Link to="/spy" className="font-medium text-indigo-600 hover:underline">See what moved SPY, the Nasdaq and other indexes</Link></p>
      <MacroPanel today={today} />
      <EtfReturns today={today} />
    </div>
  )
}
