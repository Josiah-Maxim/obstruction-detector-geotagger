/** Client for the ROADS FastAPI adapter already in the repository. */
const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? 'http://127.0.0.1:8000').replace(/\/$/, '');

export type GpsMode = 'auto' | 'gpx' | 'route';
export type DetectionSettings = {
  gpsMode: GpsMode;
  route?: string;
  gpxFile?: File;
  gpsOffset?: number;
  confidence?: number;
  minHits?: number;
  frameStride?: number;
};

export type DetectionJob = {
  id: string;
  status: 'queued' | 'running' | 'completed' | 'failed';
  progress: number;
  message: string;
  result?: {
    total: number;
    geotagged: number;
    duration: number;
    counts: Record<string, number>;
    gps: unknown;
    settings: { confidence: number; min_hits: number; frame_stride: number };
    artifacts: Record<string, string>;
  } | null;
  error_type?: string;
};

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, init);
  } catch {
    throw new Error(`Cannot reach the ROADS API at ${API_BASE}. Start the FastAPI server and check VITE_API_BASE_URL.`);
  }
  if (!response.ok) {
    const detail = await response.text();
    throw new Error(detail || `API request failed (${response.status})`);
  }
  return response.json() as Promise<T>;
}

export async function checkApiHealth() {
  return apiFetch<{ status: string; project: string; original_engine: string; model_file_present: boolean; model_file: string }>('/api/health');
}

export async function submitDetection(video: File, settings: DetectionSettings) {
  const body = new FormData();
  body.append('video', video);
  body.append('gps_mode', settings.gpsMode);
  body.append('confidence', String(settings.confidence ?? 0.15));
  body.append('min_hits', String(settings.minHits ?? 5));
  body.append('frame_stride', String(settings.frameStride ?? 1));
  body.append('gps_offset', String(settings.gpsOffset ?? 0));
  if (settings.route) body.append('route', settings.route);
  if (settings.gpxFile) body.append('gpx_file', settings.gpxFile);
  return apiFetch<{ job_id: string; status: string; status_url: string }>('/api/detection-jobs', { method: 'POST', body });
}

export function getDetectionJob(jobId: string) {
  return apiFetch<DetectionJob>(`/api/detection-jobs/${jobId}`);
}

export function artifactUrl(jobId: string, artifact: 'annotated_video' | 'report' | 'csv' | 'geojson') {
  return `${API_BASE}/api/detection-jobs/${jobId}/artifacts/${artifact}`;
}

export function getApiBase() {
  return API_BASE;
}
