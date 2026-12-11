import type { ExportJob } from '../types'

type ExportsViewProps = {
  jobs: ExportJob[]
  error: string
}

function formatDateTime(value: string) {
  return new Intl.DateTimeFormat('es-MX', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(value))
}

function statusLabel(status: ExportJob['status']) {
  return status === 'pending'
    ? 'En cola'
    : status === 'running'
      ? 'Generando'
      : status === 'completed'
        ? 'Lista para descargar'
        : 'Error'
}

export function ExportsView({ jobs, error }: ExportsViewProps) {
  return (
    <section className="col-span-full border border-slate-200 bg-white p-6 shadow-xl shadow-slate-900/5 sm:p-8">
      <div className="border-b border-slate-200 pb-5">
        <p className="text-xs font-bold uppercase tracking-[0.18em] text-teal-700">Archivos generados</p>
        <h2 className="mt-2 font-serif text-3xl font-normal text-slate-950">Exportaciones</h2>
        <p className="mt-3 text-sm leading-6 text-slate-600">Las exportaciones grandes se preparan en segundo plano. Esta lista se actualiza automáticamente y aquí podrás descargarlas cuando estén listas.</p>
      </div>
      {error && <p role="alert" className="mt-5 border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">{error}</p>}
      {jobs.length === 0
        ? <p className="mt-6 border border-teal-200 bg-teal-50 p-4 text-sm text-teal-950">Todavía no hay exportaciones. Al generar una exportación desde Resultados guardados, su estado aparecerá aquí.</p>
        : <ul className="mt-6 space-y-3">{jobs.map((job) => (
          <li key={job.id} className="flex flex-wrap items-center justify-between gap-4 border border-slate-200 bg-slate-50 p-4">
            <div className="min-w-0">
              <p className="break-all text-sm font-bold text-slate-800">{job.filename}</p>
              <p className="mt-1 text-xs text-slate-500">{formatDateTime(job.created_at)}</p>
              {job.status === 'failed' && job.error && <p className="mt-2 text-xs text-red-700">{job.error}</p>}
            </div>
            <div className="flex items-center gap-3">
              <span className={`text-xs font-bold ${job.status === 'failed' ? 'text-red-700' : job.status === 'completed' ? 'text-teal-800' : 'text-slate-500'}`}>{statusLabel(job.status)}</span>
              {job.status === 'completed' && job.download_url && <a href={job.download_url} className="bg-teal-700 px-4 py-2 text-xs font-bold uppercase tracking-wider text-white hover:bg-teal-800">Descargar</a>}
            </div>
          </li>
        ))}</ul>}
    </section>
  )
}
