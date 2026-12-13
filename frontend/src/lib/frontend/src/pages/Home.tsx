import { ArrowDownRight, ArrowRight, ArrowUpRight, AudioLines, Camera, ChevronRight, CircleDot, Compass, FileCheck2, LocateFixed, MapPinned, ScanLine, ShieldCheck, Sparkles } from 'lucide-react';
import { Link } from 'react-router-dom';
import { MapCanvas } from '../components/MapCanvas';
import { StatusBadge } from '../components/StatusBadge';

export function Home() {
  return (
    <>
      <main id="main-content">
        <section className="hero-section page-wrap">
          <div className="hero-copy">
            <div className="eyebrow hero-eyebrow"><span className="eyebrow-rule" /> ROAD INTELLIGENCE / 001</div>
            <h1>Every road has a story.<br /><em>Make it visible.</em></h1>
            <p className="hero-lede">ROADS turns everyday road footage into location-aware insight—helping communities and local teams understand roadside obstructions and act with better information.</p>
            <div className="hero-actions"><Link to="/map" className="button button--orange">Explore public map <ArrowUpRight size={16} /></Link><Link to="/government/sign-in" className="text-link">Government access <ArrowRight size={15} /></Link></div>
            <div className="hero-footnote"><span className="tiny-square" /> AI-ASSISTED DETECTION <span className="tiny-square tiny-square--blue" /> GPS GEOTAGGING <span className="tiny-square tiny-square--lime" /> HUMAN REVIEW</div>
          </div>
          <div className="hero-art" aria-label="Illustration of road footage being transformed into map intelligence">
            <div className="hero-art-top"><span>FIELD SIGNAL / 01</span><span className="mono">ROADS_INTEL.SYS</span></div>
            <div className="orbit orbit--one" /><div className="orbit orbit--two" />
            <div className="hero-map-grid">
              <div className="road-line road-line--a" /><div className="road-line road-line--b" /><div className="road-line road-line--c" /><div className="road-line road-line--d" />
              <div className="scan-band" />
              <div className="map-node node--one"><span /><b>01</b></div><div className="map-node node--two"><span /><b>02</b></div><div className="map-node node--three"><span /><b>03</b></div>
              <div className="crosshair crosshair--a">+</div><div className="crosshair crosshair--b">+</div>
              <div className="hero-coordinate mono">14°35' / 121°02'</div>
            </div>
            <div className="hero-art-bottom"><div><small>INPUT</small><b>ROAD VIDEO</b></div><ArrowRight size={18} /><div><small>OUTPUT</small><b>GEO DATA</b></div><span className="art-stamp">R.</span></div>
            <div className="floating-label floating-label--top"><ScanLine size={15} /><span>VISION SYSTEM</span><b>READY</b></div>
            <div className="floating-label floating-label--bottom"><LocateFixed size={15} /><span>LOCATION LAYER</span><b>GPS</b></div>
          </div>
          <div className="hero-index">01 <span>—</span> 04</div>
        </section>

        <section className="ticker-strip" aria-label="ROADS capabilities"><div className="ticker-track"><span>SEE THE STREET DIFFERENTLY</span><CircleDot /><span>COMPUTER VISION</span><CircleDot /><span>GPS GEOTAGGING</span><CircleDot /><span>GEOSPATIAL REPORTING</span><CircleDot /><span>SEE THE STREET DIFFERENTLY</span><CircleDot /><span>COMPUTER VISION</span><CircleDot /><span>GPS GEOTAGGING</span><CircleDot /><span>GEOSPATIAL REPORTING</span></div></section>

        <section className="intro-section page-wrap" id="about">
          <div className="section-kicker"><span>01 / THE IDEA</span><span>FROM FOOTAGE TO FIELD INTELLIGENCE</span></div>
          <div className="intro-grid"><h2>Not just what<br />you <em>see.</em><br />Where it is.</h2><div className="intro-body"><p className="intro-big">A camera records the street. ROADS helps make sense of what it captures.</p><p>Using computer vision and GPS geotagging, the platform is designed to identify potential roadside obstructions, associate findings with locations, and turn road footage into useful geospatial information.</p><Link to="/services" className="text-link">Get to know the system <ArrowUpRight size={15} /></Link></div></div>
          <div className="principle-grid"><div className="principle-card principle-card--orange"><span>01</span><Camera size={23} /><h3>Capture</h3><p>Road footage gathered from a moving camera becomes the starting point.</p><b>FIELD INPUT</b></div><div className="principle-card principle-card--blue"><span>02</span><ScanLine size={23} /><h3>Understand</h3><p>Computer vision examines footage for objects that may obstruct the roadside.</p><b>AI-ASSISTED</b></div><div className="principle-card principle-card--lime"><span>03</span><MapPinned size={23} /><h3>Locate</h3><p>GPS sources help place detections in their geographic context.</p><b>GEOREFERENCED</b></div><div className="principle-card principle-card--paper"><span>04</span><FileCheck2 size={23} /><h3>Inform</h3><p>Structured outputs support review, reporting, and better-informed decisions.</p><b>HUMAN-LED</b></div></div>
        </section>

        <section className="map-preview-section" id="map-preview"><div className="page-wrap"><div className="section-kicker"><span>02 / PUBLIC VIEW</span><span>GEOGRAPHY IS THE INTERFACE</span></div><div className="map-preview-heading"><div><h2>See the bigger<br /><em>picture.</em></h2><p>Explore the geographic context. Public obstruction records will appear here when a verified reporting and publishing service is connected.</p></div><Link to="/map" className="button button--dark">Open public map <ArrowUpRight size={16} /></Link></div><div className="map-preview-frame"><MapCanvas /><div className="map-preview-overlay"><StatusBadge tone="warning">REPORT LAYER PENDING</StatusBadge><b>One map.<br />A clearer view.</b><span>Base map shown · no live obstruction reports connected yet</span></div><div className="map-preview-coords mono">PH / 12.8797° N, 121.7740° E</div></div></div></section>

        <section className="workflow-section page-wrap" id="how-it-works"><div className="section-kicker"><span>03 / THE WORKFLOW</span><span>A CLEAR PATH FROM ROAD TO REPORT</span></div><div className="workflow-heading"><h2>From rolling camera<br />to <em>actionable context.</em></h2><p>ROADS is designed around a practical flow: collect footage, run detection, review findings, and share approved information.</p></div><div className="workflow-list"><div><span className="workflow-number">01</span><div><h3>Collect road footage</h3><p>Video recorded from a vehicle-mounted camera is uploaded by an authorized operator.</p></div><span className="workflow-tag">INPUT</span><ArrowDownRight /></div><div><span className="workflow-number">02</span><div><h3>Detect potential obstructions</h3><p>The existing YOLO-based engine processes footage and produces detection outputs.</p></div><span className="workflow-tag">ANALYSIS</span><ArrowDownRight /></div><div><span className="workflow-number">03</span><div><h3>Associate location data</h3><p>Available GPS metadata, GPX tracks, or supported location sources can geotag findings.</p></div><span className="workflow-tag">LOCATION</span><ArrowDownRight /></div><div><span className="workflow-number">04</span><div><h3>Review and share</h3><p>Government personnel review findings before information is made available to the public.</p></div><span className="workflow-tag">ACTION</span><ShieldCheck /></div></div></section>

        <section className="access-section"><div className="page-wrap"><div className="section-kicker"><span>04 / TWO WAYS IN</span><span>PUBLIC INFORMATION / GOVERNMENT OPERATIONS</span></div><div className="access-grid"><div className="access-card access-card--public"><div className="access-card-top"><span>01 — OPEN ACCESS</span><Compass size={22} /></div><h2>For the<br /><em>community.</em></h2><p>Find your way around public information. Explore the map, search available records, and understand what has been reviewed and shared.</p><ul><li>Browse the public map</li><li>Search available reports</li><li>Read accessible summaries</li></ul><Link to="/map" className="button button--paper">Explore public information <ArrowUpRight size={15} /></Link><div className="access-shape access-shape--public" /></div><div className="access-card access-card--gov"><div className="access-card-top"><span>02 — AUTHORIZED ACCESS</span><ShieldCheck size={22} /></div><h2>For the<br /><em>field teams.</em></h2><p>A dedicated workspace for government personnel to submit road footage, run analysis, review findings, and prepare reports.</p><ul><li>Upload footage and GPS tracks</li><li>Run the detection engine</li><li>Review and export outputs</li></ul><Link to="/government/sign-in" className="button button--orange">Government portal <ArrowUpRight size={15} /></Link><div className="access-shape access-shape--gov" /></div></div></div></section>

        <section className="closing-section page-wrap" id="contact"><div className="closing-mark">R<span>.</span></div><div><span className="eyebrow">ROAD INTELLIGENCE, MADE USEFUL</span><h2>Better information.<br /><em>Better road decisions.</em></h2><p>ROADS connects what cameras capture with where it happens—so people can work from a clearer picture of the street.</p></div><Link to="/map" className="round-arrow" aria-label="Explore public map"><ArrowUpRight size={27} /></Link></section>
      </main>
    </>
  );
}
