import { Filter, Info, MapPin, Search, SlidersHorizontal } from 'lucide-react';
import { useState } from 'react';
import { MapCanvas } from '../components/MapCanvas';
import { StatusBadge } from '../components/StatusBadge';

export function PublicMap() {
  const [query, setQuery] = useState('');
  const [category, setCategory] = useState('All categories');
  const [showFilters, setShowFilters] = useState(false);
  return (
    <main id="main-content" className="public-map-page page-wrap">
      <div className="section-kicker"><span>PUBLIC INFORMATION / MAP 01</span><span>GEOGRAPHIC VIEW</span></div>
      <div className="page-title-row"><div><span className="eyebrow">EXPLORE THE ROAD NETWORK</span><h1>Public <em>map.</em></h1><p>Search and explore the geographic context of public roadside information.</p></div><StatusBadge tone="warning">PUBLIC REPORTS NOT CONNECTED</StatusBadge></div>
      <div className="map-toolbar"><label className="search-field"><Search size={17} /><input value={query} onChange={e => setQuery(e.target.value)} placeholder="Search a road, barangay, city, or report" aria-label="Search public reports" /></label><button className={`button button--outline ${showFilters ? 'is-active' : ''}`} onClick={() => setShowFilters(v => !v)}><SlidersHorizontal size={15} /> Filters</button></div>
      {showFilters && <div className="filter-panel"><label>Category<select value={category} onChange={e => setCategory(e.target.value)}><option>All categories</option><option>Roadside obstruction</option><option>Temporary obstruction</option><option>Unclassified</option></select></label><span className="filter-note"><Filter size={14} /> Filters will apply to verified public records once the public reporting API is connected.</span></div>}
      <div className="public-map-layout"><div className="public-map-card"><MapCanvas className="map-canvas--large" /><div className="map-scale mono">N ↑ &nbsp; / &nbsp; BASE MAP</div></div><aside className="map-results-panel"><div className="results-panel-head"><div><span className="eyebrow">PUBLIC RECORDS</span><h2>Search results</h2></div><span className="result-count">—</span></div><div className="results-empty"><div className="empty-icon"><MapPin size={23} /></div><h3>No public records yet</h3><p>{query ? `No connected public records can currently be searched for “${query}”.` : 'Verified obstruction reports will appear here after a government review and publication workflow is connected.'}</p><button className="reset-search" onClick={() => { setQuery(''); setCategory('All categories'); }}>Clear search & filters</button></div><div className="privacy-note"><Info size={15} /><p>Only reviewed and approved information should be published here. Raw footage and internal government records are not part of the public map.</p></div></aside></div>
      <div className="map-disclaimer"><span className="tiny-square tiny-square--orange" /> This is a live base map, but ROADS obstruction overlays and public records are not connected yet. No sample detections are being presented as real reports.</div>
    </main>
  );
}
