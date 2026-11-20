import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react'
import {
  createAnalysisApiAnalysesPost,
  deleteAnalysisApiAnalysesAnalysisIdDelete,
  getAnalysisApiAnalysesAnalysisIdGet,
  listAnalysesApiAnalysesGet,
  listWorkersApiWorkersGet,
} from './api/generated'
import { SectionNav } from './components/SectionNav'
import { HistoryView } from './views/HistoryView'
import { NewAnalysisView } from './views/NewAnalysisView'
import { WorkersView } from './views/WorkersView'
import type { AnalysisResponse, HistoryItem, Mode, Status, Tag, WorkerItem } from './types'

function initialDateTime() {
  const date = new Date()
  const pad = (value: number) => String(value).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T00:00:00`
}

function apiErrorMessage(response: { data: unknown }) {
  const data = response.data as { detail?: unknown }
  if (typeof data.detail === 'string') return data.detail
  if (Array.isArray(data.detail)) return 'Los datos del archivo o las opciones no son válidos.'
  return 'No se pudo crear el análisis.'
}

function App() {
  const chartRef = useRef<HTMLDivElement>(null)
  const [file, setFile] = useState<File | null>(null)
  const [startDatetime, setStartDatetime] = useState(initialDateTime)
  const [components, setComponents] = useState<string[]>(['u'])
  const [windows, setWindows] = useState<number[]>([1, 30, 60])
  const [mode, setMode] = useState<Mode>('graphic')
  const [frequency, setFrequency] = useState<'frequency' | 'relative'>('frequency')
  const [lag, setLag] = useState(1)
  const [repetitions, setRepetitions] = useState(2)
  const [averageSeconds, setAverageSeconds] = useState(1)
  const [recurrenceHours, setRecurrenceHours] = useState(0)
  const [tags, setTags] = useState<string[]>([])
  const [availableTags, setAvailableTags] = useState<Tag[]>([])
  const [analysis, setAnalysis] = useState<AnalysisResponse | null>(null)
  const [selectedAnalyses, setSelectedAnalyses] = useState<AnalysisResponse[]>([])
  const [view, setView] = useState<'new' | 'history' | 'workers'>('new')
  const [history, setHistory] = useState<HistoryItem[]>([])
  const [workers, setWorkers] = useState<WorkerItem[]>([])
  const [historyStart, setHistoryStart] = useState('')
  const [historyEnd, setHistoryEnd] = useState('')
  const [historyTags, setHistoryTags] = useState<string[]>([])
  const [visibleHours] = useState(1)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [deletingId, setDeletingId] = useState<string | null>(null)
  const [loadingId, setLoadingId] = useState<string | null>(null)

  useEffect(() => {
    void fetch('/api/tags').then(async (response) => {
      if (!response.ok) throw new Error('No se pudieron cargar las etiquetas')
      setAvailableTags(await response.json() as Tag[])
    }).catch(() => setError('No se pudieron cargar las etiquetas guardadas.'))
  }, [])

  const vectorLabel = useMemo(
    () => components.length > 1 ? `Vector velocidad (${components.join(', ').toUpperCase()})` : components[0]?.toUpperCase(),
    [components],
  )

  useEffect(() => {
    if (!analysis?.id || !['pending', 'running'].includes(analysis.status)) return
    const timer = window.setInterval(async () => {
      const response = await getAnalysisApiAnalysesAnalysisIdGet(analysis.id)
      if (response.status === 200) {
        const updatedAnalysis = response.data as AnalysisResponse
        setSelectedAnalyses((current) => current.map((item) => item.id === updatedAnalysis.id ? updatedAnalysis : item))
        setAnalysis((current) => current?.id === updatedAnalysis.id ? updatedAnalysis : current)
        if (updatedAnalysis.status === 'failed') {
          setError(`Error de validación: ${updatedAnalysis.error ?? 'El archivo no es válido.'}`)
        }
      }
    }, 1000)
    return () => window.clearInterval(timer)
  }, [analysis?.id, analysis?.status])

  useEffect(() => {
    if (view === 'history') {
      void listAnalysesApiAnalysesGet({
        start_date: historyStart || undefined,
        end_date: historyEnd || undefined,
        tags: historyTags.length > 0 ? historyTags.join(',') : undefined,
      }).then((response) => {
        if (response.status === 200) setHistory(response.data as HistoryItem[])
      })
    }
    if (view === 'workers') {
      const refresh = () => void listWorkersApiWorkersGet().then((response) => {
        if (response.status === 200) setWorkers(response.data as WorkerItem[])
      })
      refresh()
      const timer = window.setInterval(refresh, 1500)
      return () => window.clearInterval(timer)
    }
  }, [view, historyStart, historyEnd, historyTags, analysis?.status])

  async function addTag(name: string, color?: string) {
    const normalized = name.trim()
    if (!normalized) return
    const existing = availableTags.find((tag) => tag.name.toLocaleLowerCase() === normalized.toLocaleLowerCase())
    if (existing) {
      if (!tags.some((tag) => tag.toLocaleLowerCase() === existing.name.toLocaleLowerCase())) setTags((current) => [...current, existing.name])
      return
    }
    try {
      const response = await fetch('/api/tags', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name: normalized, color }),
      })
      if (!response.ok) throw new Error('No se pudo crear la etiqueta')
      const created = await response.json() as Tag
      setAvailableTags((current) => [...current, created].sort((a, b) => a.name.localeCompare(b.name)))
      setTags((current) => [...current, created.name])
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : 'No se pudo crear la etiqueta')
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!file || components.length === 0 || windows.length === 0) {
      setError('Selecciona un Excel, al menos una componente y una ventana.')
      return
    }
    setBusy(true)
    setError('')
    const options = { mode, components, windows, start_datetime: startDatetime, frequency, recurrence_lag: lag, recurrence_repetitions: repetitions, average_seconds: averageSeconds, recurrence_hours: recurrenceHours, tags }
    try {
      const response = await createAnalysisApiAnalysesPost({ file, options: JSON.stringify(options) })
      const payload = response.data as { id: string; task_id: string; status: Status; progress?: number }
      if (response.status !== 202) throw new Error(apiErrorMessage(response))
      setAnalysis({ ...payload, filename: file.name, mode, components, data_start: startDatetime, status: 'pending', progress: 0, tags: tags.map((name, index) => ({ id: index, name, color: availableTags.find((tag) => tag.name === name)?.color ?? '#14b8a6' })) })
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : 'Error inesperado')
    } finally {
      setBusy(false)
    }
  }

  async function deleteHistoryItem(id: string) {
    setDeletingId(id)
    try {
      const response = await deleteAnalysisApiAnalysesAnalysisIdDelete(id)
      if (response.status === 204) {
        setHistory((current) => current.filter((item) => item.id !== id))
        setSelectedAnalyses((current) => {
          const remaining = current.filter((item) => item.id !== id)
          setAnalysis(remaining[0] ?? null)
          return remaining
        })
      }
    } finally {
      setDeletingId(null)
    }
  }

  async function exportHistoryItem(id: string, format: 'xlsx' | 'csv', includeTimestamps: boolean, includeHeaders: boolean) {
    const response = await fetch(`/api/analyses/${id}/export?format=${format}&include_timestamps=${includeTimestamps}&include_headers=${includeHeaders}`)
    if (!response.ok) throw new Error('No se pudieron exportar los resultados')
    const blob = await response.blob()
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `analisis_${id}.${format}`
    link.click()
    URL.revokeObjectURL(url)
  }

  async function openHistoryItem(id: string) {
    setLoadingId(id)
    try {
      const response = await getAnalysisApiAnalysesAnalysisIdGet(id)
      if (response.status === 200) {
        const selected = response.data as AnalysisResponse
        setSelectedAnalyses((current) => {
          const sameMode = current.length === 0 || current[0]?.mode === selected.mode
          const next = !sameMode
            ? [selected]
            : current.some((item) => item.id === selected.id)
              ? current.filter((item) => item.id !== selected.id)
              : [...current, selected]
          setAnalysis(next[0] ?? null)
          return next
        })
        setView('history')
      }
    } finally {
      setLoadingId(null)
    }
  }

  function toggleComponent(component: string) {
    setComponents((current) => current.includes(component) ? current.filter((item) => item !== component) : [...current, component])
  }

  function toggleWindow(window: number) {
    setWindows((current) => current.includes(window) ? current.filter((item) => item !== window) : [...current, window].sort((a, b) => a - b))
  }

  const running = analysis?.status === 'pending' || analysis?.status === 'running'

  return (
    <main className="min-h-screen bg-slate-50 px-5 py-10 text-slate-950 sm:px-8 lg:py-14">
      <div className="mx-auto max-w-7xl">
        <header className="mb-10">
          <h1 className="mt-3 max-w-4xl font-serif text-5xl font-normal leading-[0.92] tracking-tight sm:text-7xl">Mide el movimiento del aire.</h1>
          <p className="mt-5 max-w-2xl text-lg leading-8 text-slate-600">Carga tus mediciones, elige las componentes y explora los resultados con gráficos interactivos.</p>
          <SectionNav active={view} onChange={setView} />
        </header>

        <div className="grid items-start gap-6 lg:grid-cols-[360px_1fr]">
          {view === 'new' && <NewAnalysisView file={file} startDatetime={startDatetime} components={components} windows={windows} mode={mode} frequency={frequency} lag={lag} repetitions={repetitions} averageSeconds={averageSeconds} recurrenceHours={recurrenceHours} tags={tags} availableTags={availableTags} busy={busy} running={running} error={error} vectorLabel={vectorLabel} onSubmit={submit} onFileChange={setFile} onStartChange={setStartDatetime} onToggleComponent={toggleComponent} onToggleWindow={toggleWindow} onModeChange={setMode} onFrequencyChange={setFrequency} onLagChange={setLag} onRepetitionsChange={setRepetitions} onAverageSecondsChange={setAverageSeconds} onRecurrenceHoursChange={setRecurrenceHours} onTagsChange={setTags} onAddTag={addTag} />}
          {view === 'history' && <HistoryView history={history} historyStart={historyStart} historyEnd={historyEnd} historyTags={historyTags} availableTags={availableTags} analyses={selectedAnalyses} analysis={analysis} chartRef={chartRef} frequency={frequency} visibleHours={visibleHours} deletingId={deletingId} loadingId={loadingId} onStartChange={setHistoryStart} onEndChange={setHistoryEnd} onTagsChange={setHistoryTags} onOpen={(id) => void openHistoryItem(id)} onClearSelection={() => { setSelectedAnalyses([]); setAnalysis(null) }} onDelete={(id) => void deleteHistoryItem(id)} onExport={exportHistoryItem} />}
          {view === 'workers' && <WorkersView workers={workers} />}
        </div>
      </div>
    </main>
  )
}

export default App
