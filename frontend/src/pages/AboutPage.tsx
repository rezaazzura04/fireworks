import { BRAND } from "../brand";
import { STATE_HELP, STATE_LABEL } from "../statusLabels";
import type { DataState } from "../api/health";
import { Fragment } from "react";

export function AboutPage() {
  return (
    <div className="prose">
      <section className="panel"><h2 className="panel-title">What this is</h2>
        <p className="about-brand"><strong>{BRAND.name}</strong> · {BRAND.descriptor}<br /><em>{BRAND.tagline}</em></p>
        <p>{BRAND.name} shows satellite active-fire <strong>detections</strong> over Indonesia from NASA FIRMS (VIIRS 375 m: Suomi NPP, NOAA-20, NOAA-21), stored in a local database. It is an analysis aid, not an official fire-danger or confirmed-fire service.</p></section>
      <section className="panel"><h2 className="panel-title">Definitions</h2>
        <dl className="kv">
          <dt>Detection</dt><dd>One thermal anomaly in a 375 m pixel at one overpass. Not a confirmed fire; the same fire can create many detections; counts are not numbers of fire events.</dd>
          <dt>FRP</dt><dd>Fire Radiative Power in megawatts for the detected pixel, a proxy for intensity. Summed FRP adds the pixels; it is not a danger index. Some detections have no FRP and are excluded from FRP sums.</dd>
          <dt>Confidence</dt><dd>Classes reported by FIRMS for VIIRS: low (l), nominal (n), high (h). Shown as delivered; blank means not reported.</dd>
          <dt>Satellite</dt><dd>The code FIRMS reports for the sensor platform, shown unchanged.</dd>
          <dt>Grid cell</dt><dd>A fixed latitude/longitude box used for the Regional page. It is not a province or district.</dd>
        </dl></section>
      <section className="panel"><h2 className="panel-title">Time</h2>
        <p>Acquisition times are stored in UTC and shown in WIB (UTC+7) with the zone always labelled. Daily buckets in Analytics use WIB calendar days. Custom date filters are WIB dates.</p></section>
      <section className="panel"><h2 className="panel-title">Area scope</h2>
        <p><strong>Indonesia</strong> includes only detections attributed to a province polygon. Detections outside every polygon and pending attribution are hidden from the selected totals, map, table, export, trends, and rankings. The hidden counts are reported separately. These polygons are approximate and are not official national boundaries.</p>
        <p><strong>All areas</strong> includes all stored detections matching the other filters, including points outside the polygons and pending attribution. Changing scope does not delete observations. If province boundaries are unavailable, the UI uses All areas.</p></section>
      <section className="panel"><h2 className="panel-title">Data status</h2>
        <dl className="kv">{(Object.keys(STATE_LABEL) as DataState[]).map((k) => (<Fragment key={k}><dt>{STATE_LABEL[k]}</dt><dd>{STATE_HELP[k]}</dd></Fragment>))}</dl>
        <p>Freshness is judged from the newest satellite <em>acquisition</em> time, not from when an ingest ran. Polar-orbiting satellites pass in bursts, so a gap of several hours can be normal.</p></section>
      <section className="panel"><h2 className="panel-title">What “near-real-time” means here</h2>
        <p>Four different things are shown, and none of them implies the others: (1) the <strong>WIB clock</strong> in the header ticks every second and is only a clock; (2) the dashboard asks the backend for its status about every 15 seconds (paused in hidden tabs); (3) the backend fetches new data from NASA FIRMS only when its scheduler is enabled (default 15 minutes) or when you trigger an ingest, and an attempt is not proof that new observations arrived; (4) NASA publishes an observation some time after the satellite saw it. Each product (Suomi NPP, NOAA-20, NOAA-21) has its own status. The map, KPIs and tables reload only when the stored data actually changed. A detection is never the moment a fire started.</p></section>
      <section className="panel"><h2 className="panel-title">Limitations</h2>
        <ul>
          <li>Clouds, thick smoke, and the overpass schedule hide fires; absence of a detection is not absence of fire.</li>
          <li>Location error up to the pixel size; points are not fire perimeters.</li>
          <li>NRT (near-real-time) data can be revised in the standard-processing product.</li>
          <li>History is limited to what has been ingested; days without stored data are shown as gaps, never as zero.</li>
          <li>Province attribution is point-in-polygon on simplified boundaries: coastal and offshore detections can fall outside every polygon and are reported as such, not assigned.</li>
          <li>Seasonal comparison is not available yet (needs about a year of stored history).</li>
        </ul></section>
      <section className="panel"><h2 className="panel-title">Sources and attribution</h2>
        <p>Fire data: NASA FIRMS (<a href="https://firms.modaps.eosdis.nasa.gov/" target="_blank" rel="noreferrer">firms.modaps.eosdis.nasa.gov</a>). Basemap: CARTO, © OpenStreetMap contributors (loaded by your browser). Province boundaries (when loaded): repository archive <code>GeoJson-Indonesia-38-Provinsi-main.zip</code>, copyright holder Ardian Saputra Hasibuan, repository license MIT. The metadata says the SHP source is <code>geoservice.big.go.id</code>, but permission for the underlying BIG geometry is not verified. See <code>backend/data/boundaries/README.md</code>.</p></section>
    </div>
  );
}
