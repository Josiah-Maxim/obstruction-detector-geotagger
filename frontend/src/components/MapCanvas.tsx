import { MapContainer, TileLayer } from 'react-leaflet';

/** Base map only. Public obstruction overlays will appear once a verified public-report API exists. */
export function MapCanvas({ className = '' }: { className?: string }) {
  return (
    <div className={`map-canvas ${className}`}>
      <MapContainer center={[12.8797, 121.774]} zoom={5} scrollWheelZoom className="leaflet-map">
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
      </MapContainer>
      <div className="map-corner-label"><span className="live-dot" /> BASE MAP ACTIVE <span>·</span> REPORT OVERLAY NOT CONNECTED</div>
    </div>
  );
}
