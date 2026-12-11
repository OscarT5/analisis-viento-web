export type Mode = 'graphic' | 'histogram' | 'recurrence' | 'spectrum' | 'moments'
export type MomentsSource = 'components' | 'calculated'
export type Status = 'idle' | 'pending' | 'running' | 'completed' | 'failed'
export type Tag = { id: number; name: string; color: string }
export type ExportJob = {
  id: string
  status: 'pending' | 'running' | 'completed' | 'failed'
  filename: string
  created_at: string
  error?: string | null
  download_url?: string | null
}

export type AnalysisResult = {
  title: string
  mode: Mode
  components: string[]
  sample_count: number
  data_start: string
  data_end: string
  windows: Array<{ window: number; name?: string; points: Array<{ timestamp: string; value: number }> }>
  histogram?: { series: Array<{ name: string; x: number[]; y: number[] }> }
  recurrence?: Array<{ name: string; x: number[]; y: number[] }>
  spectrum?: {
    spectrum: Array<{ name: string; x: number[]; y: number[] }>
    decomposition: Array<{ name: string; x: number[]; y: number[] }>
  }
  moments?: {
    days: Array<{
      date: string
      sample_count: number
      sum_v: number | null
      sum_v2: number | null
      sum_v3: number | null
      sum_v4: number | null
    }>
  }
}

export type AnalysisParameters = {
  mode: Mode
  components: string[]
  windows: number[]
  start_datetime: string
  frequency: 'frequency' | 'relative'
  recurrence_lag: number
  recurrence_repetitions: number
  average_seconds: number
  recurrence_hours?: number
  tags: string[]
  moments_source?: MomentsSource
  max_days?: number
}

export type AnalysisResponse = {
  id: string
  filename: string
  mode: Mode
  components: string[]
  data_start: string
  data_end?: string | null
  sample_count?: number | null
  status: Status
  progress: number
  parameters?: AnalysisParameters
  error?: string | null
  result?: AnalysisResult
  tags: Tag[]
}

export type HistoryItem = {
  id: string
  filename: string
  mode: Mode
  components: string[]
  status: Status
  progress: number
  data_start: string
  data_end?: string | null
  sample_count?: number | null
  created_at: string
  tags: Tag[]
}

export type WorkerItem = {
  id: string
  filename: string
  status: Status
  progress: number
  parameters: AnalysisParameters
  created_at: string
}
