import { useState, type FormEvent } from 'react'
import { CircleHelp } from 'lucide-react'

import type { Mode, MomentsSource, Tag } from '../types'

const WINDOWS = [1, 30, 60, 300, 600]

type NewAnalysisViewProps = {
  file: File | null
  startDatetime: string
  components: string[]
  windows: number[]
  mode: Mode
  momentsSource: MomentsSource
  frequency: 'frequency' | 'relative'
  lag: number
  repetitions: number
  averageSeconds: number
  recurrenceHours: number
  tags: string[]
  availableTags: Tag[]
  busy: boolean
  running: boolean
  error: string
  vectorLabel?: string
  onSubmit: (event: FormEvent<HTMLFormElement>) => void
  onFileChange: (file: File | null) => void
  onStartChange: (value: string) => void
  onToggleComponent: (component: string) => void
  onToggleWindow: (window: number) => void
  onModeChange: (mode: Mode) => void
  onMomentsSourceChange: (source: MomentsSource) => void
  onFrequencyChange: (frequency: 'frequency' | 'relative') => void
  onLagChange: (value: number) => void
  onRepetitionsChange: (value: number) => void
  onAverageSecondsChange: (value: number) => void
  onRecurrenceHoursChange: (value: number) => void
  onTagsChange: (tags: string[]) => void
  onAddTag: (tag: string, color?: string) => Promise<void>
}

export function NewAnalysisView(props: NewAnalysisViewProps) {
  const [fileError, setFileError] = useState('')
  const [tagInput, setTagInput] = useState('')
  const [tagColor, setTagColor] = useState(() => `#${Math.floor(Math.random() * 0xffffff).toString(16).padStart(6, '0')}`)
  const [submitAttempted, setSubmitAttempted] = useState(false)

  async function addTag(value: string) {
    const tag = value.trim()
    if (tag && !props.tags.some((item) => item.toLocaleLowerCase() === tag.toLocaleLowerCase())) {
      await props.onAddTag(tag, tagColor)
      setTagColor(`#${Math.floor(Math.random() * 0xffffff).toString(16).padStart(6, '0')}`)
    }
    setTagInput('')
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    setSubmitAttempted(true)
    props.onSubmit(event)
  }

  function handleFileChange(file: File | null) {
    if (!file) {
      setFileError('')
      props.onFileChange(null)
      return
    }
    const extension = file.name.slice(file.name.lastIndexOf('.')).toLowerCase()
    const allowedExtensions = props.mode === 'moments' ? ['.xlsx', '.xlsm', '.csv'] : ['.xlsx', '.xlsm']
    if (!allowedExtensions.includes(extension)) {
      setFileError(props.mode === 'moments'
        ? 'Formato no válido. Selecciona un archivo .xlsx, .xlsm o .csv.'
        : 'Formato no válido. Selecciona un archivo .xlsx o .xlsm.')
      props.onFileChange(null)
      return
    }
    setFileError('')
    props.onFileChange(file)
  }

  function handleModeChange(mode: Mode) {
    if (mode !== 'moments' && props.file?.name.toLowerCase().endsWith('.csv')) {
      props.onFileChange(null)
      setFileError('El archivo CSV solo se puede usar en el modo Momentos.')
    }
    props.onModeChange(mode)
  }

  return (
    <form noValidate onSubmit={handleSubmit} className="col-span-full w-full border border-slate-200 bg-white p-6 shadow-xl shadow-slate-900/5 sm:p-8">
      <div className="mb-8 flex flex-wrap items-end justify-between gap-4 border-b border-slate-200 pb-5">
        <div><p className="text-xs font-bold uppercase tracking-[0.18em] text-teal-700">Configuración del experimento</p><h2 className="mt-2 font-serif text-3xl font-normal text-slate-950">Nuevo análisis</h2></div>
        <span className="border border-teal-200 bg-teal-50 px-3 py-2 text-xs font-bold uppercase tracking-wider text-teal-800">{props.vectorLabel || 'Sin selección'}</span>
      </div>

      <div className="flex items-center gap-2">
        <label className="block text-sm font-semibold text-neutral-800" htmlFor="file" title="Archivo de mediciones">{props.mode !== 'moments' ? 'Archivo Excel' : props.momentsSource === 'calculated' ? 'Archivo calculado para importar' : 'Archivo de datos sin procesar para analizar'}</label>
        <a href="#formato-archivo" title="Ver formato requerido" aria-label="Ver formato requerido" className="border border-neutral-300 p-1 text-neutral-600 transition hover:border-black hover:text-black focus:outline-none focus:ring-2 focus:ring-black focus:ring-offset-1">
          <CircleHelp size={16} aria-hidden="true" />
        </a>
      </div>
      <input id="file" title={props.mode === 'moments' ? 'Selecciona un archivo .xlsx, .xlsm o .csv con las mediciones' : 'Selecciona un archivo .xlsx o .xlsm con las mediciones'} type="file" accept={props.mode === 'moments' ? '.xlsx,.xlsm,.csv' : '.xlsx,.xlsm'} required={!props.file} aria-invalid={Boolean(fileError || (submitAttempted && !props.file))} aria-describedby={fileError || (submitAttempted && !props.file) ? 'file-error' : undefined} onChange={(event) => handleFileChange(event.target.files?.[0] ?? null)} className={`mt-2 block w-full cursor-pointer border border-dashed bg-white px-4 py-4 text-sm text-neutral-600 transition file:mr-4 file:border-0 file:bg-black file:px-4 file:py-2 file:text-xs file:font-bold file:text-white ${fileError || (submitAttempted && !props.file) ? 'border-red-400 hover:border-red-600' : 'border-neutral-300 hover:border-black'}`} />
      {fileError && <p id="file-error" className="mt-2 border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">{fileError}</p>}
      {submitAttempted && !props.file && !fileError && <p id="file-error" className="mt-2 border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">Selecciona un archivo de mediciones antes de continuar.</p>}

      <section id="formato-archivo" className="mt-5 scroll-mt-6 border border-teal-200 bg-teal-50 p-4 text-sm text-teal-950">
        <h3 className="font-semibold">Formato requerido</h3>
        {props.mode === 'moments'
          ? <ul className="mt-2 list-disc space-y-1 pl-5 leading-5"><li>Usa <strong>.xlsx</strong>, <strong>.xlsm</strong> o <strong>.csv</strong>.</li><li>{props.momentsSource === 'components' ? <>Para analizar datos sin procesar, el archivo debe incluir las componentes seleccionadas (por ejemplo, <strong>Ux</strong>, <strong>Uy</strong> o <strong>Uz</strong>); se calcula V y sus potencias.</> : <>Para importar, el archivo debe tener una columna de magnitud calculada, como <strong>Magnitud horizontal</strong>; las potencias existentes se importan y las faltantes se derivan.</>}</li><li>Las filas sin valores numéricos se omiten. Registra la fecha y hora exacta del primer dato.</li></ul>
          : <ul className="mt-2 list-disc space-y-1 pl-5 leading-5"><li>Usa un archivo de Excel con extensión <strong>.xlsx</strong> o <strong>.xlsm</strong>.</li><li>Las tres primeras columnas deben contener, en este orden, las componentes <strong>U</strong>, <strong>V</strong> y <strong>W</strong>.</li><li>Cada fila debe tener tres valores numéricos; no incluyas encabezados ni filas vacías.</li><li>Los datos se interpretan como 10 mediciones por segundo.</li></ul>}
      </section>

      <label className="mt-6 block text-sm font-semibold text-neutral-800" htmlFor="start-datetime" title="Fecha y hora asociada a la primera fila del archivo">Fecha y hora del primer dato</label>
      <input id="start-datetime" title="Registra la fecha y hora de inicio; en Momentos se acepta precisión de décimas de segundo" type="datetime-local" step={props.mode === 'moments' ? '0.1' : '1'} value={props.startDatetime} onChange={(event) => props.onStartChange(event.target.value)} className="mt-2 w-full border border-neutral-300 bg-white px-3 py-3 text-sm outline-none transition focus:border-black focus:ring-2 focus:ring-neutral-200" required />
      <p className="mt-2 text-xs leading-5 text-neutral-500">El final se calcula con la cantidad de filas del Excel y 10 muestras por segundo.</p>

      <label className="mt-6 block text-sm font-semibold text-neutral-800" htmlFor="analysis-tags">Etiquetas</label>
      {props.tags.length > 0 && <div className="mt-2 flex flex-wrap gap-2">
        {props.tags.map((tag) => {
          const color = props.availableTags.find((item) => item.name.toLocaleLowerCase() === tag.toLocaleLowerCase())?.color ?? '#14b8a6'
          return <span key={tag} style={{ backgroundColor: `${color}22`, color, borderColor: `${color}66` }} className="inline-flex items-center gap-1 rounded-full border px-3 py-1 text-xs font-bold">{tag}<button type="button" aria-label={`Quitar etiqueta ${tag}`} onClick={() => props.onTagsChange(props.tags.filter((item) => item !== tag))} className="opacity-75 hover:opacity-100">×</button></span>
        })}
      </div>}
      <div className="mt-3 flex flex-col gap-3 sm:flex-row sm:items-end">
        <label className="block text-xs font-bold uppercase tracking-wider text-slate-500 sm:w-56" htmlFor="existing-analysis-tag">
          Etiqueta existente
          <select id="existing-analysis-tag" aria-label="Agregar etiqueta existente" value="" onChange={(event) => { void addTag(event.target.value) }} className="mt-2 w-full border border-neutral-300 bg-white px-3 py-2 text-sm font-normal text-slate-700 outline-none focus:border-black focus:ring-2 focus:ring-neutral-200">
            <option value="">Seleccionar...</option>
            {props.availableTags.filter((tag) => !props.tags.some((selected) => selected.toLocaleLowerCase() === tag.name.toLocaleLowerCase())).map((tag) => <option key={tag.id} value={tag.name}>{tag.name}</option>)}
          </select>
        </label>
        <div className="flex flex-1 items-end gap-2">
          <label className="block min-w-0 flex-1 text-xs font-bold uppercase tracking-wider text-slate-500" htmlFor="analysis-tags">
            Nueva etiqueta
            <input id="analysis-tags" value={tagInput} onChange={(event) => setTagInput(event.target.value)} onKeyDown={(event) => { if (event.key === 'Enter') { event.preventDefault(); void addTag(tagInput) } }} placeholder="Escribe una etiqueta" className="mt-2 w-full border border-neutral-300 bg-white px-3 py-2 text-sm font-normal outline-none focus:border-black focus:ring-2 focus:ring-neutral-200" />
          </label>
          <label className="block text-xs font-bold uppercase tracking-wider text-slate-500" htmlFor="analysis-tag-color">
            Color
            <input id="analysis-tag-color" type="color" value={tagColor} onChange={(event) => setTagColor(event.target.value)} title="Color de la nueva etiqueta" className="mt-2 block h-10 w-12 cursor-pointer border border-neutral-300 bg-white p-1" />
          </label>
          <button type="button" aria-label="Agregar nueva etiqueta" title="Agregar nueva etiqueta" onClick={() => void addTag(tagInput)} className="mb-0 border border-teal-700 bg-teal-700 px-3 py-2 text-xl leading-5 text-white transition hover:bg-teal-800">+</button>
        </div>
      </div>
      <p className="mt-2 text-xs leading-5 text-neutral-500">Selecciona una existente o escribe una nueva y presiona Enter.</p>

      {(props.mode !== 'moments' || props.momentsSource === 'components') && <fieldset className="mt-8 border-t border-neutral-200 pt-6"><legend className="text-sm font-semibold text-neutral-800">{props.mode === 'moments' ? 'Componentes para calcular V' : 'Componentes'}</legend><div className="mt-3 flex gap-5">{(['u', 'v', 'w'] as const).map((component) => <label key={component} title={`Seleccionar la componente ${component.toUpperCase()}`} className="flex items-center gap-2 text-sm uppercase"><input type="checkbox" checked={props.components.includes(component)} onChange={() => props.onToggleComponent(component)} className="h-4 w-4 accent-black" />{component}</label>)}</div><p className="mt-3 text-xs leading-5 text-neutral-500">{props.mode === 'moments' ? 'Selecciona una o más componentes; su magnitud se usará para calcular V, V², V³ y V⁴.' : 'Con dos o tres componentes se calcula un único vector de velocidad.'}</p></fieldset>}

      <div className="mt-8 grid grid-cols-1 gap-4 border-t border-neutral-200 pt-6 sm:grid-cols-2"><label className="text-sm font-semibold text-neutral-800" title="El tipo de cálculo que ejecutará el worker">Modo<select value={props.mode} onChange={(event) => handleModeChange(event.target.value as Mode)} className="mt-2 w-full border border-neutral-300 bg-white px-3 py-2 font-normal"><option value="graphic">Gráfico</option><option value="histogram">Histograma</option><option value="recurrence">Recurrencia</option><option value="spectrum">Fourier / Van der Hoven</option><option value="moments">Momentos de velocidad</option></select></label></div>
      {props.mode === 'moments' && <label className="mt-6 block text-sm font-semibold text-neutral-800">Origen de los datos<select value={props.momentsSource} onChange={(event) => props.onMomentsSourceChange(event.target.value as MomentsSource)} className="mt-2 w-full border border-neutral-300 bg-white px-3 py-2 font-normal"><option value="components">Analizar datos sin procesar</option><option value="calculated">Importar magnitud V calculada</option></select></label>}

      {props.mode !== 'spectrum' && props.mode !== 'moments' && <fieldset className="mt-8 border-t border-neutral-200 pt-6"><legend className="text-sm font-semibold text-neutral-800">Ventanas en segundos</legend><div className="mt-3 flex flex-wrap gap-2">{WINDOWS.map((window) => <button title={`Calcular un índice por cada ventana de ${window} segundos`} type="button" key={window} onClick={() => props.onToggleWindow(window)} className={`border px-3 py-2 text-xs font-bold transition ${props.windows.includes(window) ? 'border-black bg-black text-white' : 'border-neutral-300 bg-white text-neutral-600 hover:border-black'}`}>{window}s</button>)}</div></fieldset>}

      {props.mode === 'histogram' && <label className="mt-7 block text-sm font-semibold text-slate-700" title="Define si el histograma muestra cantidades o proporciones">Frecuencia<select value={props.frequency} onChange={(event) => props.onFrequencyChange(event.target.value as 'frequency' | 'relative')} className="mt-2 w-full border border-stone-300 bg-white px-3 py-2 font-normal"><option value="frequency">Absoluta</option><option value="relative">Relativa</option></select></label>}
      {props.mode === 'recurrence' && <div className="mt-7 grid grid-cols-2 gap-2 sm:grid-cols-4"><label className="text-xs font-bold text-slate-600" title="Separación temporal entre comparaciones">Desfase<input type="number" min="1" value={props.lag} onChange={(event) => props.onLagChange(Number(event.target.value))} className="mt-1 w-full border border-stone-300 px-2 py-2 text-sm font-normal" /></label><label className="text-xs font-bold text-slate-600" title="Número de desplazamientos que se compararán">Repeticiones<input type="number" min="1" value={props.repetitions} onChange={(event) => props.onRepetitionsChange(Number(event.target.value))} className="mt-1 w-full border border-stone-300 px-2 py-2 text-sm font-normal" /></label><label className="text-xs font-bold text-slate-600" title="Agrupación temporal usada para suavizar los datos">Promedio<input type="number" min="1" value={props.averageSeconds} onChange={(event) => props.onAverageSecondsChange(Number(event.target.value))} className="mt-1 w-full border border-stone-300 px-2 py-2 text-sm font-normal" /></label><label className="text-xs font-bold text-slate-600" title="Cantidad de horas que se tomarán desde el inicio; usa 0 para procesar todas">Horas a calcular<input type="number" min="0" value={props.recurrenceHours} onChange={(event) => props.onRecurrenceHoursChange(Number(event.target.value))} className="mt-1 w-full border border-stone-300 px-2 py-2 text-sm font-normal" /></label></div>}

      <button disabled={props.busy} className="mt-8 min-h-12 w-full bg-black px-5 py-3 text-sm font-bold uppercase tracking-wider text-white transition hover:bg-neutral-800 focus:outline-none focus:ring-2 focus:ring-black focus:ring-offset-2 disabled:cursor-wait disabled:opacity-50" type="submit">{props.busy ? props.mode === 'moments' && props.momentsSource === 'calculated' ? 'Importando...' : 'Procesando...' : props.mode === 'moments' && props.momentsSource === 'calculated' ? 'Importar resultados' : props.running ? 'Subir otro análisis' : 'Subir análisis'}</button>
      {props.error && <p className="mt-4 border border-red-200 bg-red-50 px-3 py-3 text-sm leading-5 text-red-800">{props.error}</p>}
    </form>
  )
}
