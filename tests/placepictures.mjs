import fs from 'node:fs';
// the place picture list {place id: row}: the old photos/places/places.json, or the same from the one record per place (photos/place-records/<xx>/<id>.json, #2020) once the list moved
export function placePictureRows(root) {
  const old = root + '/photos/places/places.json';
  if (fs.existsSync(old)) return JSON.parse(fs.readFileSync(old, 'utf8'));
  const dir = root + '/photos/place-records', out = {};
  if (!fs.existsSync(dir)) return out;
  for (const d of fs.readdirSync(dir).sort()) for (const f of fs.readdirSync(dir + '/' + d).sort()) {
    const r = JSON.parse(fs.readFileSync(dir + '/' + d + '/' + f, 'utf8')); if (r.pic) out[f.replace(/\.json$/, '')] = r.pic;
  }
  return out;
}
