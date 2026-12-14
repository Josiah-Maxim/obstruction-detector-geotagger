/** Client for the ROADS FastAPI adapter already in the repository. */
const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? 'http://127.0.0.1:8000').replace(/\/$/, '');

export type GpsMode = 'auto' | 'gpx' | 'route';
export type GpsSummary = {
  method: string;
  note: string;
  approximate: boolean;
};

export type DetectionMapPoint = {
  latitude: number;
  longitude: number;
  className: string;
  confidence: number;
  timeSeconds?: number;
  trackId?: number;
  frame?: number;
};

type DetectionGeoJson = {
  type: 'FeatureCollection';
  features: Array<{
    type: 'Feature';
    geometry: { type: 'Point'; coordinates: [number, number] };
    properties: {
      class: string;
      confidence: number;
      time_s: number | '';
      track_id?: number;
      frame?: number;
    };
  }>;
};

export type ApiHealth = {
  status: string;
  project: string;
  original_engine: string;
  model_file_present: boolean;
  model_file: string;
  tesseract_available: boolean;
  exiftool_available: boolean;
};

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
    media_type?: 'video' | 'image';
    counts: Record<string, number>;
    gps: GpsSummary;
    video_playable?: boolean;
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

export function checkApiHealth() {
  return apiFetch<ApiHealth>('/api/health');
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

export async function getDetectionMapPoints(jobId: string): Promise<DetectionMapPoint[]> {
  const collection = await apiFetch<DetectionGeoJson>(
    `/api/detection-jobs/${jobId}/artifacts/geojson`,
  );
  if (collection.type !== 'FeatureCollection' || !Array.isArray(collection.features)) {
    throw new Error('The GeoJSON artifact has an invalid feature collection.');
  }
  return collection.features.map(feature => {
    const [longitude, latitude] = feature.geometry.coordinates;
    const { class: className, confidence, time_s: rawTimeSeconds, track_id: trackId, frame } = feature.properties;
    const timeSeconds = typeof rawTimeSeconds === 'number' ? rawTimeSeconds : undefined;
    if (
      feature.geometry.type !== 'Point'
      || !Number.isFinite(latitude)
      || !Number.isFinite(longitude)
      || typeof className !== 'string'
      || !Number.isFinite(confidence)
      || (timeSeconds !== undefined && !Number.isFinite(timeSeconds))
    ) {
      throw new Error('The GeoJSON artifact contains an invalid detection point.');
    }
    return { latitude, longitude, className, confidence, timeSeconds, trackId, frame };
  });
}

export function artifactUrl(jobId: string, artifact: 'annotated_video' | 'annotated_image' | 'report' | 'csv' | 'geojson') {
  return `${API_BASE}/api/detection-jobs/${jobId}/artifacts/${artifact}`;
}

export function getApiBase() {
  return API_BASE;
}
