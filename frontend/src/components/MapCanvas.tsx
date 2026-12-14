import { latLngBounds } from 'leaflet';
import { useEffect } from 'react';
import { CircleMarker, MapContainer, Popup, TileLayer, useMap } from 'react-leaflet';
import type { DetectionMapPoint } from '../lib/roadsApi';

const markerColors = ['#d9633b', '#267d87', '#748d2d', '#7651a1', '#bd8b25', '#3868a8'];

function colorForClass(className: string) {
  let hash = 0;
  for (const character of className) hash = (hash * 31 + character.charCodeAt(0)) | 0;
  return markerColors[Math.abs(hash) % markerColors.length];
}

function FitDetections({ detections }: { detections: DetectionMapPoint[] }) {
  const map = useMap();
  useEffect(() => {
    if (!detections.length) return;
    const positions = detections.map(({ latitude, longitude }) => [latitude, longitude] as [number, number]);
    const bounds = latLngBounds(positions);
    if (positions.length === 1 || bounds.getSouthWest().equals(bounds.getNorthEast())) {
      map.setView(positions[0], 16);
    } else {
      map.fitBounds(bounds, { padding: [28, 28], maxZoom: 16 });
    }
  }, [detections, map]);
  return null;
}

function formatVideoTime(seconds: number) {
  const minutes = Math.floor(seconds / 60);
  return `${minutes}:${(seconds % 60).toFixed(1).padStart(4, '0')}`;
}

/** Detection points are supplied only in the private job results workspace. */
export function MapCanvas({
  className = '',
  detections,
}: {
  className?: string;
  detections?: DetectionMapPoint[];
}) {
  const classCounts = detections?.reduce<Record<string, number>>((counts, detection) => {
    counts[detection.className] = (counts[detection.className] ?? 0) + 1;
    return counts;
  }, {});

  return (
    <div className={`map-canvas ${className}`}>
      <MapContainer center={[12.8797, 121.774]} zoom={5} scrollWheelZoom className="leaflet-map">
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        {detections && <>
          <FitDetections detections={detections} />
          {detections.map((detection, index) => {
            const color = colorForClass(detection.className);
            return <CircleMarker
              key={`${detection.frame ?? detection.timeSeconds}-${detection.className}-${index}`}
              center={[detection.latitude, detection.longitude]}
              radius={7}
              pathOptions={{ color, fillColor: color, fillOpacity: 0.85, weight: 2 }}
            >
              <Popup>
                <b>{detection.className}</b><br />
                Confidence: {detection.confidence.toFixed(2)}<br />
                Location: {detection.latitude.toFixed(5)}, {detection.longitude.toFixed(5)}
                {detection.timeSeconds !== undefined && <>
                  <br />Video time: {formatVideoTime(detection.timeSeconds)}
                </>}
              </Popup>
            </CircleMarker>;
          })}
        </>}
      </MapContainer>
      <div className="map-corner-label"><span className="live-dot" />{detections ? ' JOB DETECTIONS' : ' BASE MAP ACTIVE · REPORT OVERLAY NOT CONNECTED'}</div>
      {detections && classCounts && Object.keys(classCounts).length > 0 && <div className="detection-map-legend" role="group" aria-label="Mapped detections by class">
        <b>Mapped detections</b>
        <ul>{Object.entries(classCounts).sort(([a], [b]) => a.localeCompare(b)).map(([className, count]) => <li key={className}>
          <span style={{ backgroundColor: colorForClass(className) }} aria-hidden="true" />
          {className}<b>{count}</b>
        </li>)}</ul>
      </div>}
    </div>
  );
}
