async function loadTracks() {
  const res = await fetch('/api/tracks');
  const data = await res.json();
  const sel = document.getElementById('trackSelect');
  sel.innerHTML = '';
  const tracks = [...data.tracks, 'GLOBAL'];
  tracks.forEach(t => {
    const n = data.counts[t] ?? 0;
    const o = document.createElement('option');
    o.value = t;
    o.textContent = `${t} (${n})`;
    sel.appendChild(o);
  });
  document.getElementById('counts').textContent =
    '当前学生数量：' + tracks.map(t => `${t}: ${data.counts[t] ?? 0}`).join(' | ');
}

function renderGroups(groups, unassigned) {
  const body = document.getElementById('resultBody');
  body.innerHTML = '';
  (groups || []).forEach(g => {
    const members = g.members || [];
    members.forEach((m, idx) => {
      const tr = document.createElement('tr');
      tr.innerHTML = `
        <td>${idx === 0 ? g.group_id : ''}</td>
        <td>${m.name || ''}</td>
        <td>${m.email || ''}</td>
        <td>${m.country || ''}</td>
        <td>${m.region || ''}</td>
        <td>${m.track || ''}</td>
        <td>${m.year_level ?? ''}</td>
        <td>${m.tz_name ? `${m.tz_name} (UTC${(m.timezone>=0?'+':'')}${m.timezone??''})` : (m.timezone ?? '')}</td>
        <td>${(m.interests || []).join(', ')}</td>
      `;
      body.appendChild(tr);
    });
  });

  const box = document.getElementById('unassignedBox');
  if ((unassigned || []).length) {
    box.innerHTML = '<div class="alert alert-warning">未分配成员： ' +
      unassigned.map(x => x.name || x.email || '').join(', ') + '</div>';
  } else {
    box.innerHTML = '';
  }
}

async function assign() {
  const track = document.getElementById('trackSelect').value;
  const minSize = parseInt(document.getElementById('minSize').value || '3', 10);
  const maxSize = parseInt(document.getElementById('maxSize').value || '5', 10);
  const clear = document.getElementById('clearCheck').checked;
  const save = document.getElementById('saveCheck').checked;
  const runLabel = (document.getElementById('runLabel').value || '').trim();

  if (clear) await fetch('/api/clear', { method: 'POST' });

  const res = await fetch('/api/assign', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ track, min_size: minSize, max_size: maxSize, save, run_label: runLabel })
  });
  const data = await res.json();
  renderGroups(data.groups, data.unassigned);

  if (data.saved) {
    alert(`已保存分组，run_id=${data.run_id}`);
  }
}

async function loadLatest() {
  const track = document.getElementById('trackSelect').value;
  const res = await fetch('/api/groups/latest?track=' + encodeURIComponent(track));
  if (res.status !== 200) {
    alert('该 Track 尚无保存的结果');
    return;
  }
  const data = await res.json();
  const run = data.run;
  renderGroups(run.groups, run.unassigned);
}

document.getElementById('assignBtn').addEventListener('click', assign);
document.getElementById('loadLatestBtn').addEventListener('click', loadLatest);
loadTracks();
