const recordBtn = document.getElementById('recordBtn');
const stopBtn = document.getElementById('stopBtn');
const statusEl = document.getElementById('status');
const transcriptEl = document.getElementById('transcript');
const answerEl = document.getElementById('answer');
const player = document.getElementById('player');
const textForm = document.getElementById('textForm');
const textInput = document.getElementById('textInput');
const toggleExamplesBtn = document.getElementById('toggleExamplesBtn');
const examplesPanel = document.getElementById('examplesPanel');
const recommendedPhraseEl = document.getElementById('recommendedPhrase');
const exampleChips = Array.from(document.querySelectorAll('.example-chip'));

let mediaRecorder;
let chunks = [];
const sessionId = crypto.randomUUID();

function setStatus(text) { statusEl.textContent = text; }

function selectExample(phrase) {
  textInput.value = phrase;
  textInput.focus();
  textInput.select();
  if (recommendedPhraseEl) recommendedPhraseEl.textContent = phrase;
  setStatus(`Frase cargada: "${phrase}". Puedes leerla en voz alta o pulsar Enviar texto.`);
}

exampleChips.forEach((chip) => {
  chip.addEventListener('click', () => {
    selectExample(chip.dataset.example || chip.textContent.trim());
  });
});

if (toggleExamplesBtn && examplesPanel) {
  toggleExamplesBtn.addEventListener('click', () => {
    const isHidden = examplesPanel.hidden;
    examplesPanel.hidden = !isHidden;
    toggleExamplesBtn.textContent = isHidden ? 'Ocultar ejemplos' : 'Mostrar ejemplos';
    toggleExamplesBtn.setAttribute('aria-expanded', String(isHidden));
  });
}

recordBtn.onclick = async () => {
  chunks = [];
  const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  mediaRecorder = new MediaRecorder(stream);
  mediaRecorder.ondataavailable = (event) => chunks.push(event.data);
  mediaRecorder.onstop = sendAudio;
  mediaRecorder.start();
  recordBtn.disabled = true;
  stopBtn.disabled = false;
  setStatus('Grabando... Di una de las frases recomendadas de arriba.');
};

stopBtn.onclick = () => {
  stopBtn.disabled = true;
  recordBtn.disabled = false;
  mediaRecorder.stop();
  setStatus('Enviando audio...');
};

async function sendAudio() {
  const blob = new Blob(chunks, { type: 'audio/webm' });
  const form = new FormData();
  form.append('audio', blob, 'recording.webm');
  form.append('session_id', sessionId);
  const res = await fetch('/api/voice', { method: 'POST', body: form });
  if (!res.ok) {
    setStatus(`Error ${res.status}: ${await res.text()}`);
    return;
  }
  const data = await res.json();
  renderResult(data);
}

textForm.onsubmit = async (event) => {
  event.preventDefault();
  const text = textInput.value.trim();
  if (!text) return;
  setStatus('Enviando texto...');
  const res = await fetch('/api/text', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text, session_id: sessionId }),
  });
  if (!res.ok) {
    setStatus(`Error ${res.status}: ${await res.text()}`);
    return;
  }
  const data = await res.json();
  transcriptEl.textContent = data.text;
  answerEl.textContent = data.response;
  setStatus(`Respuesta recibida (${data.source}). Para audio, usa el microfono.`);
};

function renderResult(data) {
  transcriptEl.textContent = data.text;
  answerEl.textContent = data.response;
  const byteCharacters = atob(data.audio_base64);
  const byteNumbers = new Array(byteCharacters.length);
  for (let i = 0; i < byteCharacters.length; i++) byteNumbers[i] = byteCharacters.charCodeAt(i);
  const byteArray = new Uint8Array(byteNumbers);
  const audioBlob = new Blob([byteArray], { type: data.audio_mime });
  player.src = URL.createObjectURL(audioBlob);
  player.play();
  setStatus(`Respuesta recibida (${data.source}).`);
}
