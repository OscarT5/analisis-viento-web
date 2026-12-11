import { useEffect, useState, type RefObject } from 'react'
import Plotly from 'plotly.js-dist-min'

import type { AnalysisResult } from '../types'

type AnalysisChartProps = {
  result: AnalysisResult
  chartRef: RefObject<HTMLDivElement | null>
  frequency: 'frequency' | 'relative'
  visibleHours: number
  recurrenceStepSeconds: number
}

function formatElapsedTime(seconds: number) {
  const hours = Math.floor(seconds / 3600)
  const minutes = Math.floor((seconds % 3600) / 60)
  return `${hours}:${String(minutes).padStart(2, '0')}`
}

function formatPointDate(value: Date) {
  return new Intl.DateTimeFormat('es-MX', {
    dateStyle: 'medium',
    timeStyle: 'medium',
  }).format(value)
}

function pointDate(result: AnalysisResult, pointIndex: number, stepSeconds: number) {
  return new Date(new Date(result.data_start).getTime() + pointIndex * stepSeconds * 1000)
}

export function AnalysisChart({ result, chartRef, frequency, visibleHours, recurrenceStepSeconds }: AnalysisChartProps) {
  const [recurrenceWindowStart, setRecurrenceWindowStart] = useState(0)
  const recurrencePointCount = result.recurrence?.reduce((maximum, series) => Math.max(maximum, series.x.length), 0) ?? 0
  const recurrenceWindowSize = Math.min(10, recurrencePointCount)
  const recurrenceMaxStart = Math.max(0, recurrencePointCount - recurrenceWindowSize)
  const effectiveWindowStart = Math.min(recurrenceWindowStart, recurrenceMaxStart)

  useEffect(() => {
    const element = chartRef.current
    if (!element) return

    let traces: object[] = []
    let layout: Record<string, unknown> = {
      autosize: true,
      paper_bgcolor: '#ffffff',
      plot_bgcolor: '#ffffff',
      font: { family: 'Arial, sans-serif', color: '#17212b' },
      margin: { t: 88, r: 24, b: 64, l: 64 },
      legend: { orientation: 'h', x: 0, y: 1.12, xanchor: 'left', yanchor: 'bottom' },
      showlegend: true,
      xaxis: { title: 'Días desde el inicio', gridcolor: '#e5ded2' },
      yaxis: { title: 'Índice de turbulencia', gridcolor: '#e5ded2' },
    }

    if (result.mode === 'moments' && result.moments) {
      const days = result.moments.days
      const metrics = [
        { key: 'sum_v', name: 'Σ V' },
        { key: 'sum_v2', name: 'Σ V²' },
        { key: 'sum_v3', name: 'Σ V³' },
        { key: 'sum_v4', name: 'Σ V⁴' },
      ] as const
      traces = metrics.map(({ key, name }, index) => ({
        x: days.map((day) => day.date),
        y: days.map((day) => day[key]),
        mode: 'lines+markers',
        type: 'scatter',
        name,
        xaxis: index === 0 ? 'x' : `x${index + 1}`,
        yaxis: index === 0 ? 'y' : `y${index + 1}`,
        connectgaps: false,
      }))
      const momentAxes = metrics.reduce<Record<string, object>>((axes, metric, index) => {
        const suffix = index === 0 ? '' : String(index + 1)
        axes[`xaxis${suffix}`] = { title: index === metrics.length - 1 ? 'Día' : '', type: 'date', showticklabels: index === metrics.length - 1, gridcolor: '#e5ded2' }
        axes[`yaxis${suffix}`] = { title: metric.name, gridcolor: '#e5ded2' }
        return axes
      }, {})
      layout = {
        ...layout,
        grid: { rows: metrics.length, columns: 1, pattern: 'independent', roworder: 'top to bottom' },
        showlegend: false,
        ...momentAxes,
        ...(days.every((day) => day.sample_count === 0)
          ? { annotations: [{ text: 'Sin datos', x: 0.5, y: 0.5, xref: 'paper', yref: 'paper', showarrow: false, font: { size: 18, color: '#64748b' } }] }
          : {}),
      }
    } else if (result.mode === 'histogram' && result.histogram) {
      traces = result.histogram.series.map((series) => ({
        x: series.x,
        y: series.y,
        type: 'bar',
        name: series.name,
      }))
      layout = {
        ...layout,
        barmode: 'group',
        xaxis: { title: 'Rango del índice', gridcolor: '#e5ded2' },
        yaxis: {
          title: frequency === 'relative' ? 'Frecuencia relativa' : 'Frecuencia',
          gridcolor: '#e5ded2',
        },
      }
    } else if (result.mode === 'spectrum' && result.spectrum) {
      traces = [
        ...result.spectrum.spectrum.map((series) => ({
          x: series.x.map((period) => 1 / period),
          y: series.y,
          mode: 'lines',
          type: 'scatter',
          name: series.name,
          xaxis: 'x',
          yaxis: 'y',
          hovertemplate: 'Frecuencia: %{x:.6g} Hz<br>Potencia: %{y:.6g}<extra>%{fullData.name}</extra>',
        })),
        ...result.spectrum.decomposition.map((series) => ({
          x: series.x,
          y: series.y,
          mode: 'lines',
          type: 'scatter',
          name: series.name,
          xaxis: 'x2',
          yaxis: 'y2',
        })),
      ]
      layout = {
        ...layout,
        grid: { rows: 2, columns: 1, pattern: 'independent', roworder: 'top to bottom' },
        xaxis: { title: 'Frecuencia (Hz)', type: 'log', gridcolor: '#e5ded2' },
        yaxis: { title: 'Densidad espectral de potencia', type: 'log', gridcolor: '#e5ded2' },
        xaxis2: { title: 'Tiempo desde el inicio (s)', gridcolor: '#e5ded2' },
        yaxis2: { title: 'Componente', gridcolor: '#e5ded2' },
        margin: { t: 112, r: 24, b: 72, l: 78 },
      }
    } else if (result.mode === 'recurrence' && result.recurrence) {
      traces = result.recurrence.map((series) => ({
        x: series.x.slice(effectiveWindowStart, effectiveWindowStart + recurrenceWindowSize),
        y: series.y.slice(effectiveWindowStart, effectiveWindowStart + recurrenceWindowSize),
        customdata: series.x
          .slice(effectiveWindowStart, effectiveWindowStart + recurrenceWindowSize)
          .map((originalValue, index) => {
            const pointIndex = effectiveWindowStart + index
            const elapsedSeconds = (effectiveWindowStart + index) * recurrenceStepSeconds
            const timestamp = pointDate(result, pointIndex, recurrenceStepSeconds)
            return [formatPointDate(timestamp), elapsedSeconds, originalValue, series.y[pointIndex]]
          }),
        mode: 'lines+markers',
        type: 'scatter',
        name: series.name,
        hovertemplate: 'Fecha: %{customdata[0]}<br>Tiempo: %{customdata[1]} s<br>Dato original: %{customdata[2]}<br>Dato desplazado: %{customdata[3]}<extra>%{fullData.name}</extra>',
      }))
      let minimum = Number.POSITIVE_INFINITY
      let maximum = Number.NEGATIVE_INFINITY
      for (const series of result.recurrence) {
        for (const value of [
          ...series.x.slice(effectiveWindowStart, effectiveWindowStart + recurrenceWindowSize),
          ...series.y.slice(effectiveWindowStart, effectiveWindowStart + recurrenceWindowSize),
        ]) {
          minimum = Math.min(minimum, value)
          maximum = Math.max(maximum, value)
        }
      }
      if (Number.isFinite(minimum) && Number.isFinite(maximum)) {
        traces.unshift({
          x: [minimum, maximum],
          y: [minimum, maximum],
          mode: 'lines',
          type: 'scatter',
          name: 'Referencia: Y = X',
          line: { dash: 'dash' },
        })
      }
      layout = {
        ...layout,
        margin: { t: 88, r: 24, b: 88, l: 124 },
        xaxis: { title: 'Dato original (X)', gridcolor: '#e5ded2', titlefont: { size: 14 } },
        yaxis: { title: 'Dato desplazado (Y)', gridcolor: '#e5ded2', titlefont: { size: 14 } },
        annotations: [
          {
            x: 0.5,
            y: -0.2,
            xref: 'paper',
            yref: 'paper',
            text: '<b>Dato original (X)</b>',
            showarrow: false,
            font: { size: 13, color: '#17212b' },
          },
          {
            x: -0.08,
            y: 0.5,
            xref: 'paper',
            yref: 'paper',
            text: '<b>Dato desplazado (Y)</b>',
            textangle: -90,
            showarrow: false,
            font: { size: 13, color: '#17212b' },
          },
        ],
      }
    } else {
      traces = result.windows.map((series) => ({
        x: series.points.map((point) => point.timestamp),
        y: series.points.map((point) => point.value),
        mode: 'lines',
        type: 'scatter',
        name: series.name ?? `${series.window}s`,
        showlegend: true,
      }))
      const start = new Date(result.data_start)
      const end = new Date(start.getTime() + visibleHours * 60 * 60 * 1000)
      layout = {
        ...layout,
        xaxis: {
          title: 'Fecha y hora',
          type: 'date',
          autorange: false,
          gridcolor: '#e5ded2',
          rangeslider: { visible: true, thickness: 0.08 },
          rangeselector: {
            buttons: [
              { count: 1, label: '1 h', step: 'hour', stepmode: 'backward' },
              { count: 6, label: '6 h', step: 'hour', stepmode: 'backward' },
              { count: 12, label: '12 h', step: 'hour', stepmode: 'backward' },
              { count: 1, label: '1 d', step: 'day', stepmode: 'backward' },
              { step: 'all', label: 'Todo' },
            ],
          },
          ...(visibleHours > 0 ? { range: [start.toISOString(), end.toISOString()] } : {}),
        },
      }
    }

    void Plotly.react(
      element,
      traces,
      { ...layout, uirevision: `visible-${visibleHours}`, title: `${result.mode === 'graphic' ? 'Índice de turbulencia' : result.mode === 'histogram' ? 'Histograma' : result.mode === 'recurrence' ? 'Diagrama de recurrencia' : result.mode === 'moments' ? 'Momentos de velocidad' : 'Transformada de Fourier y espectro de Van der Hoven'} · ${result.title}` },
      { responsive: true, displaylogo: false },
    )
  }, [chartRef, effectiveWindowStart, frequency, recurrenceStepSeconds, recurrenceWindowSize, result, visibleHours])

  return <>
    {result.mode === 'spectrum' && <div className="mt-6 grid gap-3 border border-teal-200 bg-teal-50 p-4 text-sm text-teal-950 sm:grid-cols-2">
      <div>
        <p className="font-semibold">Espectro de Fourier</p>
        <p className="mt-1 leading-5"><strong>Eje horizontal:</strong> frecuencia de la oscilación en Hertz (Hz).</p>
        <p className="leading-5"><strong>Eje vertical:</strong> densidad espectral de potencia; indica cuánta energía tiene cada período.</p>
      </div>
      <div>
        <p className="font-semibold">Descomposición temporal</p>
        <p className="mt-1 leading-5"><strong>Eje horizontal:</strong> tiempo transcurrido desde el inicio de la medición.</p>
        <p className="leading-5"><strong>Eje vertical:</strong> valor de la señal reconstruida para cada escala temporal.</p>
      </div>
    </div>}
    <div ref={chartRef} className={`mt-6 ${result.mode === 'moments' ? 'h-180' : 'h-130'} w-full`} />
    {result.mode === 'recurrence' && recurrencePointCount > recurrenceWindowSize && <div className="mt-4 border-t border-stone-200 pt-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <label className="block min-w-52 flex-1 text-xs font-bold uppercase tracking-wider text-slate-600" htmlFor="recurrence-window-slider">
          Posición temporal
          <input
            id="recurrence-window-slider"
            type="range"
            min="0"
            max={recurrenceMaxStart}
            step="1"
            value={effectiveWindowStart}
            onChange={(event) => setRecurrenceWindowStart(Number(event.target.value))}
            className="mt-3 w-full accent-teal-700"
            aria-label="Mover posición temporal del diagrama de recurrencia"
          />
        </label>
        <label className="text-xs font-bold uppercase tracking-wider text-slate-600" htmlFor="recurrence-window-spinner">
          Segundo inicial
          <input
            id="recurrence-window-spinner"
            type="number"
            min="0"
            max={recurrenceMaxStart * recurrenceStepSeconds}
            step={recurrenceStepSeconds}
            value={effectiveWindowStart * recurrenceStepSeconds}
            onChange={(event) => {
              const seconds = Number(event.target.value)
              if (Number.isFinite(seconds)) {
                const point = Math.round(seconds / recurrenceStepSeconds)
                setRecurrenceWindowStart(Math.max(0, Math.min(recurrenceMaxStart, point)))
              }
            }}
            className="mt-2 w-32 border border-stone-300 bg-white px-2 py-2 text-sm font-normal"
            aria-label="Segundo inicial de la ventana"
          />
        </label>
      </div>
      <div className="mt-1 flex justify-between text-xs text-slate-500">
        <span>Inicio: {formatPointDate(pointDate(result, effectiveWindowStart, recurrenceStepSeconds))} ({formatElapsedTime(effectiveWindowStart * recurrenceStepSeconds)})</span>
        <span>Fin: {formatPointDate(pointDate(result, effectiveWindowStart + recurrenceWindowSize - 1, recurrenceStepSeconds))} ({formatElapsedTime((effectiveWindowStart + recurrenceWindowSize - 1) * recurrenceStepSeconds)})</span>
      </div>
    </div>}
  </>
}
