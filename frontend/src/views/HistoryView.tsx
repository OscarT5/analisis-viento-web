import { useState, type RefObject } from 'react'
import { Trash2 } from 'lucide-react'

import { AnalysisChart } from '../components/AnalysisChart'
import type { AnalysisResponse, HistoryItem, Tag } from '../types'

type HistoryViewProps = {
  history: HistoryItem[]
  historyStart: string
  historyEnd: string
  historyTags: string[]
  availableTags: Tag[]
  analysis: AnalysisResponse | null
  analyses: AnalysisResponse[]
  chartRef: RefObject<HTMLDivElement | null>
  frequency: 'frequency' | 'relative'
  visibleHours: number
  onStartChange: (value: string) => void
  onEndChange: (value: string) => void
  onTagsChange: (value: string[]) => void
  onDelete: (id: string) => void
  deletingId: string | null
  loadingId: string | null
  onExport: (id: string, format: 'xlsx' | 'csv', includeTimestamps: boolean, includeHeaders: boolean) => Promise<void>
  onOpen: (id: string) => void
  onClearSelection: () => void
}

function formatDateTime(value: string) {
  return new Intl.DateTimeFormat('es-MX', { dateStyle: 'medium', timeStyle: 'medium' }).format(new Date(value))
}

function formatAnalysisMode(mode: HistoryItem['mode']) {
  return mode === 'graphic' ? 'Gráfico' : mode === 'histogram' ? 'Histograma' : mode === 'recurrence' ? 'Diagrama de recurrencia' : 'Fourier / Van der Hoven'
}

function combineResults(analyses: AnalysisResponse[]) {
  const first = analyses[0]
  if (!first?.result) return null
  const results = analyses.flatMap((analysis) => analysis.result ? [{ analysis, result: analysis.result }] : [])
  if (results.length === 0) return null
  const mode = first.result.mode
  const result = first.result
  if (mode === 'recurrence') {
    return {
      ...result,
      title: `Comparación de ${results.length} diagramas de recurrencia`,
      recurrence: results.flatMap(({ analysis, result: item }) => (item.recurrence ?? []).map((series) => ({
        ...series,
        name: `${analysis.filename} · ${series.name}`,
      }))),
    }
  }
  if (mode === 'histogram') {
    return {
      ...result,
      title: `Comparación de ${results.length} histogramas`,
      histogram: {
        ...result.histogram,
        series: results.flatMap(({ analysis, result: item }) => (item.histogram?.series ?? []).map((series) => ({
          ...series,
          name: `${analysis.filename} · ${series.name}`,
        }))),
      },
    }
  }
  if (mode === 'spectrum') {
    return {
      ...result,
      title: `Comparación de ${results.length} espectros`,
      spectrum: {
        spectrum: results.flatMap(({ analysis, result: item }) => (item.spectrum?.spectrum ?? []).map((series) => ({
          ...series,
          name: `${analysis.filename} · ${series.name}`,
        }))),
        decomposition: results.flatMap(({ analysis, result: item }) => (item.spectrum?.decomposition ?? []).map((series) => ({
          ...series,
          name: `${analysis.filename} · ${series.name}`,
        }))),
      },
    }
  }
  return {
    ...result,
    title: `Comparación de ${results.length} gráficos`,
    windows: results.flatMap(({ analysis, result: item }) => item.windows.map((series) => ({
      ...series,
      window: series.window,
      points: series.points,
      name: `${analysis.filename} · ${series.window}s`,
    }))),
  }
}

export function HistoryView(props: HistoryViewProps) {
  const [exportFormat, setExportFormat] = useState<'xlsx' | 'csv'>('xlsx')
  const [includeTimestamps, setIncludeTimestamps] = useState(true)
  const [includeHeaders, setIncludeHeaders] = useState(true)
  const [exporting, setExporting] = useState(false)

  const combinedResult = combineResults(props.analyses)
  const visibleHistory = props.analysis
    ? props.history.filter((item) => item.mode === props.analysis?.mode)
    : props.history

  async function exportSelected() {
    if (!props.analysis) return
    setExporting(true)
    try {
      await props.onExport(props.analysis.id, exportFormat, includeTimestamps, includeHeaders)
    } finally {
      setExporting(false)
    }
  }

  return (
    <>
      <section className="max-h-155 overflow-y-auto border border-slate-200 bg-white p-6 shadow-xl shadow-slate-900/5 sm:p-7">
        <div className="flex items-center justify-between gap-4"><div><h2 className="font-serif text-2xl font-normal">Resultados guardados</h2>{props.analysis && <p className="mt-1 text-xs font-semibold text-teal-800">Mostrando solo {formatAnalysisMode(props.analysis.mode).toLocaleLowerCase()} para comparar</p>}</div><div className="flex items-center gap-3"><span className="text-xs font-bold uppercase tracking-wider text-slate-400">{visibleHistory.length} encontrados</span>{props.analysis && <button type="button" onClick={props.onClearSelection} className="text-xs font-semibold text-slate-500 underline">Limpiar selección</button>}</div></div>
        <div className="mt-6 grid gap-3 sm:grid-cols-2"><label className="text-xs font-bold uppercase tracking-wider text-slate-500">Desde<input type="date" value={props.historyStart} onChange={(event) => props.onStartChange(event.target.value)} className="mt-2 w-full border border-stone-300 px-3 py-2 text-sm font-normal" /></label><label className="text-xs font-bold uppercase tracking-wider text-slate-500">Hasta<input type="date" value={props.historyEnd} onChange={(event) => props.onEndChange(event.target.value)} className="mt-2 w-full border border-stone-300 px-3 py-2 text-sm font-normal" /></label></div>
        <div className="mt-3"><label className="text-xs font-bold uppercase tracking-wider text-slate-500">Etiquetas<select aria-label="Filtrar por etiquetas" value="" onChange={(event) => { const value = event.target.value; if (value && !props.historyTags.includes(value)) props.onTagsChange([...props.historyTags, value]) }} className="mt-2 w-full border border-stone-300 bg-white px-3 py-2 text-sm font-normal"><option value="">Todas las etiquetas</option>{props.availableTags.filter((tag) => !props.historyTags.includes(tag.name)).map((tag) => <option key={tag.id} value={tag.name}>{tag.name}</option>)}</select></label></div>
        {props.historyTags.length > 0 && <div className="mt-3 flex flex-wrap items-center gap-2"><span className="text-xs font-bold uppercase tracking-wider text-slate-500">Filtrando por:</span>{props.historyTags.map((name) => { const tag = props.availableTags.find((item) => item.name === name); return <span key={name} style={tag ? { backgroundColor: `${tag.color}22`, color: tag.color, borderColor: `${tag.color}66` } : undefined} className="inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-xs font-bold">{name}<button type="button" aria-label={`Quitar filtro ${name}`} onClick={() => props.onTagsChange(props.historyTags.filter((item) => item !== name))}>×</button></span> })}<button type="button" onClick={() => props.onTagsChange([])} className="text-xs font-semibold text-slate-500 underline">Mostrar todos</button></div>}
          <div className="mt-6 space-y-2">{visibleHistory.map((item) => <div key={item.id} className={`border p-3 ${props.analyses.some((analysis) => analysis.id === item.id) ? 'border-teal-500 bg-teal-50' : 'border-stone-200 bg-stone-50'}`}><div className="flex items-start gap-3"><button type="button" disabled={props.deletingId === item.id || props.loadingId === item.id} onClick={() => props.onOpen(item.id)} className="min-w-0 flex-1 text-left transition hover:text-teal-800 disabled:cursor-wait disabled:opacity-50"><span className="block text-sm font-bold text-slate-800">{props.loadingId === item.id ? 'Cargando resultado...' : formatDateTime(item.data_start)}</span><span className="mt-1 block text-xs font-semibold text-teal-800">{formatAnalysisMode(item.mode)}{props.analyses.some((analysis) => analysis.id === item.id) ? ' · seleccionado' : ''}</span><span className="mt-1 block text-xs text-slate-500">{props.loadingId === item.id ? 'Consultando datos guardados...' : `${item.status} · ${item.components.join(', ').toUpperCase()} · ${item.sample_count?.toLocaleString('es-MX') ?? 'calculando'} datos`}</span><span className="mt-2 flex flex-wrap gap-1.5">{item.tags.map((tag) => <span key={tag.id} style={{ backgroundColor: `${tag.color}22`, color: tag.color, borderColor: `${tag.color}66` }} className="rounded-full border px-2 py-0.5 text-[11px] font-bold">{tag.name}</span>)}</span></button><button type="button" disabled={props.deletingId === item.id || props.loadingId === item.id} title="Eliminar análisis" aria-label="Eliminar análisis" onClick={() => { if (window.confirm('¿Eliminar este análisis y todos sus resultados? Esta acción no se puede deshacer.')) props.onDelete(item.id) }} className="shrink-0 border border-red-200 p-2 text-red-700 transition hover:bg-red-50 hover:text-red-900 disabled:cursor-wait disabled:opacity-50">{props.deletingId === item.id ? <span className="px-0.5 text-xs font-bold">...</span> : <Trash2 size={16} strokeWidth={1.8} />}</button></div>{props.deletingId === item.id && <p className="mt-2 text-xs font-semibold text-red-700">Eliminando análisis y resultados...</p>}{props.loadingId === item.id && <p className="mt-2 text-xs font-semibold text-teal-700">Cargando resultado...</p>}</div>)}</div>
        {props.history.length === 0 && <p className="mt-8 text-sm text-slate-500">No hay análisis registrados para ese rango.</p>}
      </section>

      <section className="min-h-155 border border-slate-200 bg-white p-4 shadow-xl shadow-slate-900/5 sm:p-7">
        {props.analysis?.error && <div className="border border-red-200 bg-red-50 p-4 text-sm text-red-800"><p className="font-semibold">Error de validación</p><p className="mt-1">{props.analysis.error}</p></div>}
        {combinedResult && props.analysis ? <><div className="flex flex-wrap items-start justify-between gap-4 border-b border-stone-200 pb-5"><div><p className="text-xs font-bold uppercase tracking-[0.16em] text-black">Resultados seleccionados ({props.analyses.length})</p><h2 className="mt-2 font-serif text-3xl font-normal">{combinedResult.title}</h2><p className="mt-3 text-sm text-slate-500">{formatDateTime(combinedResult.data_start)} → {formatDateTime(combinedResult.data_end)} · {combinedResult.sample_count.toLocaleString('es-MX')} datos combinados</p></div><div className="text-right text-sm text-slate-500"><div className="font-bold uppercase tracking-wider text-slate-700">{props.analysis.status}</div><div>{props.analysis.progress}%</div></div></div><div className="mt-5 border border-stone-200 bg-stone-50 p-4"><p className="text-sm font-semibold text-slate-800">Comparando {props.analyses.length} resultados del mismo tipo: {formatAnalysisMode(props.analysis.mode)}</p></div><div className="mt-5 border border-slate-200 bg-slate-50 p-4"><div className="flex flex-wrap items-center gap-4"><label className="text-xs font-bold uppercase tracking-wider text-slate-600">Formato<select value={exportFormat} onChange={(event) => setExportFormat(event.target.value as 'xlsx' | 'csv')} className="ml-2 border border-slate-300 bg-white px-2 py-1 text-xs font-normal"><option value="xlsx">Excel</option><option value="csv">CSV</option></select></label><label className="flex items-center gap-2 text-xs font-semibold text-slate-600"><input type="checkbox" checked={includeTimestamps} onChange={(event) => setIncludeTimestamps(event.target.checked)} className="h-4 w-4 accent-teal-700" />Incluir fecha/hora</label><label className="flex items-center gap-2 text-xs font-semibold text-slate-600"><input type="checkbox" checked={includeHeaders} onChange={(event) => setIncludeHeaders(event.target.checked)} className="h-4 w-4 accent-teal-700" />Incluir encabezados</label><button type="button" disabled={exporting} onClick={() => void exportSelected()} className="bg-teal-700 px-4 py-2 text-xs font-bold uppercase tracking-wider text-white hover:bg-teal-800 disabled:opacity-50">{exporting ? 'Exportando...' : 'Exportar resultados'}</button></div></div><AnalysisChart result={combinedResult} chartRef={props.chartRef} frequency={props.frequency} visibleHours={props.visibleHours} recurrenceStepSeconds={props.analysis.parameters?.average_seconds ?? 1} /></> : <div className="flex min-h-125 items-center justify-center text-center text-slate-500">Selecciona un resultado para verlo.</div>}
      </section>
    </>
  )
}
