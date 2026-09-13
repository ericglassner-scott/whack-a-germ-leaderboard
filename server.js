const express = require('express');
const fs = require('fs');
const path = require('path');

const app = express();
const PORT = process.env.PORT || 3000;
const DATA_FILE = path.join(__dirname, 'data', 'players.json');

app.use(express.json());
app.use(express.static(path.join(__dirname, 'public')));

function loadPlayers() {
  try {
    return JSON.parse(fs.readFileSync(DATA_FILE, 'utf8'));
  } catch {
    return [];
  }
}

function savePlayers(players) {
  fs.mkdirSync(path.dirname(DATA_FILE), { recursive: true });
  fs.writeFileSync(DATA_FILE, JSON.stringify(players, null, 2));
}

app.get('/api/players', (req, res) => {
  res.json(loadPlayers());
});

app.post('/api/players', (req, res) => {
  const { name, score } = req.body || {};
  if (!name || typeof name !== 'string' || !name.trim()) {
    return res.status(400).json({ error: 'Name is required.' });
  }
  const numScore = Number(score);
  if (Number.isNaN(numScore) || numScore < 0) {
    return res.status(400).json({ error: 'Score must be 0 or more.' });
  }
  const players = loadPlayers();
  const entry = {
    id: Date.now().toString(36) + Math.random().toString(36).slice(2, 7),
    name: name.trim().slice(0, 24),
    score: Math.round(numScore),
  };
  players.push(entry);
  savePlayers(players);
  res.status(201).json(entry);
});

app.delete('/api/players/:id', (req, res) => {
  const players = loadPlayers().filter(p => p.id !== req.params.id);
  savePlayers(players);
  res.json({ ok: true });
});

app.post('/api/reset', (req, res) => {
  savePlayers([]);
  res.json({ ok: true });
});

app.get('/health', (req, res) => res.send('ok'));

app.listen(PORT, () => {
  console.log(`Leaderboard server running on port ${PORT}`);
});
