(function () {
  const form = document.getElementById('calcForm');
  const button = document.getElementById('calculateBtn');
  const statusEl = document.getElementById('status');
  const resultsCard = document.getElementById('resultsCard');
  const resultsBody = document.querySelector('#resultsTable tbody');
  const summary = document.getElementById('summary');

  function setNested(obj, dottedName, value) {
    const parts = dottedName.split('.');
    let cur = obj;
    for (let i = 0; i < parts.length - 1; i += 1) {
      cur[parts[i]] = cur[parts[i]] || {};
      cur = cur[parts[i]];
    }
    cur[parts[parts.length - 1]] = value;
  }

  function formToPayload() {
    const data = new FormData(form);
    const payload = {};
    for (const [name, value] of data.entries()) {
      setNested(payload, name, value);
    }
    return payload;
  }

  function cell(text) {
    const td = document.createElement('td');
    td.textContent = text == null ? '' : String(text);
    return td;
  }

  function renderResults(data) {
    resultsBody.innerHTML = '';
    const rows = data.results || [];
    for (const row of rows) {
      const tr = document.createElement('tr');
      [
        row.rank, row.score, row.str, row.agi, row.vit, row.ene,
        row.str_range, row.agi_range, row.ene_range,
        row.shown_max, row.def,
        row.you_to_him_blue, row.you_to_him_green,
        row.him_to_you_blue, row.him_to_you_green
      ].forEach(v => tr.appendChild(cell(v)));
      resultsBody.appendChild(tr);
    }
    const best = rows[0];
    summary.textContent = best
      ? `Saved submission #${data.submission_id}. Best candidate: STR ${best.str}, AGI ${best.agi}, VIT ${best.vit}, ENE ${best.ene}, score ${best.score}.`
      : `Saved submission #${data.submission_id}. No results returned.`;
    resultsCard.classList.remove('hidden');
  }

  form.addEventListener('submit', async function (event) {
    event.preventDefault();
    button.disabled = true;
    statusEl.textContent = 'Calculating on private server...';
    try {
      const response = await fetch('/api/calculate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(formToPayload())
      });
      const data = await response.json();
      if (!response.ok || !data.ok) {
        throw new Error(data.detail || `Server error ${response.status}`);
      }
      renderResults(data);
      statusEl.textContent = 'Done.';
    } catch (err) {
      statusEl.textContent = `Error: ${err.message}`;
    } finally {
      button.disabled = false;
    }
  });
})();
