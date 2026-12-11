import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react'
import {
  createAnalysisApiAnalysesPost,
  deleteAnalysisApiAnalysesAnalysisIdDelete,
  getAnalysisApiAnalysesAnalysisIdGet,
  listAnalysesApiAnalysesGet,
  listWorkersApiWorkersGet,
} from './api/generated'
import { SectionNav } from './components/SectionNav'
import { ExportsView } from './views/ExportsView'
import { HistoryView } from './views/HistoryView'
import { NewAnalysisView } from './views/NewAnalysisView'
import { WorkersView } from './views/WorkersView'
import type { AnalysisResponse, ExportJob, HistoryItem, Mode, MomentsSource, Status, Tag, WorkerItem } from './types'

type ExportNotice = {
  kind: 'info' | 'success' | 'error'
  message: string
  downloadUrl?: string
}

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
  const [momentsComponents, setMomentsComponents] = useState<string[]>(['u', 'v'])
  const [windows, setWindows] = useState<number[]>([1, 30, 60])
  const [mode, setMode] = useState<Mode>('graphic')
  const [momentsSource, setMomentsSource] = useState<MomentsSource>('components')
  const [frequency, setFrequency] = useState<'frequency' | 'relative'>('frequency')
  const [lag, setLag] = useState(1)
  const [repetitions, setRepetitions] = useState(2)
  const [averageSeconds, setAverageSeconds] = useState(1)
  const [recurrenceHours, setRecurrenceHours] = useState(0)
  const [tags, setTags] = useState<string[]>([])
  const [availableTags, setAvailableTags] = useState<Tag[]>([])
  const [analysis, setAnalysis] = useState<AnalysisResponse | null>(null)
  const [selectedAnalyses, setSelectedAnalyses] = useState<AnalysisResponse[]>([])
  const [view, setView] = useState<'new' | 'history' | 'exports' | 'workers'>('new')
  const [history, setHistory] = useState<HistoryItem[]>([])
  const [exportJobs, setExportJobs] = useState<ExportJob[]>([])
  const [exportError, setExportError] = useState('')
  const [exportNotice, setExportNotice] = useState<ExportNotice | null>(null)
  const exportStatuses = useRef(new Map<string, ExportJob['status']>())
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

  useEffect(() => {
    let active = true
    async function refreshExports() {
      try {
        const response = await fetch('/api/exports')
        if (!response.ok) throw new Error('No se pudieron consultar las exportaciones')
        const jobs = await response.json() as ExportJob[]
        if (!active) return
        setExportJobs(jobs)
        setExportError('')
        for (const job of jobs) {
          const previousStatus = exportStatuses.current.get(job.id)
          if (previousStatus && previousStatus !== job.status && job.status === 'completed') {
            setExportNotice({
              kind: 'success',
              message: `${job.filename} está lista para descargar.`,
              downloadUrl: job.download_url ?? undefined,
            })
          } else if (previousStatus && previousStatus !== job.status && job.status === 'failed') {
            setExportNotice({
              kind: 'error',
              message: `${job.filename} no se pudo generar: ${job.error ?? 'error desconocido'}`,
            })
          }
          exportStatuses.current.set(job.id, job.status)
        }
      } catch (requestError) {
        if (active) setExportError(requestError instanceof Error ? requestError.message : 'No se pudieron consultar las exportaciones')
      }
    }
    void refreshExports()
    const timer = window.setInterval(() => void refreshExports(), 2500)
    return () => {
      active = false
      window.clearInterval(timer)
    }
  }, [])

  const vectorLabel = useMemo(
    () => components.length > 1 ? `Vector velocidad (${components.join(', ').toUpperCase()})` : components[0]?.toUpperCase(),
    [components],
  )
  const activeComponents = mode === 'moments' && momentsSource === 'components'
    ? momentsComponents
    : components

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
    const analysisComponents = mode === 'moments'
      ? momentsSource === 'components' ? momentsComponents : ['u', 'v']
      : components
    if (!file || analysisComponents.length === 0 || (mode !== 'moments' && windows.length === 0)) {
      setError('Selecciona un archivo y al menos una componente y ventana cuando corresponda.')
      return
    }
    setBusy(true)
    setError('')
    const options = { mode, components: analysisComponents, windows, start_datetime: startDatetime, moments_source: momentsSource, frequency, recurrence_lag: lag, recurrence_repetitions: repetitions, average_seconds: averageSeconds, recurrence_hours: recurrenceHours, tags }
    try {
      const response = await createAnalysisApiAnalysesPost({ file, options: JSON.stringify(options) })
      const payload = response.data as { id: string; task_id: string; status: Status; progress?: number }
      if (response.status !== 202) throw new Error(apiErrorMessage(response))
      setAnalysis({ ...payload, filename: file.name, mode, components: analysisComponents, data_start: startDatetime, status: 'pending', progress: 0, tags: tags.map((name, index) => ({ id: index, name, color: availableTags.find((tag) => tag.name === name)?.color ?? '#14b8a6' })) })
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

  async function exportHistoryItem(
    ids: string[],
    format: 'xlsx' | 'csv',
    includeTimestamps: boolean,
    includeHeaders: boolean,
    includeAverageAndDailySheets: boolean,
  ) {
    const momentsExport = selectedAnalyses[0]?.mode === 'moments'
    const response = await fetch('/api/analyses/export', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        analysis_ids: ids,
        format,
        include_timestamps: includeTimestamps,
        include_headers: includeHeaders,
        include_average_and_daily_sheets: momentsExport && format === 'xlsx' && includeAverageAndDailySheets,
      }),
    })
    if (!response.ok) {
      const payload = await response.json() as { detail?: string }
      throw new Error(payload.detail ?? 'No se pudo iniciar la exportación')
    }
    const job = await response.json() as ExportJob
    exportStatuses.current.set(job.id, job.status)
    setExportJobs((current) => [job, ...current.filter((item) => item.id !== job.id)].slice(0, 20))
    setExportNotice({
      kind: 'info',
      message: `${job.filename} se está generando en segundo plano.`,
    })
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

  async function selectAllDays(ids: string[]) {
    const selected = await Promise.all(ids.map(async (id) => {
      const response = await getAnalysisApiAnalysesAnalysisIdGet(id)
      if (response.status !== 200) throw new Error(`No se pudo cargar el resultado ${id}`)
      return response.data as AnalysisResponse
    }))
    setSelectedAnalyses(selected)
    setAnalysis(selected[0] ?? null)
  }

  function toggleComponent(component: string) {
    const update = (current: string[]) => current.includes(component)
      ? current.filter((item) => item !== component)
      : [...current, component]
    if (mode === 'moments' && momentsSource === 'components') {
      setMomentsComponents(update)
    } else {
      setComponents(update)
    }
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

        {exportNotice && <div role={exportNotice.kind === 'error' ? 'alert' : 'status'} aria-live="polite" className={`mb-6 flex flex-wrap items-center justify-between gap-3 border p-4 text-sm ${exportNotice.kind === 'success' ? 'border-teal-300 bg-teal-50 text-teal-950' : exportNotice.kind === 'error' ? 'border-red-300 bg-red-50 text-red-900' : 'border-sky-300 bg-sky-50 text-sky-950'}`}>
          <p>{exportNotice.message}</p>
          <div className="flex items-center gap-3">
            <button type="button" onClick={() => setView('exports')} className="font-bold underline">Ver exportaciones</button>
            {exportNotice.downloadUrl && <a href={exportNotice.downloadUrl} className="font-bold underline">Descargar ahora</a>}
            <button type="button" aria-label="Cerrar aviso" onClick={() => setExportNotice(null)} className="px-2 text-lg leading-none">×</button>
          </div>
        </div>}

        <div className="grid items-start gap-6 lg:grid-cols-[360px_1fr]">
          {view === 'new' && <NewAnalysisView file={file} startDatetime={startDatetime} components={activeComponents} windows={windows} mode={mode} momentsSource={momentsSource} frequency={frequency} lag={lag} repetitions={repetitions} averageSeconds={averageSeconds} recurrenceHours={recurrenceHours} tags={tags} availableTags={availableTags} busy={busy} running={running} error={error} vectorLabel={mode === 'moments' ? (momentsSource === 'calculated' ? 'Importar magnitud V' : `Calcular V con ${momentsComponents.join(', ').toUpperCase()}`) : vectorLabel} onSubmit={submit} onFileChange={setFile} onStartChange={setStartDatetime} onToggleComponent={toggleComponent} onToggleWindow={toggleWindow} onModeChange={setMode} onMomentsSourceChange={setMomentsSource} onFrequencyChange={setFrequency} onLagChange={setLag} onRepetitionsChange={setRepetitions} onAverageSecondsChange={setAverageSeconds} onRecurrenceHoursChange={setRecurrenceHours} onTagsChange={setTags} onAddTag={addTag} />}
          {view === 'history' && <HistoryView history={history} historyStart={historyStart} historyEnd={historyEnd} historyTags={historyTags} availableTags={availableTags} analyses={selectedAnalyses} analysis={analysis} chartRef={chartRef} frequency={frequency} visibleHours={visibleHours} deletingId={deletingId} loadingId={loadingId} onStartChange={setHistoryStart} onEndChange={setHistoryEnd} onTagsChange={setHistoryTags} onOpen={(id) => void openHistoryItem(id)} onSelectAll={selectAllDays} onClearSelection={() => { setSelectedAnalyses([]); setAnalysis(null) }} onDelete={(id) => void deleteHistoryItem(id)} onExport={exportHistoryItem} />}
          {view === 'exports' && <ExportsView jobs={exportJobs} error={exportError} />}
          {view === 'workers' && <WorkersView workers={workers} />}
        </div>
      </div>
    </main>
  )
}

export default App
