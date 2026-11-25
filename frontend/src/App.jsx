import React, { useEffect, useMemo, useState } from 'react';

const API = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '');
const STREAM_PAGE_URL = import.meta.env.VITE_STREAM_PAGE_URL || 'http://127.0.0.1:8888/traffic';
const colors = ['#69d9c5', '#8aa5ff', '#f1b85b', '#f17f83', '#a78bfa', '#58b6e8', '#ed91ca', '#a5b1c4'];
const formatColor = (s) => (s || 'Unknown').replace(/^\w/, (c) => c.toUpperCase());

function App() {
  const [counts, setCounts] = useState(null);
  const [breakdown, setBreakdown] = useState([]);
  const [events, setEvents] = useState([]);
  const [error, setError] = useState('');
  const [updated, setUpdated] = useState(null);

  useEffect(() => {
    let active = true;
    async function refresh() {
      try {
        const [c, b, e] = await Promise.all([
          fetch(`${API}/analytics/counts`), fetch(`${API}/analytics/colors`), fetch(`${API}/events/recent?limit=12`),
        ]);
        if (![c, b, e].every((r) => r.ok)) throw new Error('API returned an error. Check backend and database status.');
        const [countData, colorData, eventData] = await Promise.all([c.json(), b.json(), e.json()]);
        if (!active) return;
        setCounts(countData);
        setBreakdown(colorData.color_analytics || []);
        setEvents(eventData || []);
        setUpdated(new Date());
        setError('');
      } catch (err) {
        if (active) setError(`${err.message}. API: ${API}`);
      }
    }
    refresh();
    const timer = setInterval(refresh, 2000);
    return () => { active = false; clearInterval(timer); };
  }, []);

  const maxColor = useMemo(() => Math.max(1, ...breakdown.map((x) => x.count)), [breakdown]);
  const total = counts?.total_vehicles ?? '—';

  return <main className="shell">
    <header className="topbar">
      <a className="brand" href="#top"><span className="brand-icon">R</span><span>ROADWATCH<small>TRAFFIC INTELLIGENCE</small></span></a>
      <div className="top-meta"><span className={`status-dot ${error ? 'offline' : ''}`} />{error ? 'API DISCONNECTED' : 'API ONLINE'}<span className="divider" />{updated ? `UPDATED ${updated.toLocaleTimeString()}` : 'CONNECTING'}</div>
    </header>
    <section className="intro" id="top"><div><div className="eyebrow"><span /> LIVE OPERATIONS</div><h1>Vehicle analytics</h1><p>Real-time traffic flow, classification and crossing activity.</p></div><div className="source-chip"><span className="pulse" /> RTSP · TRAFFIC CAM 01</div></section>
    {error && <div className="error-banner">{error}</div>}
    <section className="metrics">
      <article className="metric-card featured"><div className="metric-label">TOTAL VEHICLE EVENTS <span className="metric-symbol">↗</span></div><div className="metric-value">{total}</div><div className="metric-foot"><span className="live-pill">LIVE</span> Crossing events recorded</div><div className="card-watermark">01</div></article>
      <article className="metric-card"><div className="metric-label">INBOUND <span className="arrow in">↘</span></div><div className="metric-value">{counts?.IN ?? '—'}</div><div className="metric-foot">Vehicles entering view</div></article>
      <article className="metric-card"><div className="metric-label">OUTBOUND <span className="arrow out">↗</span></div><div className="metric-value">{counts?.OUT ?? '—'}</div><div className="metric-foot">Vehicles leaving view</div></article>
      <article className="metric-card"><div className="metric-label">VEHICLE COLORS <span className="metric-symbol">◌</span></div><div className="metric-value">{breakdown.length || '—'}</div><div className="metric-foot">Distinct classifications</div></article>
    </section>
    <section className="content-grid">
      <article className="panel color-panel"><div className="panel-heading"><div><div className="eyebrow">CLASSIFICATION</div><h2>Color breakdown</h2></div><span className="subtle">BY EVENT COUNT</span></div>
        {breakdown.length ? <div className="color-list">{breakdown.slice().sort((a,b)=>b.count-a.count).map((item,i)=><div className="color-row" key={item.color}><div className="color-name"><i style={{background:colors[i%colors.length]}} />{formatColor(item.color)}</div><div className="bar-track"><div className="bar-fill" style={{width:`${Math.max(4,item.count/maxColor*100)}%`,background:colors[i%colors.length]}} /></div><strong>{item.count}</strong></div>)}</div> : <div className="empty-chart">Waiting for vehicle events<span>Color classifications appear here</span></div>}
        <div className="panel-bottom"><span>CLASSIFIED EVENTS</span><strong>{breakdown.reduce((n,x)=>n+x.count,0)}</strong></div>
      </article>
      <article className="panel stream-panel"><div className="panel-heading"><div><div className="eyebrow">INGESTION</div><h2>Live vehicle video</h2></div><span className="status-tag"><i/>{STREAM_PAGE_URL.includes('127.0.0.1')?'LOCAL HLS':'REMOTE HLS'}</span></div><div className="stream-visual live-player"><iframe src={STREAM_PAGE_URL} title="MediaMTX live vehicle stream" allow="autoplay; fullscreen; picture-in-picture" referrerPolicy="no-referrer"/><div className="stream-label"><span>CAM 01 · MEDIAMTX</span><span>LIVE STREAM</span></div></div><div className="stream-foot"><span><i className="status-dot"/> RTSP → HLS</span><span>VEHICLE EVENTS · DEEPSTREAM</span></div></article>
    </section>
    <section className="panel events-panel"><div className="panel-heading"><div><div className="eyebrow">ACTIVITY LOG</div><h2>Recent crossing events</h2></div><span className="subtle">AUTO-REFRESH · 2 SEC</span></div>
      <div className="table-wrap"><table><thead><tr><th>VEHICLE ID</th><th>TYPE</th><th>COLOR</th><th>DIRECTION</th><th>DETECTED AT</th></tr></thead><tbody>{events.map((event)=><tr key={event.id}><td className="vehicle-id">{event.vehicle_id}</td><td><span className="type-icon">{event.vehicle_type?.toLowerCase().includes('truck')?'▰':'▱'}</span>{event.vehicle_type || 'Unknown'}</td><td><span className="color-badge"><i style={{background:({black:'#16191d',white:'#e8e8e3',gray:'#9299a4',silver:'#b5bec9',red:'#e36c6c',blue:'#668be7',green:'#5da982',yellow:'#e3bd57',brown:'#a77d5a'}[(event.color||'').toLowerCase()]||'#758198')}}/>{formatColor(event.color)}</span></td><td><span className={`direction ${event.direction==='OUT'?'outbound':'inbound'}`}>{event.direction==='OUT'?'↗':'↘'} {event.direction}</span></td><td className="time-cell">{event.detected_at ? new Date(event.detected_at).toLocaleString() : '—'}</td></tr>)}{!events.length&&<tr><td colSpan="5" className="empty-table">{error?'Connect the API to load events.':'No crossing events yet — waiting for detections.'}</td></tr>}</tbody></table></div>
      <div className="table-foot">SHOWING <strong>{events.length}</strong> MOST RECENT EVENTS<span>Source: PostgreSQL</span></div>
    </section>
    <footer><span>ROADWATCH <i>·</i> VEHICLE ANALYTICS</span><span>COMPUTER VISION PIPELINE <i>·</i> DEEPSTREAM</span></footer>
  </main>;
}

export default App;
