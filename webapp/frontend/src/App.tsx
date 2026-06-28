import { BrowserRouter, Routes, Route } from 'react-router-dom'
import Layout from './components/Layout'
import Today from './pages/Today'
import Backtest from './pages/Backtest'
import Scorecard from './pages/Scorecard'
import Paper from './pages/Paper'
import Strategies from './pages/Strategies'

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<Today />} />
          <Route path="backtest" element={<Backtest />} />
          <Route path="scorecard" element={<Scorecard />} />
          <Route path="paper" element={<Paper />} />
          <Route path="strategies" element={<Strategies />} />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}
