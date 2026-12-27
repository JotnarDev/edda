// Unsaved edits of one album: album-wide fields (applied to every track), per-track fields and a new cover.
export class AlbumEditor {
  data = $state(null); // GET /api/album
  album = $state({}); // field -> value for every track
  tracks = $state([]); // per track: field -> value
  cover = $state(null); // { url } or { data, preview }

  constructor(data) {
    this.data = data;
    this.tracks = data.tracks.map(() => ({}));
  }
  /** The value all tracks share, or null when they differ. */
  shared(f) {
    const vals = new Set(this.data.tracks.map((x) => x.tags[f] || ''));
    return vals.size === 1 ? [...vals][0] : null;
  }
  albumVal(f) { return f in this.album ? this.album[f] : this.shared(f); }
  trackVal(i, f) {
    const e = this.tracks[i];
    return f in e ? e[f] : f in this.album ? this.album[f] : this.data.tracks[i].tags[f] || '';
  }
  setAlbum(f, v) {
    const o = this.shared(f);
    if (o !== null && v === o) delete this.album[f];
    else this.album[f] = v;
  }
  setTrack(i, f, v) {
    if (v === (this.data.tracks[i].tags[f] || '') && !(f in this.album)) delete this.tracks[i][f];
    else this.tracks[i][f] = v;
  }
  albumChanged(f) { return f in this.album; }
  trackChanged(i, f) { return f in this.tracks[i] || f in this.album; }
  /** What /api/save needs: only the values that really differ from the files. */
  changes() {
    return this.data.tracks.map((tr, i) => {
      const tags = {};
      for (const [f, v] of Object.entries(this.album)) if (v !== (tr.tags[f] || '')) tags[f] = v;
      for (const [f, v] of Object.entries(this.tracks[i])) { if (v !== (tr.tags[f] || '')) tags[f] = v; else delete tags[f]; }
      return { file: tr.file, tags };
    }).filter((c) => Object.keys(c.tags).length);
  }
  get dirty() { return this.changes().length > 0 || !!this.cover; }
  reset() {
    this.album = {};
    this.tracks = this.data.tracks.map(() => ({}));
    this.cover = null;
  }
}
