import type { WorkerItem } from '../types'

type WorkersViewProps = { workers: WorkerItem[] }

function formatDateTime(value: string) {
  return new Intl.DateTimeFormat('es-MX', { dateStyle: 'medium', timeStyle: 'medium' }).format(new Date(value))
}

export function WorkersView({ workers }: WorkersViewProps) {
  return <section className="lg:col-span-2 border border-slate-200 bg-white p-6 shadow-xl shadow-slate-900/5 sm:p-7"><div className="flex items-center justify-between gap-4"><h2 className="font-serif text-2xl font-normal text-slate-950">Análisis en progreso</h2><span className="text-xs font-bold uppercase tracking-wider text-teal-700">actualización automática</span></div><div className="mt-6 space-y-4">{workers.map((worker) => <div key={worker.id} className="border border-slate-200 bg-slate-50 p-4"><div className="flex justify-between gap-3 text-sm font-bold"><span>{worker.filename}</span><span className="text-teal-800">{worker.progress}%</span></div><div className="mt-3 h-2 bg-slate-200"><div className="h-full bg-teal-700" style={{ width: `${worker.progress}%` }} /></div><p className="mt-2 text-xs uppercase tracking-wider text-slate-500">{worker.status} · iniciado {formatDateTime(worker.created_at)}</p><dl className="mt-3 grid gap-2 text-xs text-slate-600 sm:grid-cols-4"><div><dt className="font-bold uppercase tracking-wider">Modo</dt><dd>{worker.parameters.mode}</dd></div><div><dt className="font-bold uppercase tracking-wider">Componentes</dt><dd className="uppercase">{worker.parameters.components.join(', ')}</dd></div><div><dt className="font-bold uppercase tracking-wider">Ventanas</dt><dd>{worker.parameters.windows.map((window) => `${window}s`).join(', ')}</dd></div><div><dt className="font-bold uppercase tracking-wider">Inicio</dt><dd>{formatDateTime(worker.parameters.start_datetime)}</dd></div></dl></div>)}{workers.length === 0 && <p className="text-sm text-slate-500">No hay análisis en progreso.</p>}</div></section>
}
