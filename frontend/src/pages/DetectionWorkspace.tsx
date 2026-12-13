import { AlertCircle, ArrowDownToLine, CheckCircle2, FileArchive, LoaderCircle, Play, RefreshCw, UploadCloud } from 'lucide-react';
import { ChangeEvent, useEffect, useRef, useState } from 'react';
import { MapCanvas } from '../components/MapCanvas';
import { ApiHealth, artifactUrl, checkApiHealth, DetectionJob, DetectionMapPoint, getDetectionJob, getDetectionMapPoints, submitDetection } from '../lib/roadsApi';
import { StatusBadge } from '../components/StatusBadge';

type GpsMode = 'auto' | 'gpx' | 'route';
const sleep = (ms: number) => new Promise(resolve => window.setTimeout(resolve, ms));

export function DetectionWorkspace() {
  const [apiReady, setApiReady] = useState(false);
  const [apiMessage, setApiMessage] = useState('Checking FastAPI connection…');
  const [health, setHealth] = useState<ApiHealth | null>(null);
  const [video, setVideo] = useState<File | null>(null);
  const [gpx, setGpx] = useState<File | null>(null);
  const [gpsMode, setGpsMode] = useState<GpsMode>('auto');
  const [route, setRoute] = useState('');
  const [gpsOffset, setGpsOffset] = useState(0);
  const [confidence, setConfidence] = useState(0.15);
  const [minHits, setMinHits] = useState(5);
  const [frameStride, setFrameStride] = useState(1);
  const [busy, setBusy] = useState(false);
  const [job, setJob] = useState<DetectionJob | null>(null);
  const [error, setError] = useState('');
  const [mapError, setMapError] = useState('');
  const [detections, setDetections] = useState<DetectionMapPoint[] | null>(null);
  const [jobId, setJobId] = useState('');
  const stopRef = useRef(false);
  const videoInputRef = useRef<HTMLInputElement>(null);

  async function refreshApiHealth() {
    try {
      const result = await checkApiHealth();
      setHealth(result);
      setApiReady(result.status === 'ok' && result.model_file_present);
      setApiMessage(result.model_file_present ? 'API reachable · best.pt detected' : 'API reachable · model file missing');
    } catch (err) {
      setHealth(null);
      setApiReady(false);
      setApiMessage(err instanceof Error ? err.message : 'Cannot reach the ROADS API.');
    }
  }

  useEffect(() => {
    void refreshApiHealth();
    return () => { stopRef.current = true; };
  }, []);

  function onVideoChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0] ?? null;
    setVideo(file);
    setError('');
    setMapError('');
    setDetections(null);
    setJob(null);
    setJobId('');
  }

  async function runDetection() {
    if (!video) { setError('Choose a road video before starting detection.'); return; }
    if (gpsMode === 'gpx' && !gpx) { setError('Choose a GPX track for the selected GPS mode.'); return; }
    if (gpsMode === 'route' && !route.trim()) { setError('Enter route coordinates for the selected GPS mode.'); return; }
    setBusy(true); setError(''); setMapError(''); setDetections(null); setJob(null); setJobId(''); stopRef.current = false;
    try {
      const accepted = await submitDetection(video, { gpsMode, gpxFile: gpx ?? undefined, route, gpsOffset, confidence, minHits, frameStride });
      setJobId(accepted.job_id);
      let latest: DetectionJob | null = null;
      for (let attempt = 0; attempt < 360 && !stopRef.current; attempt += 1) {
        await sleep(2000);
        latest = await getDetectionJob(accepted.job_id);
        setJob(latest);
        if (latest.status === 'completed') break;
        if (latest.status === 'failed') throw new Error(latest.message || 'The detection job failed.');
      }
      if (latest?.status === 'completed' && !stopRef.current) {
        try {
          const points = await getDetectionMapPoints(accepted.job_id);
          if (!stopRef.current) setDetections(points);
        } catch (err) {
          if (!stopRef.current) {
            setMapError(err instanceof Error ? err.message : 'The detection map could not be loaded.');
          }
        }
      }
      if (!latest || latest.status !== 'completed') {
        if (!stopRef.current) setError('The job is taking longer than expected. Check its status and keep the API process running.');
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'An unexpected error occurred while running detection.');
    } finally {
      setBusy(false);
    }
  }

  function reset() {
    stopRef.current = true;
    setBusy(false); setVideo(null); setGpx(null); setJob(null); setJobId(''); setError(''); setMapError(''); setDetections(null);
    if (videoInputRef.current) videoInputRef.current.value = '';
  }

  const completed = job?.status === 'completed' && job.result;
  return <div className="detection-page">
    <div className="dashboard-heading"><div><span className="eyebrow">OPERATIONS / ANALYSIS</span><h1>Detection <em>workspace.</em></h1><p>Submit road footage to the original ROADS detection engine.</p></div><StatusBadge tone={apiReady ? 'good' : 'warning'}>{apiReady ? 'API + MODEL READY' : 'API NOT READY'}</StatusBadge></div>
    <div className="preview-warning"><AlertCircle size={18} /><div><b>Government access is not authenticated in this build.</b><p>This screen is wired to the local FastAPI adapter for development/testing. Do not expose it publicly or use it for restricted government data until server-side authentication and authorization are implemented.</p></div></div>
    <div className="api-connection-strip"><span className={`connection-indicator ${apiReady ? 'is-up' : ''}`} /><b>Backend connection</b><span>{apiMessage}</span><button onClick={() => void refreshApiHealth()}><RefreshCw size={14} /> Refresh</button></div>
    <div className="detection-grid">
      <section className="dashboard-panel detection-config"><div className="panel-head"><div><span className="eyebrow">01 / INPUT</span><h2>Source footage</h2></div><span className="panel-index">UPLOAD</span></div>
        <button type="button" className={`upload-dropzone ${video ? 'upload-dropzone--selected' : ''}`} onClick={() => videoInputRef.current?.click()} onDragOver={e => e.preventDefault()} onDrop={e => { e.preventDefault(); const f = e.dataTransfer.files?.[0]; if (f) setVideo(f); }}>
          {video ? <><CheckCircle2 size={28} /><b>{video.name}</b><small>{(video.size / 1024 / 1024).toFixed(1)} MB · Click to replace</small></> : <><UploadCloud size={29} /><b>Drop road footage here</b><small>or browse files · MP4, MOV, AVI, MKV, WEBM, M4V</small><span className="upload-cta">Choose video <ArrowDownToLine size={14} /></span></>}
        </button>
        <input ref={videoInputRef} className="visually-hidden" type="file" accept=".mp4,.mov,.avi,.mkv,.webm,.m4v,video/*" onChange={onVideoChange} />
        <div className="form-section"><div className="form-section-heading"><span className="eyebrow">02 / LOCATION</span><span className="optional-tag">GPS INPUT</span></div><label className="form-label">GPS source<select value={gpsMode} onChange={e => setGpsMode(e.target.value as GpsMode)}><option value="auto">Automatic (video metadata / overlay)</option><option value="gpx">Upload GPX track</option><option value="route">Provide route coordinates</option></select></label>
          {gpsMode === 'auto' && health?.tesseract_available === false && <p className="inline-note tesseract-note" role="status">Reading GPS coordinates printed on the video requires Tesseract installed on the API machine.</p>}
          {gpsMode === 'gpx' && <label className="file-input-label">GPX track<input type="file" accept=".gpx,application/gpx+xml" onChange={e => setGpx(e.target.files?.[0] ?? null)} />{gpx && <small>{gpx.name}</small>}</label>}
          {gpsMode === 'route' && <label className="form-label">Route coordinates<textarea value={route} onChange={e => setRoute(e.target.value)} placeholder="14.5995,120.9842; 14.6001,120.9850" rows={3} /><small>Enter semicolon-separated latitude,longitude pairs in travel order.</small></label>}
          <label className="form-label">GPS time offset <span className="field-value">{gpsOffset.toFixed(1)} sec</span><input type="range" min="-60" max="60" step="0.5" value={gpsOffset} onChange={e => setGpsOffset(Number(e.target.value))} /></label>
          <p className="inline-note">Automatic mode retains the original detector's embedded GPS and video-overlay OCR behavior.</p>
        </div>
        <div className="form-section"><div className="form-section-heading"><span className="eyebrow">03 / DETECTION</span><span className="optional-tag">ENGINE SETTINGS</span></div>
          <label className="form-label">Confidence threshold <span className="field-value">{confidence.toFixed(2)}</span><input type="range" min="0.05" max="0.90" step="0.01" value={confidence} onChange={e => setConfidence(Number(e.target.value))} /></label>
          <div className="two-field-row"><label className="form-label">Minimum track hits<input type="number" min="1" max="30" value={minHits} onChange={e => setMinHits(Math.max(1, Math.min(30, Number(e.target.value))))} /></label><label className="form-label">Frame stride<input type="number" min="1" max="5" value={frameStride} onChange={e => setFrameStride(Math.max(1, Math.min(5, Number(e.target.value))))} /></label></div>
          <p className="inline-note">Defaults mirror the original Streamlit interface: confidence 0.15, minimum hits 5, frame stride 1.</p>
        </div>
        {error && <div className="error-message" role="alert"><AlertCircle size={16} />{error}</div>}
        <div className="detection-actions"><button className="button button--orange button--full" disabled={!apiReady || busy || !video} onClick={runDetection}>{busy ? <><LoaderCircle className="spin" size={17} /> Processing footage…</> : <><Play size={16} /> Run detection</>}</button><button className="button button--outline" onClick={reset} disabled={busy}>Reset</button></div>
      </section>
      <section className="dashboard-panel detection-results"><div className="panel-head"><div><span className="eyebrow">04 / OUTPUT</span><h2>Analysis results</h2></div><span className="panel-index">RESULTS</span></div>
        {!job && !busy && <div className="results-placeholder"><div className="results-placeholder-graphic"><div className="placeholder-frame"><span /><span /><span /></div><div className="placeholder-target">+</div></div><h3>Ready when you are.</h3><p>Choose a video, configure location inputs, and run detection. The original engine will generate the annotated video and report files.</p><div className="result-format-row"><span>MP4</span><span>HTML</span><span>CSV</span><span>GEOJSON</span></div></div>}
        {busy && job?.status !== 'completed' && <div className="processing-state"><LoaderCircle className="spin" size={34} /><span className="eyebrow">DETECTION IN PROGRESS</span><h3>{job?.message || 'Preparing analysis…'}</h3><div className="progress-track"><div style={{ width: `${job?.progress ?? 0}%` }} /></div><div className="progress-meta"><span>{job?.status?.toUpperCase() ?? 'QUEUED'}</span><b>{job?.progress ?? 0}%</b></div><p>Keep the API server running while the original YOLO engine processes the video.</p></div>}
        {completed && <div className="completed-results">
          <StatusBadge tone="good">DETECTION COMPLETED</StatusBadge>
          <div className="result-metrics">
            <div><span>TOTAL DETECTIONS</span><b>{completed.total}</b></div>
            <div><span>GEO-TAGGED</span><b>{completed.geotagged}</b></div>
            <div><span>VIDEO DURATION</span><b>{Number(completed.duration).toFixed(1)}s</b></div>
          </div>
          <div className="gps-summary">
            <span><b>GPS source</b> {completed.gps.method}{completed.gps.approximate && <span className="approximate-label">APPROXIMATE</span>}</span>
            <p>{completed.gps.note}</p>
          </div>
          {(completed.geotagged === 0 || completed.gps.method === 'None') && <div className="location-warning" role="status">
            <AlertCircle size={17} />
            <p>No detections were geotagged, so they cannot be placed on a map. Provide a GPX file or route, or use the original (not re-compressed) GPS Map Camera video.</p>
          </div>}
          {completed.geotagged > 0 && mapError && <p className="inline-note" role="status">{mapError}</p>}
          {completed.geotagged > 0 && !mapError && detections === null && <p className="inline-note" role="status">Loading detection map…</p>}
          {completed.geotagged > 0 && detections && detections.length > 0 && <section className="detection-map-section">
            <h3>Geotagged detections</h3>
            <MapCanvas className="detection-map-canvas" detections={detections} />
          </section>}
          {completed.geotagged > 0 && detections?.length === 0 && <p className="inline-note" role="status">The GeoJSON artifact contained no detection points to map.</p>}
          {completed.video_playable !== false && completed.artifacts?.annotated_video && <video
            className="annotated-video"
            src={artifactUrl(jobId, 'annotated_video')}
            controls
            playsInline
            preload="metadata"
            aria-label="Annotated detection video"
          />}
          <div className="counts-block">
            <span className="eyebrow">OBJECT COUNTS</span>
            {Object.entries(completed.counts ?? {}).length
              ? Object.entries(completed.counts).map(([key, value]) => <div className="count-row" key={key}><span>{key}</span><b>{value}</b></div>)
              : <p>No object count breakdown was returned.</p>}
          </div>
          <div className="artifact-list">
            <span className="eyebrow">GENERATED FILES</span>
            {([['annotated_video', 'Annotated video', 'MP4'], ['report', 'Interactive map report', 'HTML'], ['csv', 'Detection records', 'CSV'], ['geojson', 'Geospatial data', 'GEOJSON']] as const).map(([key, label, ext]) => <a
              key={key}
              href={artifactUrl(jobId, key)}
              {...(key === 'report' ? { target: '_blank', rel: 'noreferrer' } : { download: true })}
            >
              <span className="artifact-icon"><FileArchive size={16} /></span>
              <span><b>{label}</b><small>{ext}</small></span>
              <ArrowDownToLine size={16} />
            </a>)}
          </div>
        </div>}
        {job?.status === 'failed' && <div className="error-message"><AlertCircle size={16} />{job.message || 'Detection failed.'}</div>}
        {!completed && jobId && <div className="job-id-line">JOB ID <code>{jobId}</code></div>}
      </section>
    </div>
  </div>;
}
