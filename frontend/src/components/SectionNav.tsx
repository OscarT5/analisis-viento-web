type Section = 'new' | 'history' | 'exports' | 'workers'

type SectionNavProps = {
  active: Section
  onChange: (section: Section) => void
}

export function SectionNav({ active, onChange }: SectionNavProps) {
  return (
    <nav className="mt-8 flex flex-wrap gap-2" aria-label="Secciones">
      {([
        ['new', 'Nuevo análisis'],
        ['history', 'Resultados guardados'],
        ['exports', 'Exportaciones'],
        ['workers', 'Análisis en progreso'],
      ] as const).map(([key, label]) => (
        <button
          key={key}
          type="button"
          onClick={() => onChange(key)}
          className={`border px-4 py-2 text-xs font-bold uppercase tracking-wider transition ${
            active === key
              ? 'border-slate-900 bg-slate-900 text-white shadow-sm'
              : 'border-slate-200 bg-white text-slate-600 hover:border-teal-700 hover:text-teal-800'
          }`}
        >
          {label}
        </button>
      ))}
    </nav>
  )
}
