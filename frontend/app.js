/* ══════════════════════════════════════════════════════════════
   HighScore — Adaptive Diagnostic Engine Frontend
   Connects to FastAPI backend on the same origin.
   ══════════════════════════════════════════════════════════════ */

const API = window.location.origin;

// ── State ────────────────────────────────────────────────────

let sessionId = null;
let thetaHistory = [0];   // track θ across questions for the chart
let seHistory = [1.5];
let currentQuestion = null;
let questionsAnswered = 0;

// ── DOM refs ─────────────────────────────────────────────────

const $ = (sel) => document.querySelector(sel);

const screens = {
  start:    $('#screen-start'),
  question: $('#screen-question'),
  loading:  $('#screen-loading'),
  results:  $('#screen-results'),
};

function showScreen(name) {
  Object.values(screens).forEach(s => s.classList.remove('active'));
  screens[name].classList.add('active');
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

// ── API helpers ──────────────────────────────────────────────

async function api(path, opts = {}) {
  const url = `${API}${path}`;
  const res = await fetch(url, {
    headers: { 'Content-Type': 'application/json', ...opts.headers },
    ...opts,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `API error ${res.status}`);
  }
  return res.json();
}

// ── Start session ────────────────────────────────────────────

$('#btn-start').addEventListener('click', startTest);
$('#student-name').addEventListener('keydown', (e) => {
  if (e.key === 'Enter') startTest();
});

async function startTest() {
  const name = $('#student-name').value.trim();
  const btn = $('#btn-start');
  btn.disabled = true;
  btn.textContent = 'Starting...';

  try {
    const data = await api('/session/start', {
      method: 'POST',
      body: JSON.stringify({ user_id: name || null }),
    });
    sessionId = data.session_id;
    thetaHistory = [0];
    seHistory = [1.5];
    questionsAnswered = 0;
    showScreen('question');
    await loadNextQuestion();
  } catch (err) {
    alert('Failed to start session: ' + err.message);
  } finally {
    btn.disabled = false;
    btn.innerHTML = 'Start Test <span class="btn-arrow">→</span>';
  }
}

// ── Load next question ──────────────────────────────────────

async function loadNextQuestion() {
  try {
    const q = await api(`/session/${sessionId}/next-question`);
    currentQuestion = q;
    renderQuestion(q);
  } catch (err) {
    // "Test is complete" or "already completed" → go to results
    if (err.message.includes('complete') || err.message.includes('completed')) {
      showScreen('loading');
      await loadSummary();
    } else {
      alert('Error loading question: ' + err.message);
    }
  }
}

function renderQuestion(q) {
  $('#q-number').textContent = q.question_number;
  $('#q-total').textContent = q.total_questions;
  $('#q-topic').textContent = q.topic;
  $('#q-text').textContent = q.text;

  // Difficulty badge
  const diffBadge = $('#difficulty-badge');
  diffBadge.textContent = q.difficulty_label;
  diffBadge.className = 'difficulty-badge ' + q.difficulty_label.toLowerCase();

  // Progress bar
  const pct = (q.question_number / q.total_questions) * 100;
  $('#progress-fill').style.width = pct + '%';

  // Update theta gauge
  updateGauge(thetaHistory[thetaHistory.length - 1]);

  // Options
  const letters = ['A', 'B', 'C', 'D'];
  const container = $('#options-container');
  container.innerHTML = '';
  q.options.forEach((opt, i) => {
    const btn = document.createElement('button');
    btn.className = 'option-btn';
    btn.innerHTML = `<span class="option-letter">${letters[i]}</span><span>${opt}</span>`;
    btn.addEventListener('click', () => selectOption(btn, opt));
    container.appendChild(btn);
  });

  // Re-animate the question card
  const card = document.querySelector('.question-card');
  card.style.animation = 'none';
  // Force reflow
  void card.offsetHeight;
  card.style.animation = 'slideUp .4s ease';
}

function updateGauge(theta) {
  // Map θ from [-4, 4] to [0%, 100%]
  const pct = Math.max(0, Math.min(100, ((theta + 4) / 8) * 100));
  $('#gauge-fill').style.width = pct + '%';
  $('#gauge-marker').style.left = pct + '%';
}

// ── Submit answer ───────────────────────────────────────────

async function selectOption(btnEl, answer) {
  // Disable all options
  document.querySelectorAll('.option-btn').forEach(b => b.classList.add('disabled'));
  btnEl.classList.add('selected');

  try {
    const result = await api(`/session/${sessionId}/submit-answer/${currentQuestion.question_id}`, {
      method: 'POST',
      body: JSON.stringify({ answer }),
    });

    questionsAnswered++;
    thetaHistory.push(result.current_theta);
    seHistory.push(result.current_se);

    // Highlight correct/incorrect
    document.querySelectorAll('.option-btn').forEach(b => {
      const optText = b.querySelector('span:last-child').textContent;
      if (optText === result.correct_answer) {
        b.classList.add('correct');
      }
    });
    if (!result.is_correct) {
      btnEl.classList.remove('selected');
      btnEl.classList.add('incorrect');
    }

    // Show feedback
    showFeedback(result);
  } catch (err) {
    alert('Error submitting answer: ' + err.message);
    document.querySelectorAll('.option-btn').forEach(b => b.classList.remove('disabled'));
  }
}

function showFeedback(result) {
  const overlay = $('#feedback-overlay');
  const icon = $('#feedback-icon');
  const text = $('#feedback-text');
  const detail = $('#feedback-detail');

  if (result.is_correct) {
    icon.textContent = '✓';
    icon.className = 'feedback-icon correct';
    text.textContent = 'Correct!';
    text.style.color = 'var(--success)';
  } else {
    icon.textContent = '✗';
    icon.className = 'feedback-icon incorrect';
    text.textContent = 'Incorrect';
    text.style.color = 'var(--error)';
  }

  detail.textContent = result.message;

  const nextBtn = $('#btn-next');
  if (result.test_complete) {
    nextBtn.innerHTML = 'View Results <span class="btn-arrow">→</span>';
  } else {
    nextBtn.innerHTML = 'Next Question <span class="btn-arrow">→</span>';
  }

  // Store for next-btn handler
  nextBtn.onclick = async () => {
    overlay.classList.add('hidden');
    if (result.test_complete) {
      showScreen('loading');
      await loadSummary();
    } else {
      await loadNextQuestion();
    }
  };

  overlay.classList.remove('hidden');
}

// ── Summary / Results ───────────────────────────────────────

async function loadSummary() {
  try {
    const s = await api(`/session/${sessionId}/summary`);
    renderResults(s);
    showScreen('results');
  } catch (err) {
    alert('Error loading summary: ' + err.message);
    showScreen('start');
  }
}

function renderResults(s) {
  // Score cards
  $('#res-accuracy').textContent = Math.round(s.accuracy * 100) + '%';
  $('#res-proficiency').textContent = s.proficiency_label;
  $('#res-theta').textContent = s.final_theta.toFixed(2);
  $('#res-questions').textContent = `${s.correct_count}/${s.total_questions}`;

  // Topic breakdown
  const container = $('#topic-breakdown');
  container.innerHTML = '';
  const colors = ['#f97316', '#0a0a0a', '#fb923c', '#c2410c', '#fdba74'];
  let i = 0;
  for (const [topic, stats] of Object.entries(s.topic_breakdown)) {
    const accuracy = stats.accuracy * 100;
    const color = colors[i % colors.length];
    const row = document.createElement('div');
    row.className = 'topic-row';
    row.innerHTML = `
      <div class="topic-name">${topic}</div>
      <div class="topic-bar-track">
        <div class="topic-bar-fill" style="width: 0%; background: ${color};"></div>
      </div>
      <div class="topic-stat">${stats.correct}/${stats.total} (${Math.round(accuracy)}%)</div>
    `;
    container.appendChild(row);
    // Animate bar after append
    requestAnimationFrame(() => {
      row.querySelector('.topic-bar-fill').style.width = accuracy + '%';
    });
    i++;
  }

  // Theta chart
  drawThetaChart();

  // Study plan
  const planEl = $('#study-plan-content');
  if (s.study_plan) {
    planEl.innerHTML = formatStudyPlan(s.study_plan);
  } else {
    planEl.innerHTML = '<p style="color: var(--gray-400);">Study plan not available.</p>';
  }
}

function formatStudyPlan(text) {
  // Convert markdown-ish text to HTML
  return text
    .split('\n\n')
    .map(para => {
      para = para.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');
      para = para.replace(/\*(.*?)\*/g, '<em>$1</em>');
      return `<p>${para}</p>`;
    })
    .join('');
}

// ── Theta Journey Chart (Canvas) ────────────────────────────

function drawThetaChart() {
  const canvas = $('#theta-chart');
  const ctx = canvas.getContext('2d');

  // Handle high-DPI
  const dpr = window.devicePixelRatio || 1;
  const rect = canvas.getBoundingClientRect();
  canvas.width = rect.width * dpr;
  canvas.height = rect.height * dpr;
  ctx.scale(dpr, dpr);
  const W = rect.width;
  const H = rect.height;

  // Clear
  ctx.clearRect(0, 0, W, H);

  const pad = { top: 24, right: 32, bottom: 40, left: 56 };
  const chartW = W - pad.left - pad.right;
  const chartH = H - pad.top - pad.bottom;

  // Y-axis range: θ from -3 to +3
  const yMin = -3, yMax = 3;
  const toX = (i) => pad.left + (i / (thetaHistory.length - 1)) * chartW;
  const toY = (v) => pad.top + ((yMax - v) / (yMax - yMin)) * chartH;

  // Grid lines
  ctx.strokeStyle = '#e5e5e5';
  ctx.lineWidth = 1;
  for (let y = yMin; y <= yMax; y++) {
    const py = toY(y);
    ctx.beginPath();
    ctx.moveTo(pad.left, py);
    ctx.lineTo(W - pad.right, py);
    ctx.stroke();

    // Label
    ctx.fillStyle = '#a3a3a3';
    ctx.font = '11px Inter, sans-serif';
    ctx.textAlign = 'right';
    ctx.fillText(y.toString(), pad.left - 10, py + 4);
  }

  // Zero line (thicker)
  ctx.strokeStyle = '#d4d4d4';
  ctx.lineWidth = 1.5;
  ctx.beginPath();
  ctx.moveTo(pad.left, toY(0));
  ctx.lineTo(W - pad.right, toY(0));
  ctx.stroke();

  // X-axis labels
  ctx.fillStyle = '#a3a3a3';
  ctx.font = '11px Inter, sans-serif';
  ctx.textAlign = 'center';
  for (let i = 0; i < thetaHistory.length; i++) {
    ctx.fillText(i === 0 ? 'Start' : `Q${i}`, toX(i), H - pad.bottom + 20);
  }

  if (thetaHistory.length < 2) return;

  // SE band (confidence interval)
  ctx.fillStyle = 'rgba(249, 115, 22, 0.08)';
  ctx.beginPath();
  for (let i = 0; i < thetaHistory.length; i++) {
    const x = toX(i);
    const yTop = toY(Math.min(yMax, thetaHistory[i] + seHistory[i]));
    if (i === 0) ctx.moveTo(x, yTop);
    else ctx.lineTo(x, yTop);
  }
  for (let i = thetaHistory.length - 1; i >= 0; i--) {
    const x = toX(i);
    const yBot = toY(Math.max(yMin, thetaHistory[i] - seHistory[i]));
    ctx.lineTo(x, yBot);
  }
  ctx.closePath();
  ctx.fill();

  // Main line
  ctx.strokeStyle = '#f97316';
  ctx.lineWidth = 3;
  ctx.lineJoin = 'round';
  ctx.lineCap = 'round';
  ctx.beginPath();
  thetaHistory.forEach((v, i) => {
    const x = toX(i);
    const y = toY(Math.max(yMin, Math.min(yMax, v)));
    if (i === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  });
  ctx.stroke();

  // Dots
  thetaHistory.forEach((v, i) => {
    const x = toX(i);
    const y = toY(Math.max(yMin, Math.min(yMax, v)));
    ctx.beginPath();
    ctx.arc(x, y, 5, 0, Math.PI * 2);
    ctx.fillStyle = i === thetaHistory.length - 1 ? '#ea580c' : '#f97316';
    ctx.fill();
    ctx.strokeStyle = '#fff';
    ctx.lineWidth = 2;
    ctx.stroke();
  });

  // Y-axis title
  ctx.save();
  ctx.translate(14, pad.top + chartH / 2);
  ctx.rotate(-Math.PI / 2);
  ctx.fillStyle = '#737373';
  ctx.font = '12px Inter, sans-serif';
  ctx.textAlign = 'center';
  ctx.fillText('Ability (θ)', 0, 0);
  ctx.restore();
}

// ── Restart ─────────────────────────────────────────────────

$('#btn-restart').addEventListener('click', () => {
  sessionId = null;
  currentQuestion = null;
  thetaHistory = [0];
  seHistory = [1.5];
  questionsAnswered = 0;
  $('#student-name').value = '';
  showScreen('start');
});
