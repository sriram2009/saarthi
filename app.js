let map, markers = {}, data;
const $ = (id) => document.getElementById(id);

async function load() {
  data = await (await fetch('/api/status')).json();
  const sel = $('stop');
  if (!sel.options.length) {
    data.stops.forEach(s => sel.add(new Option(`${s.name} (${s.code})`, s.code)));
    sel.value = localStorage.getItem('stop') || data.stops[data.stops.length - 1].code;
    sel.onchange = () => { localStorage.setItem('stop', sel.value); render(); };
    initMap();
  }
  render();
  const log = await (await fetch('/api/log')).json();
  $('log').innerHTML = log.sightings.map(s =>
    `<li class="${s.status}">Bus ${s.bus} @ ${s.stop} – ${s.status}${s.reason ? ' (' + s.reason + ')' : ''} · ${new Date(s.at).toLocaleTimeString()}</li>`
  ).join('') || '<li>No reports yet</li>';
}

function initMap() {
  map = L.map('map');
  L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',
    { attribution: '© OpenStreetMap contributors' }).addTo(map);
  const pts = data.stops.map(s => [s.lat, s.lng]);
  L.polyline(pts, { color: '#1f5132' }).addTo(map);
  map.fitBounds(pts, { padding: [20, 20] });
  data.stops.forEach(s => markers[s.code] = L.circleMarker([s.lat, s.lng], { radius: 7 })
    .addTo(map).bindPopup(`${s.name} (${s.code})<br>Missed call: ${s.call_number}`));
}

function render() {
  const code = $('stop').value;
  $('eta').innerHTML = data.buses.map(b => {
    const m = b.etas[code];
    const seen = data.stops.find(s => s.code === b.last_stop);
    const txt = m === null ? 'No recent report' : m === -1 ? 'Already passed your stop'
      : `Last seen ${seen.name} · about <b>${m} min</b>`;
    return `<div>Bus ${b.code}: ${txt}</div>`;
  }).join('');
  Object.entries(markers).forEach(([c, mk]) => {
    const here = data.buses.some(b => b.last_stop === c);
    mk.setStyle({ color: here ? '#e08a1e' : '#1f5132', fillOpacity: here ? 0.9 : 0.4 });
  });
}

$('sms').onsubmit = async (e) => {
  e.preventDefault();
  const r = await fetch('/sms', { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ from: $('from').value, text: $('text').value }) });
  $('reply').textContent = (await r.json()).reply;
  load();
};

load(); setInterval(load, 30000);
