import { useState } from 'react'
import Sidebar from './components/Sidebar'
import Dashboard from './components/Dashboard'
import ReportViewer from './components/ReportViewer'
import QualityAnalysis from './components/QualityAnalysis'
import PipelineControl from './components/PipelineControl'

export type ViewType = 'dashboard' | 'reports' | 'quality' | 'pipeline'

function App() {
  const [currentView, setCurrentView] = useState<ViewType>('dashboard')
  const [selectedDate, setSelectedDate] = useState<string>('')

  return (
    <div className="flex h-screen w-screen overflow-hidden" style={{ background: 'linear-gradient(135deg, #0a0a1a 0%, #1a1a3e 50%, #0f0c29 100%)' }}>
      <Sidebar currentView={currentView} onViewChange={setCurrentView} />
      <main className="flex-1 overflow-y-auto p-6">
        {currentView === 'dashboard' && <Dashboard onDateSelect={setSelectedDate} onViewChange={setCurrentView} />}
        {currentView === 'reports' && <ReportViewer selectedDate={selectedDate} />}
        {currentView === 'quality' && <QualityAnalysis />}
        {currentView === 'pipeline' && <PipelineControl />}
      </main>
    </div>
  )
}

export default App
