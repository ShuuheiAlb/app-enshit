// npm install google-play-scraper
const gplay = require('google-play-scraper').default;
const fs = require('fs');

gplay.list({
  collection: gplay.collection.TOP_FREE,
  country: 'au',
  num: 100,
}).then(apps => {
  const out = apps.map(a => ({ appId: a.appId, title: a.title, score: a.score }));
  fs.writeFileSync('top100.json', JSON.stringify(out, null, 2));
});