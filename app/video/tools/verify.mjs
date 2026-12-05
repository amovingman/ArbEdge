import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import path from 'node:path';
const project = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const repo = path.resolve(project, '../..');
const read = (file) => readFileSync(path.join(project, file));
const json = (file) => JSON.parse(read(file));
const sha = (data) => createHash('sha256').update(data).digest('hex');
const evidence = json('public/evidence.json');
assert.equal(evidence.source_hashes.benchmark, sha(readFileSync(path.join(repo,'artifacts/milestone-5/benchmark.json'))));
assert.equal(evidence.source_hashes.backtest, sha(readFileSync(path.join(repo,'artifacts/milestone-5/backtest.json'))));
assert.equal(evidence.reference_revision, '83976fb3e2dc2087694df7ab897e1256bf106010');
const {preview, legs} = evidence.selected_candidate;
assert.equal(Math.round(Number(preview.total_cost)*100), preview.stakes.reduce((sum, stake)=>sum+Math.round(Number(stake)*100),0));
assert.ok(Math.abs(Math.min(...legs.map((leg,index)=>Number(leg.decimal_odds)*Number(preview.stakes[index])-Number(preview.total_cost)))-Number(preview.worst_profit))<1e-8);
const captions = json('public/captions.json');
const clips = json('public/audio/metadata.json');
const source = read('src/Captions.tsx').toString();
let previousEnd = 0;
for (const caption of captions) {
  assert.ok(caption.startMs >= previousEnd && caption.endMs > caption.startMs && caption.endMs <= 54000);
  assert.ok(source.includes(JSON.stringify(caption.text)), `Caption source missing: ${caption.text}`);
  previousEnd=caption.endMs;
}
assert.equal(captions.map(c=>c.text).join(' '), clips.map(c=>c.text).join(' '));
for (const clip of clips) {
  assert.ok(clip.start_seconds + clip.duration_seconds <= clip.end_seconds);
  assert.equal(sha(read(`public/audio/${clip.id}.wav`)),clip.sha256);
}
console.log('Verified metric provenance, captured stake arithmetic, caption transcript/timing, and narration hashes.');
