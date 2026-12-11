import { useState, type RefObject } from 'react'
import { Trash2 } from 'lucide-react'

import { AnalysisChart } from '../components/AnalysisChart'
import type { AnalysisResponse, AnalysisResult, HistoryItem, Tag } from '../types'

type MomentDay = NonNullable<AnalysisResult['moments']>['days'][number]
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
  onExport: (ids: string[], format: 'xlsx' | 'csv', includeTimestamps: boolean, includeHeaders: boolean, includeAverageAndDailySheets: boolean) => Promise<void>
  onOpen: (id: string) => void
  onSelectAll: (ids: string[]) => Promise<void>
  onClearSelection: () => void
}

function formatDateTime(value: string) {
  return new Intl.DateTimeFormat('es-MX', { dateStyle: 'medium', timeStyle: 'medium' }).format(new Date(value))
}

function averageMetric(days: MomentDay[], key: keyof Omit<MomentDay, 'date'>) {
  const values = days
    .map((day) => day[key])
    .filter((value): value is number => value !== null)
  return values.length > 0
    ? values.reduce((total, value) => total + value, 0) / values.length
    : null
}

function formatAnalysisMode(mode: HistoryItem['mode']) {
  return mode === 'graphic' ? 'Gráfico' : mode === 'histogram' ? 'Histograma' : mode === 'recurrence' ? 'Diagrama de recurrencia' : mode === 'spectrum' ? 'Fourier / Van der Hoven' : 'Momentos de velocidad'
}

function combineResults(analyses: AnalysisResponse[]) {
  const first = analyses[0]
  if (!first?.result) return null
  const results = analyses.flatMap((analysis) => analysis.result ? [{ analysis, result: analysis.result }] : [])
  if (results.length === 0) return null
  const mode = first.result.mode
  const result = first.result
  if (mode === 'moments') {
    const days = results.flatMap(({ result: item }) => item.moments?.days ?? [])
      .sort((left, right) => left.date.localeCompare(right.date))
    return {
      ...result,
      title: `Momentos de ${days.length} ${days.length === 1 ? 'día' : 'días'}`,
      sample_count: days.reduce((total, day) => total + day.sample_count, 0),
      data_start: days[0]?.date ?? result.data_start,
      data_end: days[days.length - 1]?.date ?? result.data_end,
      moments: { days },
    }
  }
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
  const [includeAverageAndDailySheets, setIncludeAverageAndDailySheets] = useState(true)
  const [selectingAll, setSelectingAll] = useState(false)
  const [actionError, setActionError] = useState('')

  const combinedResult = combineResults(props.analyses)
  const visibleHistory = props.analysis
    ? props.history.filter((item) => item.mode === props.analysis?.mode)
    : props.history
  const momentIds = visibleHistory
    .filter((item) => item.mode === 'moments' && item.status === 'completed')
    .map((item) => item.id)

  async function exportSelected() {
    if (!props.analysis) return
    setExporting(true)
    setActionError('')
    try {
      await props.onExport(
        props.analyses.map((analysis) => analysis.id),
        exportFormat,
        includeTimestamps,
        includeHeaders,
        includeAverageAndDailySheets,
      )
    } catch (error) {
      setActionError(error instanceof Error ? error.message : 'No se pudieron exportar los resultados')
    } finally {
      setExporting(false)
    }
  }

  async function selectAllDays() {
    setSelectingAll(true)
    setActionError('')
    try {
      await props.onSelectAll(momentIds)
    } catch (error) {
      setActionError(error instanceof Error ? error.message : 'No se pudieron cargar los días')
    } finally {
      setSelectingAll(false)
    }
  }

  return (
    <>
      <section className="max-h-155 overflow-y-auto border border-slate-200 bg-white p-6 shadow-xl shadow-slate-900/5 sm:p-7">
        <div className="flex items-center justify-between gap-4"><div><h2 className="font-serif text-2xl font-normal">Resultados guardados</h2>{props.analysis && <p className="mt-1 text-xs font-semibold text-teal-800">Mostrando solo {formatAnalysisMode(props.analysis.mode).toLocaleLowerCase()} para comparar</p>}</div><div className="flex items-center gap-3"><span className="text-xs font-bold uppercase tracking-wider text-slate-400">{visibleHistory.length} encontrados</span>{momentIds.length > 0 && (!props.analysis || props.analysis.mode === 'moments') && <button type="button" disabled={selectingAll} onClick={() => void selectAllDays()} className="text-xs font-semibold text-teal-700 underline disabled:opacity-50">{selectingAll ? 'Cargando días...' : `Seleccionar ${momentIds.length} días`}</button>}{props.analysis && <button type="button" onClick={props.onClearSelection} className="text-xs font-semibold text-slate-500 underline">Limpiar selección</button>}</div></div>
        <div className="mt-6 grid gap-3 sm:grid-cols-2"><label className="text-xs font-bold uppercase tracking-wider text-slate-500">Desde<input type="date" value={props.historyStart} onChange={(event) => props.onStartChange(event.target.value)} className="mt-2 w-full border border-stone-300 px-3 py-2 text-sm font-normal" /></label><label className="text-xs font-bold uppercase tracking-wider text-slate-500">Hasta<input type="date" value={props.historyEnd} onChange={(event) => props.onEndChange(event.target.value)} className="mt-2 w-full border border-stone-300 px-3 py-2 text-sm font-normal" /></label></div>
        <div className="mt-3"><label className="text-xs font-bold uppercase tracking-wider text-slate-500">Etiquetas<select aria-label="Filtrar por etiquetas" value="" onChange={(event) => { const value = event.target.value; if (value && !props.historyTags.includes(value)) props.onTagsChange([...props.historyTags, value]) }} className="mt-2 w-full border border-stone-300 bg-white px-3 py-2 text-sm font-normal"><option value="">Todas las etiquetas</option>{props.availableTags.filter((tag) => !props.historyTags.includes(tag.name)).map((tag) => <option key={tag.id} value={tag.name}>{tag.name}</option>)}</select></label></div>
        {props.historyTags.length > 0 && <div className="mt-3 flex flex-wrap items-center gap-2"><span className="text-xs font-bold uppercase tracking-wider text-slate-500">Filtrando por:</span>{props.historyTags.map((name) => { const tag = props.availableTags.find((item) => item.name === name); return <span key={name} style={tag ? { backgroundColor: `${tag.color}22`, color: tag.color, borderColor: `${tag.color}66` } : undefined} className="inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-xs font-bold">{name}<button type="button" aria-label={`Quitar filtro ${name}`} onClick={() => props.onTagsChange(props.historyTags.filter((item) => item !== name))}>×</button></span> })}<button type="button" onClick={() => props.onTagsChange([])} className="text-xs font-semibold text-slate-500 underline">Mostrar todos</button></div>}
          <div className="mt-6 space-y-2">{visibleHistory.map((item) => <div key={item.id} className={`border p-3 ${props.analyses.some((analysis) => analysis.id === item.id) ? 'border-teal-500 bg-teal-50' : 'border-stone-200 bg-stone-50'}`}><div className="flex items-start gap-3"><button type="button" disabled={props.deletingId === item.id || props.loadingId === item.id} onClick={() => props.onOpen(item.id)} className="min-w-0 flex-1 text-left transition hover:text-teal-800 disabled:cursor-wait disabled:opacity-50"><span className="block text-sm font-bold text-slate-800">{props.loadingId === item.id ? 'Cargando resultado...' : formatDateTime(item.data_start)}</span><span className="mt-1 block text-xs font-semibold text-teal-800">{formatAnalysisMode(item.mode)}{props.analyses.some((analysis) => analysis.id === item.id) ? ' · seleccionado' : ''}</span><span className="mt-1 block text-xs text-slate-500">{props.loadingId === item.id ? 'Consultando datos guardados...' : `${item.status} · ${item.components.join(', ').toUpperCase()} · ${item.sample_count?.toLocaleString('es-MX') ?? 'calculando'} datos`}</span><span className="mt-2 flex flex-wrap gap-1.5">{item.tags.map((tag) => <span key={tag.id} style={{ backgroundColor: `${tag.color}22`, color: tag.color, borderColor: `${tag.color}66` }} className="rounded-full border px-2 py-0.5 text-[11px] font-bold">{tag.name}</span>)}</span></button><button type="button" disabled={props.deletingId === item.id || props.loadingId === item.id} title="Eliminar análisis" aria-label="Eliminar análisis" onClick={() => { if (window.confirm('¿Eliminar este análisis y todos sus resultados? Esta acción no se puede deshacer.')) props.onDelete(item.id) }} className="shrink-0 border border-red-200 p-2 text-red-700 transition hover:bg-red-50 hover:text-red-900 disabled:cursor-wait disabled:opacity-50">{props.deletingId === item.id ? <span className="px-0.5 text-xs font-bold">...</span> : <Trash2 size={16} strokeWidth={1.8} />}</button></div>{props.deletingId === item.id && <p className="mt-2 text-xs font-semibold text-red-700">Eliminando análisis y resultados...</p>}{props.loadingId === item.id && <p className="mt-2 text-xs font-semibold text-teal-700">Cargando resultado...</p>}</div>)}</div>
        {props.history.length === 0 && <p className="mt-8 text-sm text-slate-500">No hay análisis registrados para ese rango.</p>}
      </section>

      <section className="min-h-155 border border-slate-200 bg-white p-4 shadow-xl shadow-slate-900/5 sm:p-7">
        {actionError && <p className="mb-4 border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">{actionError}</p>}
        {props.analysis?.error && <div className="border border-red-200 bg-red-50 p-4 text-sm text-red-800"><p className="font-semibold">Error de validación</p><p className="mt-1">{props.analysis.error}</p></div>}
        {combinedResult && props.analysis ? <>
          <div className="flex flex-wrap items-start justify-between gap-4 border-b border-stone-200 pb-5">
            <div>
              <p className="text-xs font-bold uppercase tracking-[0.16em] text-black">Resultados seleccionados ({props.analyses.length})</p>
              <h2 className="mt-2 font-serif text-3xl font-normal">{combinedResult.title}</h2>
              <p className="mt-3 text-sm text-slate-500">{formatDateTime(combinedResult.data_start)} → {formatDateTime(combinedResult.data_end)} · {combinedResult.sample_count.toLocaleString('es-MX')} datos combinados</p>
            </div>
            <div className="text-right text-sm text-slate-500"><div className="font-bold uppercase tracking-wider text-slate-700">{props.analysis.status}</div><div>{props.analysis.progress}%</div></div>
          </div>
          {props.analyses.length > 1 && <div className="mt-5 border border-teal-200 bg-teal-50 p-4"><p className="text-sm font-semibold text-teal-950">Promedio de {props.analyses.length} análisis seleccionados</p><p className="mt-1 text-xs text-teal-800">Se muestra también el detalle de cada fecha en la tabla.</p></div>}
          <div className="mt-5 border border-slate-200 bg-slate-50 p-4">
            <div className="flex flex-wrap items-center gap-4">
              <label className="text-xs font-bold uppercase tracking-wider text-slate-600">Formato<select value={exportFormat} onChange={(event) => setExportFormat(event.target.value as 'xlsx' | 'csv')} className="ml-2 border border-slate-300 bg-white px-2 py-1 text-xs font-normal"><option value="xlsx">Excel</option><option value="csv">CSV</option></select></label>
              <label className="flex items-center gap-2 text-xs font-semibold text-slate-600"><input type="checkbox" checked={includeTimestamps} onChange={(event) => setIncludeTimestamps(event.target.checked)} className="h-4 w-4 accent-teal-700" />Incluir hora exacta</label>
              <label className="flex items-center gap-2 text-xs font-semibold text-slate-600"><input type="checkbox" checked={includeHeaders} onChange={(event) => setIncludeHeaders(event.target.checked)} className="h-4 w-4 accent-teal-700" />Incluir encabezados</label>
              {props.analysis.mode === 'moments' && exportFormat === 'xlsx' && <label className="flex items-center gap-2 text-xs font-semibold text-slate-600"><input type="checkbox" checked={includeAverageAndDailySheets} onChange={(event) => setIncludeAverageAndDailySheets(event.target.checked)} className="h-4 w-4 accent-teal-700" />Incluir hoja promedio y hojas por día</label>}
              <button type="button" disabled={exporting} onClick={() => void exportSelected()} className="bg-teal-700 px-4 py-2 text-xs font-bold uppercase tracking-wider text-white hover:bg-teal-800 disabled:opacity-50">{exporting ? 'Enviando...' : 'Generar exportación'}</button>
            </div>
            {props.analysis.mode === 'moments' && exportFormat === 'xlsx' && includeAverageAndDailySheets && <p className="mt-3 text-xs leading-5 text-slate-500">Cada hoja diaria incluye las muestras de 0,1 s, las componentes Ux, Uy y Uz disponibles, V y sus potencias V², V³ y V⁴.</p>}
          </div>
          <AnalysisChart result={combinedResult} chartRef={props.chartRef} frequency={props.frequency} visibleHours={props.visibleHours} recurrenceStepSeconds={props.analysis.parameters?.average_seconds ?? 1} />
          {combinedResult.mode === 'moments' && combinedResult.moments && <div className="mt-6 overflow-x-auto border border-slate-200">
            <table className="min-w-full text-right text-xs">
              <thead className="bg-slate-100 text-slate-700"><tr>
                <th className="px-3 py-2 text-left">Fecha</th><th className="px-3 py-2">ni</th><th className="px-3 py-2">Σ V</th><th className="px-3 py-2">Σ V²</th><th className="px-3 py-2">Σ V³</th><th className="px-3 py-2">Σ V⁴</th>
              </tr></thead>
              <tbody>{combinedResult.moments.days.map((day) => {
                const formatValue = (value: number | null) => value === null ? 'Sin datos' : value.toLocaleString('es-MX', { maximumSignificantDigits: 9 })
                return <tr key={day.date} className="border-t border-slate-200">
                  <td className="whitespace-nowrap px-3 py-2 text-left">{formatDateTime(day.date)}</td><td className="px-3 py-2">{day.sample_count.toLocaleString('es-MX')}</td>
                  <td className="px-3 py-2">{formatValue(day.sum_v)}</td><td className="px-3 py-2">{formatValue(day.sum_v2)}</td><td className="px-3 py-2">{formatValue(day.sum_v3)}</td><td className="px-3 py-2">{formatValue(day.sum_v4)}</td>
                </tr>
              })}</tbody>
              {props.analyses.length > 1 && <tfoot className="border-t-2 border-teal-300 bg-teal-50 font-bold text-teal-950"><tr>
                <th className="px-3 py-2 text-left">Promedio</th>
                {(['sample_count', 'sum_v', 'sum_v2', 'sum_v3', 'sum_v4'] as const).map((key) => {
                  const average = averageMetric(combinedResult.moments?.days ?? [], key)
                  return <td key={key} className="px-3 py-2">{average === null ? 'Sin datos' : average.toLocaleString('es-MX', { maximumSignificantDigits: 9 })}</td>
                })}
              </tr></tfoot>}
            </table>
          </div>}
        </> : <div className="flex min-h-125 items-center justify-center text-center text-slate-500">Selecciona un resultado para verlo.</div>}
      </section>
    </>
  )
}
