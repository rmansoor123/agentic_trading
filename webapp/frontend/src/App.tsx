import { BrowserRouter, Routes, Route } from 'react-router-dom'
import Layout from './components/Layout'
import Focus from './pages/Focus'
import Library from './pages/Library'
import Movers from './pages/Movers'
import Practice from './pages/Practice'
import Plan from './pages/Plan'
import System from './pages/System'
import Journal from './pages/Journal'
import Morning from './pages/Morning'
import Running from './pages/Running'
import Screener from './pages/Screener'
import Analyze from './pages/Analyze'
import Horizons from './pages/Horizons'
import Reports from './pages/Reports'
import Glossary from './pages/Glossary'
import Research from './pages/Research'
import Live from './pages/Live'
import Backtest from './pages/Backtest'
import Scorecard from './pages/Scorecard'
import Paper from './pages/Paper'
import Strategies from './pages/Strategies'
import Industries from './pages/Industries'
import Themes from './pages/Themes'
import Portfolio from './pages/Portfolio'
import Correlation from './pages/Correlation'
import Trending from './pages/Trending'
import Market from './pages/Market'
import Spy from './pages/Spy'
import Ideas from './pages/Ideas'
import Jobs from './pages/Jobs'

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<Focus />} />
          <Route path="plan" element={<Plan />} />
          <Route path="system" element={<System />} />
          <Route path="journal" element={<Journal />} />
          <Route path="morning" element={<Morning />} />
          <Route path="practice" element={<Practice />} />
          <Route path="movers" element={<Movers />} />
          <Route path="library" element={<Library />} />
          <Route path="running" element={<Running />} />
          <Route path="screener" element={<Screener />} />
          <Route path="ideas" element={<Ideas />} />
          <Route path="industries" element={<Industries />} />
          <Route path="themes" element={<Themes />} />
          <Route path="portfolio" element={<Portfolio />} />
          <Route path="correlation" element={<Correlation />} />
          <Route path="trending" element={<Trending />} />
          <Route path="market" element={<Market />} />
          <Route path="spy" element={<Spy />} />
          <Route path="horizons" element={<Horizons />} />
          <Route path="reports" element={<Reports />} />
          <Route path="glossary" element={<Glossary />} />
          <Route path="research" element={<Research />} />
          <Route path="analyze" element={<Analyze />} />
          <Route path="live" element={<Live />} />
          <Route path="backtest" element={<Backtest />} />
          <Route path="scorecard" element={<Scorecard />} />
          <Route path="paper" element={<Paper />} />
          <Route path="strategies" element={<Strategies />} />
          <Route path="jobs" element={<Jobs />} />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}
